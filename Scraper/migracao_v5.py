"""Migracao v4 -> v5: presenca por Monitoramento + estado da oferta.

Design: docs/DESENHO_DEDUP_OFERTA.md (secoes 4 e 10). Fica fora de db.py para
que db.py cuide so de conexao, schema e migracoes simples; db.init_db chama
este modulo. So stdlib, estado_oferta e sqlite_util (nunca importa db).

- backup nao destrutivo antes de migrar um banco v4 com dados;
- migrar_v5: semeia a presenca e o estado CORRENTE de cada anuncio (D4: sem
  converter o historico) e so entao carimba 5, numa unica transacao;
- reconciliacao a cada boot: absorve ofertas gravadas depois da ultima
  sincronizacao (codigo pre-lote 4, ou rollback para o codigo v4, secao 12).
"""

import os
import sqlite3

import estado_oferta
import sqlite_util

# Versao em que entram presenca + estado da oferta (lote 2 da deduplicacao)
VERSAO_DEDUP = 5

# Banco imediatamente anterior (v4, Monitoramentos). Bancos pre-v4 nao chegam
# aqui: db.init_db os arquiva e recria ja na v5.
_VERSAO_ANTERIOR = VERSAO_DEDUP - 1


def precisa_backup_pre_v5(path):
    """Banco v4 COM verificacoes que ainda nao passou pela v5."""
    if not os.path.exists(path) or not sqlite_util.tabela_existe(path, 'verificacao'):
        return False
    if sqlite_util.versao_schema(path) != _VERSAO_ANTERIOR:
        return False
    conn = sqlite3.connect(path)
    try:
        return conn.execute('SELECT 1 FROM verificacao LIMIT 1').fetchone() is not None
    finally:
        conn.close()


def backup_pre_v5(path):
    """Copia consistente NAO destrutiva antes da migracao v5 (`*-pre-v5.db`).

    O original continua no lugar e e migrado em seguida; o backup e o plano B
    de rollback (secao 12). Nunca sobrescreve: se o backup ja existe, ele e
    REAPROVEITADO em vez de criar outro. Sem isso, uma migracao que falha a
    cada boot (o rollback deixa o banco na v4, sem ninguem gravando nele)
    acumularia uma copia por boot.
    """
    raiz, ext = os.path.splitext(path)
    destino = f'{raiz}-pre-v5{ext}'
    if os.path.exists(destino):
        return destino
    sqlite_util.vacuum_into(path, destino)
    return destino


def migrar_v5(conn):
    """v4 -> v5 e reconciliacao a cada boot, numa transacao unica.

    Na migracao (versao < 5): semeia a presenca e o estado CORRENTE de cada
    anuncio a partir das ofertas existentes (D4: sem converter historico)
    e so entao carimba 5. Em boots seguintes: se ha ofertas gravadas depois
    da ultima sincronizacao (codigo pre-lote 4, ou rollback para a v4),
    aplica a mesma regra a elas. Falha = rollback: versao e tabelas novas
    ficam como estavam e o boot seguinte tenta de novo.
    """
    if conn.in_transaction:
        conn.commit()
    conn.execute('BEGIN IMMEDIATE')
    try:
        migrando = sqlite_util.versao_conn(conn) < VERSAO_DEDUP
        if migrando or precisa_reconciliar(conn):
            _sincronizar_presenca(conn)
            _sincronizar_estados(conn)
        if migrando:
            sqlite_util.carimbar_versao(conn, VERSAO_DEDUP)
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def precisa_reconciliar(conn):
    """Ha oferta mais nova que a ultima presenca sincronizada? (barato)"""
    row = conn.execute(
        "SELECT (SELECT MAX(capturada_em) FROM oferta) AS ult_oferta,"
        " (SELECT MAX(ultima_vez) FROM anuncio_monitoramento) AS ult_presenca"
    ).fetchone()
    if row['ult_oferta'] is None:
        return False
    return row['ult_presenca'] is None or row['ult_oferta'] > row['ult_presenca']


def _sincronizar_presenca(conn):
    """Upsert da presenca a partir de oferta x verificacao (idempotente).

    ultimo_preco = preco nao nulo mais recente do par; so substitui o
    gravado quando a observacao e mais nova que a ultima sincronizada.
    `WHERE true`: exigido pelo SQLite para upsert com INSERT ... SELECT.
    """
    conn.execute(
        """
        INSERT INTO anuncio_monitoramento
            (monitoramento_id, anuncio_id, primeira_vez, ultima_vez, ultimo_preco)
        SELECT v.monitoramento_id, o.anuncio_id,
               MIN(o.capturada_em), MAX(o.capturada_em),
               (SELECT o2.preco FROM oferta o2
                JOIN verificacao v2 ON v2.id = o2.verificacao_id
                WHERE o2.anuncio_id = o.anuncio_id
                  AND v2.monitoramento_id = v.monitoramento_id
                  AND o2.preco IS NOT NULL
                ORDER BY o2.capturada_em DESC, o2.id DESC LIMIT 1)
        FROM oferta o
        JOIN verificacao v ON v.id = o.verificacao_id
        WHERE true
        GROUP BY v.monitoramento_id, o.anuncio_id
        ON CONFLICT (monitoramento_id, anuncio_id) DO UPDATE SET
            primeira_vez = MIN(anuncio_monitoramento.primeira_vez, excluded.primeira_vez),
            ultimo_preco = CASE
                WHEN excluded.ultima_vez > anuncio_monitoramento.ultima_vez
                THEN COALESCE(excluded.ultimo_preco, anuncio_monitoramento.ultimo_preco)
                ELSE anuncio_monitoramento.ultimo_preco END,
            ultima_vez = MAX(anuncio_monitoramento.ultima_vez, excluded.ultima_vez)
        """
    )


_COLUNAS_OBSERVACAO = ('o.id, o.preco, o.localizacao, o.uf, o.detalhes, o.data_leilao,'
                       ' o.cidade, o.bairro, o.capturada_em')


def _sincronizar_estados(conn):
    """Estado de cada anuncio com oferta mais nova que o estado gravado.

    Sem estado ainda -> semeia so o CORRENTE (D4). Com estado corrente ->
    aplica, em ordem, as ofertas posteriores a visto_ate (historico daqui
    para frente).
    """
    pendentes = conn.execute(
        """
        SELECT m.anuncio_id, e.visto_ate
        FROM (SELECT anuncio_id, MAX(capturada_em) AS ultima
              FROM oferta GROUP BY anuncio_id) m
        LEFT JOIN oferta_estado e
               ON e.anuncio_id = m.anuncio_id AND e.substituido_em IS NULL
        WHERE e.id IS NULL OR e.visto_ate < m.ultima
        """
    ).fetchall()
    for p in pendentes:
        if p['visto_ate'] is None:
            _semear_estado_corrente(conn, p['anuncio_id'])
            continue
        novas = conn.execute(
            f'SELECT {_COLUNAS_OBSERVACAO} FROM oferta o'
            ' WHERE o.anuncio_id = ? AND o.capturada_em > ?'
            ' ORDER BY o.capturada_em, o.id',
            (p['anuncio_id'], p['visto_ate'])
        ).fetchall()
        for obs in novas:
            estado_oferta.aplicar_observacao(
                conn, p['anuncio_id'], estado_oferta.estado_da_oferta(dict(obs)),
                obs['capturada_em'])


def _semear_estado_corrente(conn, anuncio_id):
    """Estado corrente = sequencia final de ofertas iguais (D4: so ele).

    vigente_desde = 1a oferta da sequencia final; visto_ate = a mais recente;
    os valores sao dobrados em ordem (UF nao observada herda a anterior).
    """
    linhas = conn.execute(
        f'SELECT {_COLUNAS_OBSERVACAO} FROM oferta o WHERE o.anuncio_id = ?'
        ' ORDER BY o.capturada_em DESC, o.id DESC',
        (anuncio_id,)
    ).fetchall()
    if not linhas:
        return
    observacoes = [(estado_oferta.estado_da_oferta(dict(r)), r['capturada_em']) for r in linhas]
    mais_recente = observacoes[0][0]
    inicio = 0
    while (inicio + 1 < len(observacoes)
           and estado_oferta.mesmo_estado(mais_recente, observacoes[inicio + 1][0])):
        inicio += 1
    sequencia = list(reversed(observacoes[:inicio + 1]))   # da mais antiga a mais nova
    estado = sequencia[0][0]
    for obs, _ in sequencia[1:]:
        estado = estado_oferta.mesclar_observacao(estado, obs)
    estado_oferta.inserir_estado(conn, anuncio_id, estado,
                                 vigente_desde=sequencia[0][1], visto_ate=sequencia[-1][1])
