"""Persistencia do historico de ofertas em SQLite.

Design: docs/DESENHO_ABA_OFERTAS.md (secoes 2, 3 e 5) e
docs/DESENHO_MONITORAMENTOS.md (Fase 1 — schema v4 e store).
Glossario: docs/CONTEXT.md — Anuncio (identidade estavel = link), Oferta
(fotografia temporal), Verificacao (execucao do scraper), Novidade
(descobridora=1), Vista (estado de leitura do usuario), Favorito (sobre o
Anuncio), Monitoramento (pacote de parametros com lista propria).

Somente stdlib — NAO importar fastapi/apscheduler/pywebpush aqui.
Thread-safety: um lock global protege escritas (cron + FastAPI no mesmo
processo); leituras usam conexoes curtas.
"""

import os
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import db
import estado_oferta
from localizacao import (REGIOES, limpar_texto, normalizar_regiao, normalizar_uf,
                         regiao_da_uf)

_lock = threading.Lock()

# Sentinela: 'referencia' nao veio no pedido (diferente de null = limpar)
REFERENCIA_NAO_INFORMADA = object()

# Regiao derivada da UF da oferta (nao e coluna): CASE montado a partir do
# mapa fixo de localizacao.REGIOES — nunca de entrada do usuario.
_SQL_REGIAO = (
    'CASE of.uf '
    + ' '.join(f"WHEN '{uf}' THEN '{regiao}'"
               for regiao, ufs in REGIOES.items() for uf in ufs)
    + ' END'
)

# Campos de tracking que nao fazem parte da identidade do link
_TRACKING_PARAMS_PREFIXES = ('utm_', 'fbclid', 'gclid', 'msclkid')


def _now_iso() -> str:
    return datetime.now().isoformat()


def normalizar_link(link: str) -> str:
    """Normaliza o link para usar como identidade do Anuncio.

    - strip de espacos
    - remove query params de tracking (utm_*, fbclid, gclid, msclkid)
    """
    if not link:
        return ''
    link = link.strip()
    if '?' in link:
        base, _, query = link.partition('?')
        kept = [
            kv for kv in query.split('&')
            if kv and not kv.split('=', 1)[0].lower().startswith(_TRACKING_PARAMS_PREFIXES)
        ]
        link = base + ('?' + '&'.join(kept) if kept else '')
    return link


def _unicas_por_link(ofertas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Uma oferta por link normalizado; a ultima ocorrencia da verificacao vence.

    Link repetido na mesma verificacao e o mesmo anuncio observado duas vezes.
    Gravar as duas daria queda (ou estado de duracao zero) dentro da propria
    verificacao de entrada. Ofertas sem link sao descartadas (como antes).
    """
    por_link: Dict[str, Dict[str, Any]] = {}
    for oferta in ofertas:
        link = normalizar_link(oferta.get('link', ''))
        if link:
            por_link[link] = oferta
    return list(por_link.values())


class OfferStore:
    """Persiste verificacoes/ofertas/anuncios e expoe queries paginadas."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or db.get_db_path()
        db.init_db(self.db_path)

    # ------------------------------------------------------------------
    # B-001 / B-002 — registrar verificacao
    # ------------------------------------------------------------------

    def registrar_verificacao(self, ofertas: List[Dict[str, Any]], origem: str = 'manual',
                              monitoramento_id: Optional[int] = None) -> Dict[str, Any]:
        """Grava 1 verificacao e suas ofertas; retorna resumo da execucao.

        Regras:
        - identidade do anuncio = link normalizado (mudanca de preco NAO cria
          novo anuncio — glossario Anuncio/Oferta)
        - descobridora=1 na primeira oferta de um anuncio ainda nao visto
          NESTE monitoramento (Q8a: mesmo link e novidade em M1 e M2)
        - primeira_execucao=True popula a base e nao gera novidades
        - falha de DB nao derruba o chamador: excecoes propagam para quem
          decide (api.py loga e segue)
        - B-019: toda verificacao pertence a um Monitoramento. Com
          monitoramento_id=None resolve o unico monitoramento existente
          (ponte da transicao, antes do scheduler multi-monitoramento da
          Fase 2); com varios monitoramentos, o id passa a ser obrigatorio.
        """
        agora = _now_iso()
        with _lock:
            conn = db.connect(self.db_path)
            try:
                # Trava de escrita ANTES de qualquer leitura (presenca/estado):
                # entre processos (CLI main.py + servico) nada le um estado que
                # outro esta prestes a fechar. Nao depende do BEGIN implicito
                # do sqlite3, que muda entre versoes do Python (secao 8).
                conn.execute('BEGIN IMMEDIATE')
                monitoramento_id = self._resolver_monitoramento(conn, monitoramento_id)
                primeira_execucao = self._e_primeira_execucao(conn)
                cur = conn.execute(
                    'INSERT INTO verificacao (iniciada_em, origem, total_ofertas, monitoramento_id)'
                    ' VALUES (?, ?, ?, ?)',
                    (agora, origem, len(ofertas), monitoramento_id)
                )
                verificacao_id = cur.lastrowid

                novidades: List[Dict[str, Any]] = []
                reaparecidos: List[Dict[str, Any]] = []
                quedas_preco: List[Dict[str, Any]] = []
                for oferta in _unicas_por_link(ofertas):
                    novidade, reaparecido, queda = self._gravar_oferta(
                        conn, verificacao_id, monitoramento_id, oferta, agora, primeira_execucao
                    )
                    if novidade is not None:
                        novidades.append(novidade)
                    if reaparecido is not None:
                        reaparecidos.append(reaparecido)
                    if queda is not None:
                        quedas_preco.append(queda)

                conn.commit()
                return {
                    'verificacao_id': verificacao_id,
                    'novidades': novidades,
                    'reaparecidos': reaparecidos,
                    'quedas_preco': quedas_preco,
                    'primeira_execucao': primeira_execucao,
                }
            except BaseException:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _e_primeira_execucao(self, conn) -> bool:
        row = conn.execute('SELECT COUNT(*) AS n FROM verificacao').fetchone()
        return row['n'] == 0

    def _resolver_monitoramento(self, conn, monitoramento_id: Optional[int]) -> int:
        """Resolve o dono da verificacao (B-019).

        Id explicito deve existir (LookupError). Nulo: resolve o UNICO
        monitoramento cadastrado — ponte da transicao pre-Fase 2 — e
        rejeita ambiguidade com varios monitoramentos.
        """
        if monitoramento_id is not None:
            row = conn.execute(
                'SELECT id FROM monitoramento WHERE id = ?', (monitoramento_id,)
            ).fetchone()
            if row is None:
                raise LookupError(f'monitoramento {monitoramento_id} nao existe')
            return monitoramento_id
        rows = conn.execute('SELECT id FROM monitoramento ORDER BY id').fetchall()
        if len(rows) == 1:
            return rows[0]['id']
        if not rows:
            raise ValueError('monitoramento_id obrigatorio: nenhum monitoramento cadastrado')
        raise ValueError(
            f'monitoramento_id obrigatorio: ha {len(rows)} monitoramentos '
            '(passar o id explicitamente)'
        )

    def _gravar_oferta(self, conn, verificacao_id: int, monitoramento_id: int,
                       oferta: Dict[str, Any], agora: str, primeira_execucao: bool):
        """Grava a oferta; retorna (novidade|None, reaparecido|None, queda|None).

        Deduplicada (docs/DESENHO_DEDUP_OFERTA.md, secao 6), em tres passos:
        1. anuncio (identidade global por link): upsert e reaparicao B-014/B-021;
        2. presenca (monitoramento, anuncio): a 1a vez neste Monitoramento grava
           a linha de entrada em `oferta` e e novidade; depois so avanca
           ultima_vez/ultimo_preco e pode ser queda (B-029);
        3. estado global do anuncio (oferta_estado): igual -> visto_ate;
           diferente -> fecha o corrente e abre outro.
        Novidade e POR MONITORAMENTO (Q8a): o mesmo anuncio pode ser
        novidade em M1 e M2.
        """
        link = normalizar_link(oferta.get('link', ''))
        if not link:
            return None, None, None

        # Estado normalizado (estado_oferta.py): vale para a entrada em
        # `oferta`, para a presenca e para o estado global.
        estado = estado_oferta.estado_da_oferta(oferta)
        anuncio_id, reaparecido = self._upsert_anuncio(
            conn, link, oferta, estado, monitoramento_id, agora)
        # A linha de entrada em `oferta` e o estado global contam a mesma
        # historia: UF, cidade e bairro ausentes herdam do estado corrente
        # (mesma localizacao), como em aplicar_observacao.
        corrente = estado_oferta.ler_estado_corrente(conn, anuncio_id)
        estado_gravado = (estado_oferta.mesclar_observacao(corrente, estado)
                          if corrente else estado)
        descobridora, queda = self._registrar_presenca(
            conn, verificacao_id, monitoramento_id, anuncio_id, link, oferta,
            estado_gravado, agora, primeira_execucao, reaparecido)
        estado_oferta.aplicar_observacao(conn, anuncio_id, estado, agora, corrente=corrente)

        novidade = self._resumo(anuncio_id, link, oferta, estado) if descobridora else None
        # return unificado: uma oferta pode ser novidade E reaparecido ao
        # mesmo tempo (m2 nunca viu o anuncio que estava excluido em m2);
        # queda so existe para anuncio ja presente e nao reaparecido.
        return novidade, reaparecido, queda

    @staticmethod
    def _resumo(anuncio_id: int, link: str, oferta: Dict[str, Any],
                estado: Dict[str, Any], **extra) -> Dict[str, Any]:
        """Item de novidade, reaparecido ou queda: os campos que o push usa."""
        return {
            'anuncio_id': anuncio_id,
            'link': link,
            'titulo': oferta.get('titulo', ''),
            'site': oferta.get('site', ''),
            'preco': estado['preco'],
            'localizacao': estado['localizacao'],
            **extra,
        }

    def _upsert_anuncio(self, conn, link: str, oferta: Dict[str, Any],
                        estado: Dict[str, Any], monitoramento_id: int, agora: str):
        """Cria ou atualiza o anuncio global. Retorna (anuncio_id, reaparecido|None).

        B-014: anuncio excluido globalmente cujo link volta e auto-desexcluido.
        B-021: idem para a exclusao escopada no monitoramento da verificacao.
        Os dois viram `reaparecido` (um so por anuncio nesta verificacao).
        """
        titulo = oferta.get('titulo', '')
        site = oferta.get('site', '')
        row = conn.execute(
            'SELECT id, excluido FROM anuncio WHERE link = ?', (link,)
        ).fetchone()
        if row is None:
            # Anuncio nunca visto em lugar nenhum
            cur = conn.execute(
                'INSERT INTO anuncio (link, titulo, site, imagem, primeira_vez, ultimo_visto)'
                ' VALUES (?, ?, ?, ?, ?, ?)',
                (link, titulo, site, oferta.get('imagem'), agora, agora)
            )
            return cur.lastrowid, None

        anuncio_id = row['id']
        reaparecido = None
        # B-014 — exclusao global (legado, ate a Fase 3 aposentar)
        if row['excluido']:
            conn.execute(
                'UPDATE anuncio SET excluido = 0, excluido_em = NULL WHERE id = ?',
                (anuncio_id,)
            )
            reaparecido = self._resumo(anuncio_id, link, oferta, estado)
        # B-021 — des-exclusao escopada no monitoramento da verificacao
        marcacao = conn.execute(
            'SELECT excluido FROM marca_anuncio'
            ' WHERE monitoramento_id = ? AND anuncio_id = ?',
            (monitoramento_id, anuncio_id)
        ).fetchone()
        if marcacao is not None and marcacao['excluido']:
            conn.execute(
                'UPDATE marca_anuncio SET excluido = 0, excluido_em = NULL'
                ' WHERE monitoramento_id = ? AND anuncio_id = ?',
                (monitoramento_id, anuncio_id)
            )
            if reaparecido is None:
                reaparecido = self._resumo(anuncio_id, link, oferta, estado)
        conn.execute(
            'UPDATE anuncio SET ultimo_visto = ?, titulo = ?, imagem = COALESCE(?, imagem)'
            ' WHERE id = ?',
            (agora, titulo, oferta.get('imagem'), anuncio_id)
        )
        return anuncio_id, reaparecido

    def _registrar_presenca(self, conn, verificacao_id: int, monitoramento_id: int,
                            anuncio_id: int, link: str, oferta: Dict[str, Any],
                            estado: Dict[str, Any], agora: str,
                            primeira_execucao: bool, reaparecido):
        """Presenca (monitoramento, anuncio). Retorna (descobridora, queda|None).

        - 1a vez neste monitoramento: grava a presenca e a linha de entrada em
          `oferta` (fotografia da descoberta). Novidade, exceto na 1a execucao
          do sistema (B-002).
        - ja presente: so avanca ultima_vez e ultimo_preco (sem linha nova em
          `oferta`). Queda de preco (B-029) contra o ultimo preco VISTO AQUI;
          reaparecido tem precedencia (um push por anuncio) e preco ausente
          nao zera a base de comparacao.
        """
        preco = estado['preco']
        presenca = conn.execute(
            'SELECT ultimo_preco FROM anuncio_monitoramento'
            ' WHERE monitoramento_id = ? AND anuncio_id = ?',
            (monitoramento_id, anuncio_id)
        ).fetchone()

        if presenca is None:
            descobridora = not primeira_execucao
            conn.execute(
                'INSERT INTO anuncio_monitoramento'
                ' (monitoramento_id, anuncio_id, primeira_vez, ultima_vez, ultimo_preco)'
                ' VALUES (?, ?, ?, ?, ?)',
                (monitoramento_id, anuncio_id, agora, agora, preco)
            )
            conn.execute(
                'INSERT OR IGNORE INTO oferta'
                ' (anuncio_id, verificacao_id, preco, localizacao, uf, cidade, bairro,'
                '  detalhes, data_leilao, descobridora, capturada_em)'
                ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    anuncio_id, verificacao_id, preco,
                    estado['localizacao'], estado['uf'], estado['cidade'], estado['bairro'],
                    estado['detalhes'], estado['data_leilao'],
                    1 if descobridora else 0, agora,
                )
            )
            return descobridora, None

        queda = None
        anterior = presenca['ultimo_preco']
        if (reaparecido is None and preco is not None and anterior is not None
                and preco < round(anterior, 2)):
            queda = self._resumo(anuncio_id, link, oferta, estado,
                                 preco_anterior=round(anterior, 2))
        conn.execute(
            'UPDATE anuncio_monitoramento'
            ' SET ultima_vez = ?, ultimo_preco = COALESCE(?, ultimo_preco)'
            ' WHERE monitoramento_id = ? AND anuncio_id = ?',
            (agora, preco, monitoramento_id, anuncio_id)
        )
        return False, queda

    # ------------------------------------------------------------------
    # B-003 — listagem paginada de anuncios
    # ------------------------------------------------------------------

    _SORT_FIELDS = {
        'ultimo_visto': 'a.ultimo_visto',
        'primeira_vez': 'a.primeira_vez',
        'preco': 'preco_atual',
        'titulo': 'a.titulo',
        'site': 'a.site',
        'localizacao': 'of.localizacao',
        'cidade': 'of.cidade',
        'uf': 'of.uf',
        'regiao': _SQL_REGIAO,
        'favorito': 'a.favorito',
        'excluido_em': 'a.excluido_em',
    }
    _DIRECTIONS = {'asc': 'ASC', 'desc': 'DESC'}
    # Colunas em que vazio = "sem dado" (fonte sem cidade/UF, oferta antiga):
    # ficam no FIM nas duas direcoes. Sem isso o ASC do SQLite (NULL primeiro)
    # abre a lista com paginas de "—".
    _SORT_VAZIOS_NO_FIM = {'cidade', 'uf', 'regiao'}

    @staticmethod
    def _lista_filtro(valor: Any) -> List[str]:
        """'SP,RJ' / ['SP', 'RJ'] / 'SP' -> ['SP', 'RJ']; vazio -> []."""
        if valor is None:
            return []
        itens = valor if isinstance(valor, (list, tuple, set)) else [valor]
        partes: List[str] = []
        for item in itens:
            partes.extend(p.strip() for p in str(item).split(','))
        return [p for p in partes if p]

    @staticmethod
    def _parse_preco(valor: Any, campo: str) -> Optional[float]:
        """Converte filtro de preco para float; ValueError vira 400 no api.py."""
        if valor is None or valor == '':
            return None
        try:
            preco = float(valor)
        except (TypeError, ValueError):
            raise ValueError(f"{campo} invalido: {valor!r}")
        if preco < 0:
            raise ValueError(f"{campo} nao pode ser negativo")
        return preco

    def listar_anuncios(self, page: int = 1, size: int = 50, sort: str = 'ultimo_visto',
                        direction: str = 'desc', favorito: Optional[bool] = None,
                        site: Optional[str] = None, uf: Optional[str] = None,
                        regiao: Optional[str] = None,
                        preco_min: Optional[float] = None, preco_max: Optional[float] = None,
                        localizacao: Optional[str] = None,
                        q: Optional[str] = None,
                        excluido: Optional[bool] = None,
                        monitoramento_id: Optional[int] = None) -> Dict[str, Any]:
        """Pagina de anuncios com preco atual (estado corrente do anuncio).

        Levanta ValueError em sort/direction/preco/uf/regiao invalidos (api.py
        converte em 400). `uf` (siglas) e `regiao` (Norte, Nordeste,
        Centro-Oeste, Sudeste, Sul) filtram pela UF da oferta atual; cada um
        aceita varios valores (lista ou texto separado por virgula, ex.
        "SP,RJ") combinados com OU. Informados juntos, valem os dois (E).
        B-013: excluido=None (default) lista so ativos; excluido=True lista
        so os excluidos (modo Restaurar).
        B-020: com monitoramento_id, a lista e a projecao das verificacoes
        daquele monitoramento (presenca em anuncio_monitoramento) e as
        marcacoes escopadas (marca_anuncio) passam a valer — favorito/exclusao
        do escopo vencem o global.
        """
        if sort not in self._SORT_FIELDS:
            raise ValueError(f"sort invalido: {sort}")
        if direction not in self._DIRECTIONS:
            raise ValueError(f"direction invalido: {direction}")
        page = max(1, int(page))
        size = min(max(1, int(size)), 200)

        preco_min = self._parse_preco(preco_min, 'preco_min')
        preco_max = self._parse_preco(preco_max, 'preco_max')
        if preco_min is not None and preco_max is not None and preco_min > preco_max:
            raise ValueError("preco_min nao pode ser maior que preco_max")

        # B-021: no escopo de um monitoramento, a marcacao escopada vence a
        # global — os MESMOS valores filtram, ordenam e voltam no item (o
        # flag devolvido nunca diverge do filtro aplicado).
        if monitoramento_id is not None:
            favorito_expr = 'COALESCE(ma.favorito, a.favorito)'
            excluido_expr = '(a.excluido = 1 OR COALESCE(ma.excluido, 0) = 1)'
            excluido_em_expr = 'COALESCE(ma.excluido_em, a.excluido_em)'
        else:
            favorito_expr = 'a.favorito'
            excluido_expr = 'a.excluido'
            excluido_em_expr = 'a.excluido_em'

        where = []
        params: List[Any] = []
        # B-013: por padrao so ativos; excluido=True lista so os excluidos
        if excluido and monitoramento_id is not None:
            # Restaurar escopado: excluido globalmente OU no escopo —
            # mesmo sem oferta propria ainda (nao depende do EXISTS escopado)
            where.append('(a.excluido = 1 OR ma.excluido = 1)')
        else:
            where.append('a.excluido = ?')
            params.append(1 if excluido else 0)
            if monitoramento_id is not None and not excluido:
                # B-021: exclusao escopada esconde na lista do dono
                where.append('(ma.excluido IS NULL OR ma.excluido = 0)')
        if favorito is not None:
            # escopado: marcacao do monitoramento vence; sem ela, cai no global
            where.append(f'{favorito_expr} = ?')
            params.append(1 if favorito else 0)
        if site:
            where.append('a.site = ?')
            params.append(site)
        ufs_filtro = self._lista_filtro(uf)
        if ufs_filtro:
            validas = [normalizar_uf(u) for u in ufs_filtro]
            invalidas = [u for u, v in zip(ufs_filtro, validas) if v is None]
            if invalidas:
                raise ValueError(f"uf invalida: {', '.join(invalidas)}")
            validas = sorted(set(validas))
            where.append(f"of.uf IN ({', '.join('?' for _ in validas)})")
            params.extend(validas)
        regioes_filtro = self._lista_filtro(regiao)
        if regioes_filtro:
            nomes = [normalizar_regiao(r) for r in regioes_filtro]
            invalidas = [r for r, n in zip(regioes_filtro, nomes) if n is None]
            if invalidas:
                raise ValueError(
                    f"regiao invalida: {', '.join(invalidas)} "
                    f"(regioes: {', '.join(REGIOES)})")
            ufs_regioes = sorted({u for n in nomes for u in REGIOES[n]})
            where.append(f"of.uf IN ({', '.join('?' for _ in ufs_regioes)})")
            params.extend(ufs_regioes)
        if preco_min is not None:
            # IS NOT NULL: oferta sem preco nao satisfaz faixa de preco
            where.append('of.preco IS NOT NULL AND of.preco >= ?')
            params.append(preco_min)
        if preco_max is not None:
            where.append('of.preco IS NOT NULL AND of.preco <= ?')
            params.append(preco_max)
        if localizacao:
            # LIKE no SQLite ja e case-insensitive para ASCII (padrao)
            where.append('of.localizacao LIKE ?')
            params.append(f'%{localizacao}%')
        if q:
            where.append('(a.titulo LIKE ? OR a.link LIKE ?)')
            params.extend([f'%{q}%', f'%{q}%'])
        if monitoramento_id is not None:
            # B-020: projecao = anuncio ja visto por este monitoramento
            # (presenca; marca_anuncio pode ainda nao existir para ele)
            where.append(
                'EXISTS (SELECT 1 FROM anuncio_monitoramento pme'
                ' WHERE pme.anuncio_id = a.id AND pme.monitoramento_id = ?)'
            )
            params.append(monitoramento_id)
        where_sql = ('WHERE ' + ' AND '.join(where)) if where else ''

        # coluna e direcao vem das whitelists _SORT_FIELDS/_DIRECTIONS (ou das
        # expressoes escopadas acima), nunca do usuario
        order_col = {
            'favorito': favorito_expr,
            'excluido_em': excluido_em_expr,
        }.get(sort, self._SORT_FIELDS[sort])
        order_dir = self._DIRECTIONS[direction]
        order_sql = f"{order_col} {order_dir}"
        if sort in self._SORT_VAZIOS_NO_FIM:
            order_sql = f"({order_col} IS NULL), {order_sql}"
        if sort == 'regiao':
            order_sql += ', of.uf ASC'   # dentro da regiao, agrupa por estado

        scoped_params: List[Any] = []
        # Estado corrente do anuncio (oferta_estado, no maximo 1 por anuncio
        # pelo indice unico parcial). Alias `of` mantido: filtros e ordenacao
        # usam as mesmas colunas. LEFT JOIN: anuncio sem estado continua
        # listado, com preco_atual NULL.
        base_join = """
            FROM anuncio a
            LEFT JOIN oferta_estado of
                   ON of.anuncio_id = a.id AND of.substituido_em IS NULL
        """
        if monitoramento_id is not None:
            base_join += (
                ' LEFT JOIN marca_anuncio ma'
                ' ON ma.anuncio_id = a.id AND ma.monitoramento_id = ?'
            )
            scoped_params.append(monitoramento_id)

        conn = db.connect(self.db_path)
        try:
            if monitoramento_id is not None:
                existe = conn.execute(
                    'SELECT 1 FROM monitoramento WHERE id = ?', (monitoramento_id,)
                ).fetchone()
                if existe is None:
                    raise LookupError(f'monitoramento {monitoramento_id} nao existe')
            total = conn.execute(
                'SELECT COUNT(*) AS n' + base_join + where_sql,
                scoped_params + params
            ).fetchone()['n']

            rows = conn.execute(
                f"""
                SELECT a.id, a.link, a.titulo, a.site, a.imagem,
                       {favorito_expr} AS favorito,
                       a.primeira_vez, a.ultimo_visto,
                       {excluido_expr} AS excluido,
                       {excluido_em_expr} AS excluido_em,
                       of.preco AS preco_atual, of.localizacao, of.uf,
                       of.cidade, of.bairro, of.data_leilao
                {base_join}
                {where_sql}
                ORDER BY {order_sql}, a.id DESC
                LIMIT ? OFFSET ?
                """,
                scoped_params + params + [size, (page - 1) * size]
            ).fetchall()

            items = [self._row_to_anuncio(r) for r in rows]
            pages = max(1, (total + size - 1) // size)
            return {'items': items, 'total': total, 'page': page, 'pages': pages}
        finally:
            conn.close()

    def listar_sites(self) -> List[str]:
        """Sites distintos com anuncios — alimenta o dropdown de filtro."""
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT DISTINCT site FROM anuncio"
                " WHERE site IS NOT NULL AND site != ''"
                " ORDER BY site COLLATE NOCASE"
            ).fetchall()
            return [r['site'] for r in rows]
        finally:
            conn.close()

    def _row_to_anuncio(self, r) -> Dict[str, Any]:
        return {
            'id': r['id'],
            'link': r['link'],
            'titulo': r['titulo'],
            'site': r['site'],
            'imagem': r['imagem'],
            'favorito': bool(r['favorito']),
            'primeira_vez': r['primeira_vez'],
            'excluido': bool(r['excluido']),
            'excluido_em': r['excluido_em'],
            'ultimo_visto': r['ultimo_visto'],
            'preco_atual': r['preco_atual'],
            'localizacao': r['localizacao'],
            'uf': r['uf'],
            'regiao': regiao_da_uf(r['uf']),
            'cidade': r['cidade'],
            'bairro': r['bairro'],
            'data_leilao': r['data_leilao'],
        }

    # ------------------------------------------------------------------
    # B-004 — favorito (sobre o Anuncio)
    # ------------------------------------------------------------------

    def alternar_favorito(self, anuncio_id: int, favorito: bool,
                          monitoramento_id: Optional[int] = None) -> bool:
        """B-021: favorito com escopo por monitoramento quando escopado.

        Sem monitoramento_id: coluna global (legado — aba Ofertas pre-Fase 4).
        Com monitoramento_id: linha em marca_anuncio (upsert pela chave).
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                if monitoramento_id is None:
                    cur = conn.execute(
                        'UPDATE anuncio SET favorito = ?, favorito_em = ? WHERE id = ?',
                        (1 if favorito else 0, _now_iso() if favorito else None, anuncio_id)
                    )
                    conn.commit()
                    if cur.rowcount == 0:
                        raise LookupError(f'anuncio {anuncio_id} nao existe')
                    return favorito
                self._validar_refs_escopo(conn, monitoramento_id, anuncio_id)
                conn.execute(
                    'INSERT INTO marca_anuncio'
                    ' (monitoramento_id, anuncio_id, favorito, favorito_em, excluido, excluido_em)'
                    ' VALUES (?, ?, ?, ?, 0, NULL)'
                    ' ON CONFLICT(monitoramento_id, anuncio_id) DO UPDATE SET'
                    ' favorito = excluded.favorito, favorito_em = excluded.favorito_em',
                    (monitoramento_id, anuncio_id, 1 if favorito else 0,
                     _now_iso() if favorito else None)
                )
                conn.commit()
                return favorito
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # B-012 / B-015 — exclusao (estado do Anuncio, mutavel)
    # ------------------------------------------------------------------

    def alternar_exclusao(self, anuncio_id: int, excluido: bool,
                          monitoramento_id: Optional[int] = None) -> bool:
        """B-021: exclusao com escopo por monitoramento quando escopada.

        Sem monitoramento_id: coluna global (legado). Idempotente.
        Invariante: nunca toca em oferta nem verificacao — so na marcacao.
        Com monitoramento_id: linha em marca_anuncio (upsert pela chave).
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                if monitoramento_id is None:
                    cur = conn.execute(
                        'UPDATE anuncio SET excluido = ?, excluido_em = ? WHERE id = ?',
                        (1 if excluido else 0, _now_iso() if excluido else None, anuncio_id)
                    )
                    conn.commit()
                    if cur.rowcount == 0:
                        raise LookupError(f'anuncio {anuncio_id} nao existe')
                    return excluido
                self._validar_refs_escopo(conn, monitoramento_id, anuncio_id)
                conn.execute(
                    'INSERT INTO marca_anuncio'
                    ' (monitoramento_id, anuncio_id, favorito, favorito_em, excluido, excluido_em)'
                    ' VALUES (?, ?, 0, NULL, ?, ?)'
                    ' ON CONFLICT(monitoramento_id, anuncio_id) DO UPDATE SET'
                    ' excluido = excluded.excluido, excluido_em = excluded.excluido_em',
                    (monitoramento_id, anuncio_id, 1 if excluido else 0,
                     _now_iso() if excluido else None)
                )
                conn.commit()
                return excluido
            finally:
                conn.close()

    def contar_excluidos(self) -> int:
        """Total de anuncios excluidos — alimenta o contador do frontend."""
        conn = db.connect(self.db_path)
        try:
            return conn.execute(
                'SELECT COUNT(*) AS n FROM anuncio WHERE excluido = 1'
            ).fetchone()['n']
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # B-005 — ofertas descobridoras de uma verificacao (deep-link)
    # ------------------------------------------------------------------

    def ofertas_da_verificacao(self, verificacao_id: int) -> List[Dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                """
                SELECT of.preco, of.localizacao, of.uf, of.cidade, of.bairro, of.data_leilao,
                       of.capturada_em, a.id AS anuncio_id, a.link, a.titulo,
                       a.site, a.imagem, a.favorito
                FROM oferta of
                JOIN anuncio a ON a.id = of.anuncio_id
                WHERE of.verificacao_id = ? AND of.descobridora = 1
                ORDER BY of.capturada_em DESC
                """,
                (verificacao_id,)
            ).fetchall()
            return [self._row_to_novidade(r) for r in rows]
        finally:
            conn.close()

    def _row_to_novidade(self, r) -> Dict[str, Any]:
        return {
            'anuncio_id': r['anuncio_id'],
            'link': r['link'],
            'titulo': r['titulo'],
            'site': r['site'],
            'imagem': r['imagem'],
            'favorito': bool(r['favorito']),
            'preco': r['preco'],
            'localizacao': r['localizacao'],
            'uf': r['uf'],
            'regiao': regiao_da_uf(r['uf']),
            'cidade': r['cidade'],
            'bairro': r['bairro'],
            'data_leilao': r['data_leilao'],
            'capturada_em': r['capturada_em'],
        }

    # ------------------------------------------------------------------
    # B-009 / B-011 — Vista (estado de leitura do usuario)
    # ------------------------------------------------------------------

    def marcar_vista(self, verificacao_id: int, vista: bool = True) -> bool:
        """Idempotente: re-marcar atualiza vista_em; descobridora intocada."""
        with _lock:
            conn = db.connect(self.db_path)
            try:
                cur = conn.execute(
                    'UPDATE verificacao SET vista = ?, vista_em = ? WHERE id = ?',
                    (1 if vista else 0, _now_iso() if vista else None, verificacao_id)
                )
                conn.commit()
                if cur.rowcount == 0:
                    raise LookupError(f'verificacao {verificacao_id} nao existe')
                return True
            finally:
                conn.close()

    def marcar_todas_vistas(self, monitoramento_id: Optional[int] = None) -> int:
        """B-011: marca todas as nao-vistas de uma vez; retorna quantas.

        Com monitoramento_id, marca so as verificacoes DAQUELE monitoramento
        (B-011 no escopo do dono) e valida a existencia dele (LookupError).
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                if monitoramento_id is not None:
                    if conn.execute('SELECT 1 FROM monitoramento WHERE id = ?',
                                    (monitoramento_id,)).fetchone() is None:
                        raise LookupError(
                            f'monitoramento {monitoramento_id} nao existe')
                    condicao_escopo = ' AND monitoramento_id = ?'
                    valores: List[Any] = [_now_iso(), monitoramento_id]
                else:
                    condicao_escopo = ''
                    valores = [_now_iso()]
                cur = conn.execute(
                    'UPDATE verificacao SET vista = 1, vista_em = ?'
                    ' WHERE vista = 0 AND EXISTS ('
                    '   SELECT 1 FROM oferta o'
                    '   WHERE o.verificacao_id = verificacao.id AND o.descobridora = 1)'
                    + condicao_escopo,
                    valores
                )
                conn.commit()
                return cur.rowcount
            finally:
                conn.close()

    def novidades_nao_vistas(self, page: int = 1, size: int = 50,
                             monitoramento_id: Optional[int] = None) -> Dict[str, Any]:
        """B-010: ofertas descobridora=1 de verificacoes vista=0, agregadas.

        Com monitoramento_id, o banner fica no escopo do dono (B-020) —
        so contam novidades de verificacoes DAQUELE monitoramento.
        Monitoramento inexistente -> LookupError (api.py converte em 404).
        """
        page = max(1, int(page))
        size = min(max(1, int(size)), 200)
        conn = db.connect(self.db_path)
        try:
            if monitoramento_id is not None:
                if conn.execute('SELECT 1 FROM monitoramento WHERE id = ?',
                                (monitoramento_id,)).fetchone() is None:
                    raise LookupError(
                        f'monitoramento {monitoramento_id} nao existe')
                escopo = ' AND v.monitoramento_id = ?'
                params_escopo: List[Any] = [monitoramento_id]
            else:
                escopo = ''
                params_escopo = []

            total = conn.execute(
                """
                SELECT COUNT(*) AS n FROM oferta of
                JOIN verificacao v ON v.id = of.verificacao_id
                WHERE of.descobridora = 1 AND v.vista = 0
                """
                + escopo,
                params_escopo
            ).fetchone()['n']

            rows = conn.execute(
                """
                SELECT of.preco, of.localizacao, of.uf, of.cidade, of.bairro, of.data_leilao,
                       of.capturada_em, v.id AS verificacao_id,
                       a.id AS anuncio_id, a.link, a.titulo, a.site, a.imagem, a.favorito
                FROM oferta of
                JOIN verificacao v ON v.id = of.verificacao_id
                JOIN anuncio a ON a.id = of.anuncio_id
                WHERE of.descobridora = 1 AND v.vista = 0
                """
                + escopo +
                """
                ORDER BY of.capturada_em DESC
                LIMIT ? OFFSET ?
                """,
                params_escopo + [size, (page - 1) * size]
            ).fetchall()
            items = []
            for r in rows:
                item = self._row_to_novidade(r)
                item['verificacao_id'] = r['verificacao_id']
                items.append(item)
            pages = max(1, (total + size - 1) // size)
            return {'items': items, 'total': total, 'page': page, 'pages': pages}
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Auditoria / debug
    # ------------------------------------------------------------------

    def listar_verificacoes(self, limit: int = 50) -> List[Dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                """
                SELECT v.id, v.iniciada_em, v.origem, v.total_ofertas,
                       v.vista, v.vista_em, v.monitoramento_id,
                       (SELECT COUNT(*) FROM oferta o
                        WHERE o.verificacao_id = v.id AND o.descobridora = 1) AS novidades
                FROM verificacao v ORDER BY v.id DESC LIMIT ?
                """,
                (int(limit),)
            ).fetchall()
            return [
                {
                    'id': r['id'],
                    'monitoramento_id': r['monitoramento_id'],
                    'iniciada_em': r['iniciada_em'],
                    'origem': r['origem'],
                    'total_ofertas': r['total_ofertas'],
                    'vista': bool(r['vista']),
                    'vista_em': r['vista_em'],
                    'novidades': r['novidades'],
                }
                for r in rows
            ]
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Monitoramentos (desenho B-016..B-024 — Fase 1, schema v4)
    # ------------------------------------------------------------------

    _FREQUENCIAS = ('30m', '1h', '2h', '6h', '12h', 'diario')
    _ESTADOS = ('ativo', 'pausado', 'arquivado')

    @staticmethod
    def _hora_valida(hora_diario: Optional[str]) -> bool:
        if not isinstance(hora_diario, str) or len(hora_diario) != 5:
            return False
        hh, mm = hora_diario[:2], hora_diario[3:]
        if not (hh.isdigit() and hora_diario[2] == ':' and mm.isdigit()):
            return False
        return 0 <= int(hh) <= 23 and 0 <= int(mm) <= 59

    def _validar_frequencia(self, frequencia: str, hora_diario: Optional[str]) -> str:
        if frequencia not in self._FREQUENCIAS:
            raise ValueError(
                f'frequencia invalida: {frequencia!r} '
                '(presets: 30m|1h|2h|6h|12h|diario)'
            )
        if frequencia == 'diario' and not self._hora_valida(hora_diario):
            raise ValueError("hora_diario obrigatorio no formato 'HH:MM' quando frequencia=diario")
        return frequencia

    @staticmethod
    def _validar_refs_escopo(conn, monitoramento_id: int, anuncio_id: int):
        if conn.execute('SELECT 1 FROM monitoramento WHERE id = ?',
                        (monitoramento_id,)).fetchone() is None:
            raise LookupError(f'monitoramento {monitoramento_id} nao existe')
        if conn.execute('SELECT 1 FROM anuncio WHERE id = ?',
                        (anuncio_id,)).fetchone() is None:
            raise LookupError(f'anuncio {anuncio_id} nao existe')

    def criar_monitoramento(self, titulo: str, frequencia: str,
                            parametros: Optional[List[Dict[str, Any]]] = None, *,
                            notificar: bool = True,
                            hora_diario: Optional[str] = None,
                            referencia: Optional[Dict[str, Any]] = None) -> int:
        """B-016: nasce Ativo e ja fica pronto para agendar (Fase 2 agenda).

        frequencia = preset aplicado ao pacote inteiro (Q15); `diario`
        exige hora_diario 'HH:MM' (Q17 — todos os parametros rodam juntos).
        """
        titulo = (titulo or '').strip()
        if not titulo:
            raise ValueError('titulo obrigatorio')
        frequencia = self._validar_frequencia(frequencia, hora_diario)
        ref_cidade, ref_uf = self._validar_referencia(referencia)
        with _lock:
            conn = db.connect(self.db_path)
            try:
                cur = conn.execute(
                    "INSERT INTO monitoramento"
                    " (titulo, estado, frequencia, hora_diario, notificar, criado_em,"
                    "  referencia_cidade, referencia_uf)"
                    " VALUES (?, 'ativo', ?, ?, ?, datetime('now'), ?, ?)",
                    (titulo, frequencia,
                     hora_diario if frequencia == 'diario' else None,
                     1 if notificar else 0, ref_cidade, ref_uf)
                )
                monitoramento_id = cur.lastrowid
                for p in parametros or []:
                    self._inserir_parametro(conn, monitoramento_id, p)
                conn.commit()
                return monitoramento_id
            finally:
                conn.close()

    @staticmethod
    def _validar_referencia(referencia: Any) -> Tuple[Optional[str], Optional[str]]:
        """Cidade de referencia do Monitoramento: {cidade, uf} ou null.

        A cidade e a UF vem da lista de municipios do front (IBGE), que
        resolve as coordenadas; aqui so confere texto e UF valida.
        """
        if referencia is None:
            return None, None
        if not isinstance(referencia, dict):
            raise ValueError("'referencia' deve ser {cidade, uf} ou null")
        cidade = limpar_texto(referencia.get('cidade'))
        uf = normalizar_uf(referencia.get('uf'))
        if cidade is None or uf is None:
            raise ValueError("referencia exige cidade e UF validas (ex.: Bauru / SP)")
        return cidade, uf

    @staticmethod
    def _inserir_parametro(conn, monitoramento_id: int,
                           parametro: Dict[str, Any]) -> int:
        modelo = (parametro.get('modelo') or '').strip() if isinstance(parametro, dict) else ''
        if not modelo:
            raise ValueError('parametro exige modelo')
        cur = conn.execute(
            'INSERT INTO monitoramento_parametro'
            ' (monitoramento_id, marca, modelo, ano_min, ano_max, preco_min, preco_max, localizacao)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (
                monitoramento_id,
                parametro.get('marca'),
                modelo,
                parametro.get('ano_min'),
                parametro.get('ano_max'),
                parametro.get('preco_min'),
                parametro.get('preco_max'),
                parametro.get('localizacao'),
            )
        )
        return cur.lastrowid

    _MONITORAMENTO_SELECT = (
        'SELECT m.*,'
        ' (SELECT COUNT(*) FROM monitoramento_parametro p'
        '   WHERE p.monitoramento_id = m.id) AS n_parametros,'
        ' (SELECT COUNT(*) FROM verificacao v'
        '   WHERE v.monitoramento_id = m.id) AS n_verificacoes'
        ' FROM monitoramento m'
    )

    def listar_monitoramentos(self) -> List[Dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                self._MONITORAMENTO_SELECT + ' ORDER BY m.id'
            ).fetchall()
            return [self._row_to_monitoramento(r) for r in rows]
        finally:
            conn.close()

    def obter_monitoramento(self, monitoramento_id: int) -> Dict[str, Any]:
        conn = db.connect(self.db_path)
        try:
            row = conn.execute(
                self._MONITORAMENTO_SELECT + ' WHERE m.id = ?', (monitoramento_id,)
            ).fetchone()
            if row is None:
                raise LookupError(f'monitoramento {monitoramento_id} nao existe')
            return self._row_to_monitoramento(row)
        finally:
            conn.close()

    @staticmethod
    def _row_to_monitoramento(r) -> Dict[str, Any]:
        return {
            'id': r['id'],
            'titulo': r['titulo'],
            'estado': r['estado'],
            'frequencia': r['frequencia'],
            'hora_diario': r['hora_diario'],
            'cron': r['cron'],
            'notificar': bool(r['notificar']),
            'ultima_execucao': r['ultima_execucao'],
            'ultima_falha': r['ultima_falha'],
            'criado_em': r['criado_em'],
            'n_parametros': r['n_parametros'],
            'n_verificacoes': r['n_verificacoes'],
            'referencia': (
                {'cidade': r['referencia_cidade'], 'uf': r['referencia_uf']}
                if r['referencia_cidade'] else None
            ),
        }

    def atualizar_monitoramento(self, monitoramento_id: int, *,
                                titulo: Optional[str] = None,
                                frequencia: Optional[str] = None,
                                hora_diario: Optional[str] = None,
                                notificar: Optional[bool] = None,
                                parametros: Optional[List[Dict[str, Any]]] = None,
                                referencia: Any = REFERENCIA_NAO_INFORMADA) -> Dict[str, Any]:
        """B-017: edita o pacote (o re-agendamento em si e da Fase 2).

        frequencia != diario limpa hora_diario; frequencia=diario exige
        hora_diario nova ou ja persistida. parametros=list SUBSTITUI todos.
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                atual = conn.execute(
                    'SELECT * FROM monitoramento WHERE id = ?', (monitoramento_id,)
                ).fetchone()
                if atual is None:
                    raise LookupError(f'monitoramento {monitoramento_id} nao existe')

                if frequencia is not None:
                    self._validar_frequencia(
                        frequencia,
                        hora_diario if hora_diario is not None else atual['hora_diario']
                    )
                    nova_hora = hora_diario if frequencia == 'diario' else None
                else:
                    nova_hora = atual['hora_diario']
                    if hora_diario is not None:
                        if atual['frequencia'] != 'diario':
                            raise ValueError('hora_diario so vale para frequencia=diario')
                        self._validar_frequencia('diario', hora_diario)
                        nova_hora = hora_diario

                campos: List[str] = []
                valores: List[Any] = []
                if titulo is not None:
                    titulo = (titulo or '').strip()
                    if not titulo:
                        raise ValueError('titulo obrigatorio')
                    campos.append('titulo = ?')
                    valores.append(titulo)
                if frequencia is not None:
                    campos.append('frequencia = ?')
                    valores.append(frequencia)
                    campos.append('hora_diario = ?')
                    valores.append(nova_hora)
                elif hora_diario is not None:
                    campos.append('hora_diario = ?')
                    valores.append(nova_hora)
                if notificar is not None:
                    campos.append('notificar = ?')
                    valores.append(1 if notificar else 0)
                if referencia is not REFERENCIA_NAO_INFORMADA:
                    ref_cidade, ref_uf = self._validar_referencia(referencia)
                    campos.append('referencia_cidade = ?')
                    valores.append(ref_cidade)
                    campos.append('referencia_uf = ?')
                    valores.append(ref_uf)
                if not campos and parametros is None:
                    raise ValueError('nada para atualizar')
                if campos:
                    valores.append(monitoramento_id)
                    conn.execute(
                        'UPDATE monitoramento SET ' + ', '.join(campos) + ' WHERE id = ?',
                        valores
                    )
                if parametros is not None:
                    conn.execute(
                        'DELETE FROM monitoramento_parametro WHERE monitoramento_id = ?',
                        (monitoramento_id,)
                    )
                    for p in parametros:
                        self._inserir_parametro(conn, monitoramento_id, p)
                conn.commit()
            finally:
                conn.close()
        return self.obter_monitoramento(monitoramento_id)

    def alternar_estado_monitoramento(self, monitoramento_id: int, estado: str) -> str:
        """B-022: ativo executa; pausado interrompe (retomavel); arquivado
        mantem lista/historico visiveis, sem agendar."""
        if estado not in self._ESTADOS:
            raise ValueError(f"estado invalido: {estado!r} (estados: ativo|pausado|arquivado)")
        with _lock:
            conn = db.connect(self.db_path)
            try:
                cur = conn.execute(
                    'UPDATE monitoramento SET estado = ? WHERE id = ?',
                    (estado, monitoramento_id)
                )
                conn.commit()
                if cur.rowcount == 0:
                    raise LookupError(f'monitoramento {monitoramento_id} nao existe')
                return estado
            finally:
                conn.close()

    def deletar_monitoramento(self, monitoramento_id: int) -> None:
        """B-023: DESTRUTIVO — verificacoes, ofertas e marcacoes somem juntos.

        Anuncios NAO sao removidos (Q8a: identidade global por link — o
        mesmo anuncio pode viver em outro monitoramento). Parametros, marcas
        e presenca caem no ON DELETE CASCADE; ofertas e verificacoes sao
        removidas explicitamente (oferta nao tem cascade para verificacao).
        Estados (oferta_estado) ficam: sao globais por anuncio (D5).
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                if conn.execute('SELECT 1 FROM monitoramento WHERE id = ?',
                                (monitoramento_id,)).fetchone() is None:
                    raise LookupError(f'monitoramento {monitoramento_id} nao existe')
                conn.execute(
                    'DELETE FROM oferta WHERE verificacao_id IN'
                    ' (SELECT id FROM verificacao WHERE monitoramento_id = ?)',
                    (monitoramento_id,)
                )
                conn.execute(
                    'DELETE FROM verificacao WHERE monitoramento_id = ?',
                    (monitoramento_id,)
                )
                conn.execute('DELETE FROM monitoramento WHERE id = ?', (monitoramento_id,))
                conn.commit()
            finally:
                conn.close()

    def registrar_execucao(self, monitoramento_id: int, ok: bool,
                           mensagem: Optional[str] = None) -> None:
        """B-026: registra o desfecho de uma execucao agendada (Fase 2).

        ok=True  -> ultima_execucao = agora (ultima_falha preservada: o
                    painel ve a recuperacao comparando os dois timestamps).
        ok=False -> ultima_falha = "<timestamp> — <mensagem>" (sem push — Q13).
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                if conn.execute('SELECT 1 FROM monitoramento WHERE id = ?',
                                (monitoramento_id,)).fetchone() is None:
                    raise LookupError(f'monitoramento {monitoramento_id} nao existe')
                if ok:
                    conn.execute(
                        'UPDATE monitoramento SET ultima_execucao = ? WHERE id = ?',
                        (_now_iso(), monitoramento_id))
                else:
                    conn.execute(
                        'UPDATE monitoramento SET ultima_falha = ? WHERE id = ?',
                        (f'{_now_iso()} — {(mensagem or "erro desconhecido")[:400]}',
                         monitoramento_id))
                conn.commit()
            finally:
                conn.close()

    def resumo_monitoramentos(self) -> Dict[int, Dict[str, int]]:
        """B-024: contagens do painel por monitoramento.

        n_ofertas   = anuncios na projecao do monitoramento (presenca —
                      mesma fonte do EXISTS de listar_anuncios(monitoramento_id=...));
        n_novidades = badge: ofertas descobridora=1 em verificacoes vista=0
                      do dono.
        """
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                """
                SELECT m.id,
                  (SELECT COUNT(*) FROM anuncio_monitoramento p
                   WHERE p.monitoramento_id = m.id) AS n_ofertas,
                  (SELECT COUNT(*) FROM oferta o
                   JOIN verificacao v ON v.id = o.verificacao_id
                   WHERE v.monitoramento_id = m.id
                     AND o.descobridora = 1 AND v.vista = 0
                  ) AS n_novidades
                FROM monitoramento m
                """
            ).fetchall()
            return {r['id']: {'n_ofertas': r['n_ofertas'],
                              'n_novidades': r['n_novidades']}
                    for r in rows}
        finally:
            conn.close()

    def listar_parametros(self, monitoramento_id: int) -> List[Dict[str, Any]]:
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                'SELECT id, monitoramento_id, marca, modelo, ano_min, ano_max,'
                ' preco_min, preco_max, localizacao'
                ' FROM monitoramento_parametro WHERE monitoramento_id = ? ORDER BY id',
                (monitoramento_id,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
