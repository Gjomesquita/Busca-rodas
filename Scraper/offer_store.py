"""Persistencia do historico de ofertas em SQLite.

Design: docs/DESENHO_ABA_OFERTAS.md (secoes 2, 3 e 5).
Glossario: docs/CONTEXT.md — Anuncio (identidade estavel = link), Oferta
(fotografia temporal), Verificacao (execucao do scraper), Novidade
(descobridora=1), Vista (estado de leitura do usuario), Favorito (sobre o
Anuncio).

Somente stdlib — NAO importar fastapi/apscheduler/pywebpush aqui.
Thread-safety: um lock global protege escritas (cron + FastAPI no mesmo
processo); leituras usam conexoes curtas.
"""

import json
import os
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

import db

_lock = threading.Lock()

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


class OfferStore:
    """Persiste verificacoes/ofertas/anuncios e expoe queries paginadas."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or db.get_db_path()
        db.init_db(self.db_path)

    # ------------------------------------------------------------------
    # B-001 / B-002 — registrar verificacao
    # ------------------------------------------------------------------

    def registrar_verificacao(self, ofertas: List[Dict[str, Any]], origem: str = 'manual') -> Dict[str, Any]:
        """Grava 1 verificacao e suas ofertas; retorna resumo da execucao.

        Regras:
        - identidade do anuncio = link normalizado (mudanca de preco NAO cria
          novo anuncio — glossario Anuncio/Oferta)
        - descobridora=1 apenas na oferta de um anuncio nunca antes visto
        - primeira_execucao=True popula a base e nao gera novidades
        - falha de DB nao derruba o chamador: excecoes propagam para quem
          decide (api.py loga e segue)
        """
        agora = _now_iso()
        with _lock:
            conn = db.connect(self.db_path)
            try:
                primeira_execucao = self._e_primeira_execucao(conn)
                cur = conn.execute(
                    'INSERT INTO verificacao (iniciada_em, origem, total_ofertas)'
                    ' VALUES (?, ?, ?)',
                    (agora, origem, len(ofertas))
                )
                verificacao_id = cur.lastrowid

                novidades: List[Dict[str, Any]] = []
                reaparecidos: List[Dict[str, Any]] = []
                for oferta in ofertas:
                    novidade, reaparecido = self._gravar_oferta(
                        conn, verificacao_id, oferta, agora, primeira_execucao
                    )
                    if novidade is not None:
                        novidades.append(novidade)
                    if reaparecido is not None:
                        reaparecidos.append(reaparecido)

                conn.commit()
                return {
                    'verificacao_id': verificacao_id,
                    'novidades': novidades,
                    'reaparecidos': reaparecidos,
                    'primeira_execucao': primeira_execucao,
                }
            finally:
                conn.close()

    def _e_primeira_execucao(self, conn) -> bool:
        row = conn.execute('SELECT COUNT(*) AS n FROM verificacao').fetchone()
        return row['n'] == 0

    def _gravar_oferta(self, conn, verificacao_id: int, oferta: Dict[str, Any],
                       agora: str, primeira_execucao: bool):
        """Grava a oferta; retorna (novidade|None, reaparecido|None).

        B-014: anuncio excluido cujo link volta na fonte e auto-desexcluido
        (exclusao e estado mutavel — glossario "Exclusao") e reportado como
        reaparecido para disparo de notificacao.
        """
        link = normalizar_link(oferta.get('link', ''))
        if not link:
            return None, None

        titulo = oferta.get('titulo', '')
        site = oferta.get('site', '')
        preco = oferta.get('preco')
        if preco is not None:
            try:
                preco = float(preco)
            except (TypeError, ValueError):
                preco = None

        row = conn.execute(
            'SELECT id, excluido FROM anuncio WHERE link = ?', (link,)
        ).fetchone()

        reaparecido = None
        descobridora = 0
        if row is None:
            # Anuncio nunca visto — descobridora=1 (exceto na 1a execucao,
            # que so povoa a base: B-002)
            descobridora = 0 if primeira_execucao else 1
            cur = conn.execute(
                'INSERT INTO anuncio (link, titulo, site, imagem, primeira_vez, ultimo_visto)'
                ' VALUES (?, ?, ?, ?, ?, ?)',
                (link, titulo, site, oferta.get('imagem'), agora, agora)
            )
            anuncio_id = cur.lastrowid
        else:
            anuncio_id = row['id']
            if row['excluido']:
                # Auto-reaparição (B-014): a fonte publicou o link de novo.
                conn.execute(
                    'UPDATE anuncio SET excluido = 0, excluido_em = NULL WHERE id = ?',
                    (anuncio_id,)
                )
                reaparecido = {
                    'anuncio_id': anuncio_id,
                    'link': link,
                    'titulo': titulo,
                    'site': site,
                    'preco': preco,
                    'localizacao': oferta.get('localizacao'),
                }
            conn.execute(
                'UPDATE anuncio SET ultimo_visto = ?, titulo = ?, imagem = COALESCE(?, imagem)'
                ' WHERE id = ?',
                (agora, titulo, oferta.get('imagem'), anuncio_id)
            )

        conn.execute(
            'INSERT OR IGNORE INTO oferta'
            ' (anuncio_id, verificacao_id, preco, localizacao, uf, detalhes,'
            '  data_leilao, descobridora, capturada_em)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                anuncio_id, verificacao_id, preco,
                oferta.get('localizacao'), oferta.get('uf'),
                json.dumps(oferta.get('detalhes'), ensure_ascii=False) if oferta.get('detalhes') else None,
                oferta.get('data_leilao'),
                descobridora, agora,
            )
        )

        if descobridora:
            return {
                'anuncio_id': anuncio_id,
                'link': link,
                'titulo': titulo,
                'site': site,
                'preco': preco,
                'localizacao': oferta.get('localizacao'),
            }, None
        return None, reaparecido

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
        'favorito': 'a.favorito',
        'excluido_em': 'a.excluido_em',
    }
    _DIRECTIONS = {'asc': 'ASC', 'desc': 'DESC'}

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
                        preco_min: Optional[float] = None, preco_max: Optional[float] = None,
                        localizacao: Optional[str] = None,
                        q: Optional[str] = None,
                        excluido: Optional[bool] = None) -> Dict[str, Any]:
        """Pagina de anuncios com preco atual (oferta mais recente).

        Levanta ValueError em sort/direction/preco invalidos (api.py converte em 400).
        B-013: excluido=None (default) lista so ativos; excluido=True lista
        so os excluidos (modo Restaurar).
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

        where = []
        params: List[Any] = []
        # B-013: por padrao so ativos; excluido=True lista so os excluidos
        where.append('a.excluido = ?')
        params.append(1 if excluido else 0)
        if favorito is not None:
            where.append('a.favorito = ?')
            params.append(1 if favorito else 0)
        if site:
            where.append('a.site = ?')
            params.append(site)
        if uf:
            where.append('of.uf = ?')
            params.append(uf.upper())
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
        where_sql = ('WHERE ' + ' AND '.join(where)) if where else ''

        order_col = self._SORT_FIELDS[sort]
        order_dir = self._DIRECTIONS[direction]

        base_join = """
            FROM anuncio a
            JOIN oferta of ON of.id = (
                SELECT o2.id FROM oferta o2
                WHERE o2.anuncio_id = a.id
                ORDER BY o2.capturada_em DESC, o2.id DESC
                LIMIT 1
            )
        """

        conn = db.connect(self.db_path)
        try:
            total = conn.execute(
                'SELECT COUNT(*) AS n' + base_join + where_sql,
                params
            ).fetchone()['n']

            rows = conn.execute(
                f"""
                SELECT a.id, a.link, a.titulo, a.site, a.imagem, a.favorito,
                       a.primeira_vez, a.ultimo_visto, a.excluido, a.excluido_em,
                       of.preco AS preco_atual, of.localizacao, of.uf,
                       of.data_leilao
                {base_join}
                {where_sql}
                ORDER BY {order_col} {order_dir}, a.id DESC
                LIMIT ? OFFSET ?
                """,
                params + [size, (page - 1) * size]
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
            'data_leilao': r['data_leilao'],
        }

    # ------------------------------------------------------------------
    # B-004 — favorito (sobre o Anuncio)
    # ------------------------------------------------------------------

    def alternar_favorito(self, anuncio_id: int, favorito: bool) -> bool:
        with _lock:
            conn = db.connect(self.db_path)
            try:
                cur = conn.execute(
                    'UPDATE anuncio SET favorito = ?, favorito_em = ? WHERE id = ?',
                    (1 if favorito else 0, _now_iso() if favorito else None, anuncio_id)
                )
                conn.commit()
                if cur.rowcount == 0:
                    raise LookupError(f'anuncio {anuncio_id} nao existe')
                return favorito
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # B-012 / B-015 — exclusao (estado do Anuncio, mutavel)
    # ------------------------------------------------------------------

    def alternar_exclusao(self, anuncio_id: int, excluido: bool) -> bool:
        """Marca/desmarca o anuncio como excluido. Idempotente.

        Invariante: nunca toca em oferta nem verificacao — so no anuncio.
        """
        with _lock:
            conn = db.connect(self.db_path)
            try:
                cur = conn.execute(
                    'UPDATE anuncio SET excluido = ?, excluido_em = ? WHERE id = ?',
                    (1 if excluido else 0, _now_iso() if excluido else None, anuncio_id)
                )
                conn.commit()
                if cur.rowcount == 0:
                    raise LookupError(f'anuncio {anuncio_id} nao existe')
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
                SELECT of.preco, of.localizacao, of.uf, of.data_leilao,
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

    def marcar_todas_vistas(self) -> int:
        """B-011: marca todas as nao-vistas de uma vez; retorna quantas."""
        with _lock:
            conn = db.connect(self.db_path)
            try:
                agora = _now_iso()
                cur = conn.execute(
                    'UPDATE verificacao SET vista = 1, vista_em = ?'
                    ' WHERE vista = 0 AND EXISTS ('
                    '   SELECT 1 FROM oferta o'
                    '   WHERE o.verificacao_id = verificacao.id AND o.descobridora = 1)',
                    (agora,)
                )
                conn.commit()
                return cur.rowcount
            finally:
                conn.close()

    def novidades_nao_vistas(self, page: int = 1, size: int = 50) -> Dict[str, Any]:
        """B-010: ofertas descobridora=1 de verificacoes vista=0, agregadas."""
        page = max(1, int(page))
        size = min(max(1, int(size)), 200)
        conn = db.connect(self.db_path)
        try:
            total = conn.execute(
                """
                SELECT COUNT(*) AS n FROM oferta of
                JOIN verificacao v ON v.id = of.verificacao_id
                WHERE of.descobridora = 1 AND v.vista = 0
                """
            ).fetchone()['n']

            rows = conn.execute(
                """
                SELECT of.preco, of.localizacao, of.uf, of.data_leilao,
                       of.capturada_em, v.id AS verificacao_id,
                       a.id AS anuncio_id, a.link, a.titulo, a.site, a.imagem, a.favorito
                FROM oferta of
                JOIN verificacao v ON v.id = of.verificacao_id
                JOIN anuncio a ON a.id = of.anuncio_id
                WHERE of.descobridora = 1 AND v.vista = 0
                ORDER BY of.capturada_em DESC
                LIMIT ? OFFSET ?
                """,
                (size, (page - 1) * size)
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
                       v.vista, v.vista_em,
                       (SELECT COUNT(*) FROM oferta o
                        WHERE o.verificacao_id = v.id AND o.descobridora = 1) AS novidades
                FROM verificacao v ORDER BY v.id DESC LIMIT ?
                """,
                (int(limit),)
            ).fetchall()
            return [
                {
                    'id': r['id'],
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
