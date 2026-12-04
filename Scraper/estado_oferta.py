"""Estado da oferta: normalizacao e comparacao (deduplicacao de oferta).

Design: docs/DESENHO_DEDUP_OFERTA.md (secoes 4 e 5). Somente stdlib.

Um "estado" e o conjunto preco + localizacao + UF + detalhes + data do
leilao de um anuncio. A tabela `oferta_estado` (schema v5) so ganha linha
nova quando o estado MUDA; para isso, valores equivalentes precisam ser
iguais depois de normalizados (`45000` == `'45000.0'`, `''` == `None`,
detalhes com chaves em outra ordem, etc.).

`cidade` e `bairro` acompanham o estado, mas ficam FORA da chave: derivam
da mesma fonte que `localizacao` e `uf` (secao 5.1).
"""

import json
import math
from typing import Any, Dict, Optional, Tuple

from localizacao import limpar_texto, normalizar_localizacao, normalizar_uf

# Campos que definem se o estado mudou (ordem estavel = tupla comparavel)
CAMPOS_CHAVE = ('preco', 'localizacao', 'uf', 'detalhes', 'data_leilao')
# Campos gravados junto com o estado, fora da chave
CAMPOS_EXTRA = ('cidade', 'bairro')
CAMPOS_ESTADO = CAMPOS_CHAVE + CAMPOS_EXTRA


def normalizar_preco(valor: Any) -> Optional[float]:
    """float arredondado a 2 casas; vazio, nao numerico, NaN/inf -> None."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, str):
        valor = valor.strip()
        if not valor:
            return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if math.isnan(numero) or math.isinf(numero):
        return None
    return round(numero, 2)


def _json_canonico(valor: Any) -> str:
    return json.dumps(valor, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def normalizar_detalhes(valor: Any) -> Optional[str]:
    """JSON canonico (chaves ordenadas, sem espacos) ou None.

    Aceita dict/list (vindo da coleta) ou string JSON (vindo do banco).
    Vazio ({} / [] / '' / None) -> None. JSON invalido -> texto com strip.
    """
    if valor is None:
        return None
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        try:
            valor = json.loads(texto)
        except ValueError:
            return limpar_texto(texto)
    if isinstance(valor, (dict, list)):
        return _json_canonico(valor) if valor else None
    if isinstance(valor, str):
        return limpar_texto(valor)
    return _json_canonico(valor)


def estado_da_oferta(oferta: Dict[str, Any]) -> Dict[str, Any]:
    """Estado normalizado de uma oferta (dict da coleta ou dict(linha do banco))."""
    get = oferta.get
    return {
        'preco': normalizar_preco(get('preco')),
        'localizacao': normalizar_localizacao(get('localizacao')),
        'uf': normalizar_uf(get('uf')),
        'detalhes': normalizar_detalhes(get('detalhes')),
        'data_leilao': limpar_texto(get('data_leilao')),
        'cidade': limpar_texto(get('cidade')),
        'bairro': limpar_texto(get('bairro')),
    }


def chave_estado(estado: Dict[str, Any]) -> Tuple[Any, ...]:
    """Tupla comparavel com os campos da chave (estado ja normalizado)."""
    return tuple(estado.get(c) for c in CAMPOS_CHAVE)


def mesclar_observacao(atual: Dict[str, Any], novo: Dict[str, Any]) -> Dict[str, Any]:
    """Observacao nova vista sobre o estado atual (risco 2b do desenho).

    UF ausente na observacao (ex.: payload interno da OLX faltou nessa
    verificacao) e "nao observada", nao "mudou para vazio": herda UF, cidade
    e bairro do estado atual, mas SO se a localizacao for a mesma. Com outra
    localizacao (ex.: mudou de cidade) a UF antiga nao vale para o lugar novo
    e fica vazia.
    """
    resultado = dict(novo)
    if resultado.get('localizacao') != atual.get('localizacao'):
        return resultado
    for campo in ('uf', 'cidade', 'bairro'):
        if resultado.get(campo) is None and atual.get(campo) is not None:
            resultado[campo] = atual[campo]
    return resultado


def mesmo_estado(atual: Dict[str, Any], novo: Dict[str, Any]) -> bool:
    """True se `novo` (normalizado) nao muda o estado `atual` (normalizado)."""
    return chave_estado(atual) == chave_estado(mesclar_observacao(atual, novo))


# ------------------------------------------------------------------
# Operacoes na tabela oferta_estado (schema v5). Recebem a conexao e
# NAO fazem commit: quem chama controla a transacao (migracao no boot,
# gravacao da verificacao no lote 4).
# ------------------------------------------------------------------

def ler_estado_corrente(conn, anuncio_id: int) -> Optional[Dict[str, Any]]:
    """Linha corrente (substituido_em IS NULL) como dict, ou None."""
    row = conn.execute(
        'SELECT * FROM oferta_estado WHERE anuncio_id = ? AND substituido_em IS NULL',
        (anuncio_id,)
    ).fetchone()
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def inserir_estado(conn, anuncio_id: int, estado: Dict[str, Any],
                   vigente_desde: str, visto_ate: Optional[str] = None) -> int:
    campos = ', '.join(CAMPOS_ESTADO)
    marcas = ', '.join('?' for _ in CAMPOS_ESTADO)
    cur = conn.execute(
        f'INSERT INTO oferta_estado (anuncio_id, {campos}, vigente_desde, visto_ate)'
        f' VALUES (?, {marcas}, ?, ?)',
        (anuncio_id, *(estado.get(c) for c in CAMPOS_ESTADO),
         vigente_desde, visto_ate or vigente_desde)
    )
    return cur.lastrowid


def aplicar_observacao(conn, anuncio_id: int, estado: Dict[str, Any], instante: str,
                       corrente: Optional[Dict[str, Any]] = None) -> str:
    """Registra que `estado` (normalizado) foi visto em `instante`.

    - sem estado corrente -> insere ('novo');
    - igual ao corrente   -> so avanca visto_ate ('igual');
    - diferente           -> fecha o corrente (substituido_em = instante) e
                             DEPOIS insere o novo ('mudou') — a ordem
                             respeita o indice unico parcial do corrente.
    `corrente` pode ser passado por quem ja o leu (evita releitura).
    """
    if corrente is None:
        corrente = ler_estado_corrente(conn, anuncio_id)
    if corrente is None:
        inserir_estado(conn, anuncio_id, estado, instante)
        return 'novo'
    if mesmo_estado(corrente, estado):
        conn.execute(
            'UPDATE oferta_estado SET visto_ate = MAX(visto_ate, ?) WHERE id = ?',
            (instante, corrente['id'])
        )
        return 'igual'
    conn.execute('UPDATE oferta_estado SET substituido_em = ? WHERE id = ?',
                 (instante, corrente['id']))
    inserir_estado(conn, anuncio_id, mesclar_observacao(corrente, estado), instante)
    return 'mudou'
