"""Conexao SQLite e criacao de schema para o historico de ofertas.

Design: docs/DESENHO_ABA_OFERTAS.md (secao 2 - Modelo de dados) e
docs/DESENHO_MONITORAMENTOS.md (secao 3 - Modelo de dados, Fase 1).

Somente stdlib: sqlite3, os, threading, json, datetime.
- WAL mode para leitura concorrente com a API.
- check_same_thread=False + lock (cron e FastAPI compartilham o processo).
- Caminho configuravel via env SQLITE_PATH (padrao: Scraper/data/ofertas.db).

Versao 4 (Monitoramentos — desenho aprovado, "SCHEMA_VERSION 2 -> 3" do
desenho; o numero 3 ja foi tomado pelo indice de preco_atual, entao a
mesma mudanca entra como v4):
- tabelas monitoramento, monitoramento_parametro e marca_anuncio;
- coluna verificacao.monitoramento_id (NOT NULL, FK -> monitoramento).

Migracao para DBs antigas (Q10 — historico zerado): o banco pre-v4 e
ARQUIVADO como uma copia unica `*-v2.db` fora do ar e o banco novo nasce
vazio, ja com o Monitoramento padrao semeado a partir de parameters.json.

Da v4 em diante o banco migra NO LUGAR (docs/DESENHO_DEDUP_OFERTA.md,
secao 10): a fronteira do arquivamento e fixa (_VERSAO_MONITORAMENTOS) e
cada migracao carimba a propria versao (_carimbar_versao), de modo que
subir SCHEMA_VERSION nunca zera um banco com dados.
"""

import json
import os
import sqlite3
import threading
from datetime import datetime

import estado_oferta  # modulo local, so stdlib (normalizacao do estado — v5)

_DEFAULT_PATH = os.path.join(os.path.dirname(__file__), 'data', 'ofertas.db')
_PARAMETERS_PATH = os.path.join(os.path.dirname(__file__), 'config', 'parameters.json')

# Q5/Q19: 1o Monitoramento = "Vans e utilitarios para motorhome"
# (Sprinter + Daily, 30 min, notificacao ligada — seed via parameters.json)
_TITULO_SEED = 'Vans e utilitários para motorhome'

_SCHEMA = """
CREATE TABLE IF NOT EXISTS monitoramento (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo         TEXT NOT NULL,
    estado         TEXT NOT NULL DEFAULT 'ativo',   -- ativo|pausado|arquivado
    frequencia     TEXT NOT NULL,                   -- preset: 30m|1h|2h|6h|12h|diario
    hora_diario    TEXT,                            -- 'HH:MM' quando frequencia=diario
    cron           TEXT,                            -- derivado (avançado opcional)
    notificar      INTEGER NOT NULL DEFAULT 1,
    ultima_execucao TEXT,
    ultima_falha   TEXT,                            -- Q13: registro de falha
    criado_em      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monitoramento_parametro (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    marca            TEXT,
    modelo           TEXT NOT NULL,
    ano_min          INTEGER,
    ano_max          INTEGER,
    preco_min        REAL,
    preco_max        REAL,
    localizacao      TEXT
);

-- Marcacoes com escopo por Monitoramento (Q9) — convive com as colunas
-- globais de anuncio ate a Fase 3/4 aposentar o legado.
CREATE TABLE IF NOT EXISTS marca_anuncio (
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    anuncio_id       INTEGER NOT NULL REFERENCES anuncio(id)    ON DELETE CASCADE,
    favorito         INTEGER NOT NULL DEFAULT 0,
    favorito_em      TEXT,
    excluido         INTEGER NOT NULL DEFAULT 0,
    excluido_em      TEXT,
    PRIMARY KEY (monitoramento_id, anuncio_id)
);

CREATE TABLE IF NOT EXISTS verificacao (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em     TEXT NOT NULL,
    origem          TEXT NOT NULL DEFAULT 'manual',
    total_ofertas   INTEGER NOT NULL DEFAULT 0,
    vista           INTEGER NOT NULL DEFAULT 0,
    vista_em        TEXT,
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS anuncio (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    link         TEXT NOT NULL UNIQUE,
    titulo       TEXT NOT NULL,
    site         TEXT NOT NULL,
    imagem       TEXT,
    favorito     INTEGER NOT NULL DEFAULT 0,
    favorito_em  TEXT,
    excluido     INTEGER NOT NULL DEFAULT 0,
    excluido_em  TEXT,
    primeira_vez TEXT NOT NULL,
    ultimo_visto TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS oferta (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    anuncio_id     INTEGER NOT NULL REFERENCES anuncio(id),
    verificacao_id INTEGER NOT NULL REFERENCES verificacao(id),
    preco          REAL,
    localizacao    TEXT,
    uf             TEXT,
    cidade         TEXT,
    bairro         TEXT,
    detalhes       TEXT,
    data_leilao    TEXT,
    descobridora   INTEGER NOT NULL DEFAULT 0,
    capturada_em   TEXT NOT NULL,
    UNIQUE (anuncio_id, verificacao_id)
);

CREATE INDEX IF NOT EXISTS idx_oferta_verificacao ON oferta(verificacao_id, descobridora);
CREATE INDEX IF NOT EXISTS idx_oferta_capturada   ON oferta(capturada_em DESC);
CREATE INDEX IF NOT EXISTS idx_anuncio_favorito   ON anuncio(favorito, ultimo_visto DESC);
CREATE INDEX IF NOT EXISTS idx_verificacao_monitoramento ON verificacao(monitoramento_id);
CREATE INDEX IF NOT EXISTS idx_marca_anuncio_anuncio ON marca_anuncio(anuncio_id);

-- v5 (docs/DESENHO_DEDUP_OFERTA.md, secao 4) -------------------------
-- Presenca: o anuncio ja apareceu nas verificacoes DESTE Monitoramento
-- (projecao da lista, novidade por Monitoramento, contagem do painel).
CREATE TABLE IF NOT EXISTS anuncio_monitoramento (
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    anuncio_id       INTEGER NOT NULL REFERENCES anuncio(id)       ON DELETE CASCADE,
    primeira_vez     TEXT NOT NULL,   -- 1a verificacao deste Monitoramento que viu o anuncio
    ultima_vez       TEXT NOT NULL,   -- ultima verificacao deste Monitoramento que viu o anuncio
    ultimo_preco     REAL,            -- ultimo preco nao nulo visto POR ESTE Monitoramento
    PRIMARY KEY (monitoramento_id, anuncio_id)
);
CREATE INDEX IF NOT EXISTS idx_presenca_anuncio ON anuncio_monitoramento(anuncio_id);

-- Estado da oferta: global por anuncio, uma linha por periodo em que
-- preco/localizacao/UF/detalhes/data do leilao ficaram iguais. Sem FK
-- para verificacao: deletar um Monitoramento nao toca em estados (D5).
CREATE TABLE IF NOT EXISTS oferta_estado (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    anuncio_id     INTEGER NOT NULL REFERENCES anuncio(id) ON DELETE CASCADE,
    preco          REAL,
    localizacao    TEXT,
    uf             TEXT,
    detalhes       TEXT,              -- JSON canonico (estado_oferta.normalizar_detalhes)
    data_leilao    TEXT,
    cidade         TEXT,              -- fora da chave de estado
    bairro         TEXT,              -- fora da chave de estado
    vigente_desde  TEXT NOT NULL,     -- 1a verificacao que viu este estado
    visto_ate      TEXT NOT NULL,     -- ultima verificacao que viu este estado
    substituido_em TEXT               -- NULL = corrente; senao, quando o proximo comecou
);
-- No maximo UM estado corrente por anuncio (garantia no schema)
CREATE UNIQUE INDEX IF NOT EXISTS ux_oferta_estado_corrente
    ON oferta_estado(anuncio_id) WHERE substituido_em IS NULL;
CREATE INDEX IF NOT EXISTS idx_oferta_estado_anuncio
    ON oferta_estado(anuncio_id, vigente_desde DESC);
"""

SCHEMA_VERSION = 5

# Versao em que entram presenca + estado da oferta (lote 2 da deduplicacao)
_VERSAO_DEDUP = 5

# Fronteira do arquivamento (Q10): so bancos ANTERIORES aos Monitoramentos
# sao arquivados e recriados. Da v4 em diante o banco migra no lugar —
# subir SCHEMA_VERSION nunca pode zerar dados (docs/DESENHO_DEDUP_OFERTA.md,
# secao 10, achado A2).
_VERSAO_MONITORAMENTOS = 4


def get_db_path():
    """Caminho do banco: env SQLITE_PATH ou padrao Scraper/data/ofertas.db."""
    return os.getenv('SQLITE_PATH', _DEFAULT_PATH)


def connect(db_path=None):
    """Abre conexao configurada (WAL, foreign_keys, thread-safe).

    Nao cria schema automaticamente — use init_db(). A chamada de baixo custo
    connect() deve poder ser feita por request sem side effects de DDL.
    """
    path = db_path or get_db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db(db_path=None, seed_config_path=None):
    """Cria o schema se ainda nao existir. Idempotente.

    DB pre-v4 (Q10): e arquivada como copia `*-v2.db` e o banco nasce vazio,
    semeado com o Monitoramento padrao lido de seed_config_path (default:
    config/parameters.json). O seed acontece apenas no nascimento do banco —
    reinicializacoes seguintes nunca re-semeiam.
    """
    path = db_path or get_db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)

    if _e_db_legada(path):
        _arquivar_db_legada(path)
        banco_novo = True
    else:
        banco_novo = not _tabela_existe(path, 'verificacao')
        if _precisa_backup_pre_v5(path):
            _backup_pre_v5(path)

    conn = connect(path)
    try:
        conn.executescript(_SCHEMA)
        conn.execute(
            'CREATE TABLE IF NOT EXISTS schema_info ('
            '  version INTEGER NOT NULL,'
            '  criado_em TEXT NOT NULL'
            ')'
        )
        row = conn.execute('SELECT COUNT(*) AS n FROM schema_info').fetchone()
        if row['n'] == 0:
            conn.execute(
                'INSERT INTO schema_info (version, criado_em) VALUES (?, datetime("now"))',
                (SCHEMA_VERSION,)
            )
        _migrar_v2(conn)
        _migrar_v3(conn)
        _migrar_v4(conn)
        _migrar_colunas_localizacao(conn)
        if banco_novo:
            _semear_monitoramento_padrao(conn, seed_config_path)
        conn.commit()
        _migrar_v5(conn)
    finally:
        conn.close()


def _tabela_existe(path, nome):
    conn = sqlite3.connect(path)
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (nome,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _versao_schema(path):
    """Versao registrada no schema_info (1 se a tabela ainda nao existe)."""
    conn = sqlite3.connect(path)
    try:
        tem_tabela = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_info'"
        ).fetchone() is not None
        if not tem_tabela:
            return 1
        row = conn.execute('SELECT MAX(version) AS v FROM schema_info').fetchone()
        return row[0] if row and row[0] is not None else 1
    finally:
        conn.close()


def _e_db_legada(path):
    """DB pre-v4 = tem verificacao (dados) e schema_info anterior a v4.

    Arquivo inexistente ou vazio nao e legado — e nascimento de banco novo.
    Compara com _VERSAO_MONITORAMENTOS (fixa), NUNCA com SCHEMA_VERSION:
    um banco v4 diante do codigo v5 migra no lugar, nao e arquivado.
    """
    if not os.path.exists(path):
        return False
    if not _tabela_existe(path, 'verificacao'):
        return False
    return _versao_schema(path) < _VERSAO_MONITORAMENTOS


def _vacuum_into(path, destino):
    """Copia consistente de `path` para `destino` (arquivo novo).

    Aspas simples no caminho (ex.: pasta "d'ir") quebravam o SQL do VACUUM
    INTO; por isso o caminho e escapado. Parametro vinculado nao e portavel
    para VACUUM INTO, entao o caminho vem do proprio processo, nao de input.
    """
    seguro = destino.replace('\\', '/').replace("'", "''")
    src = sqlite3.connect(path)
    try:
        src.execute(f"VACUUM INTO '{seguro}'")
    finally:
        src.close()


def _caminho_arquivo(path):
    """Caminho da copia de arquivo: ofertas.db -> ofertas-v2.db (desenho Q10)."""
    raiz, ext = os.path.splitext(path)
    return raiz + '-v2' + ext


def _arquivar_db_legada(path):
    """Copia consistente do banco pre-v4 para `*-v2.db` e recria o arquivo.

    VACUUM INTO produz copia unica e consistente (inclui o que esta no WAL).
    O original so e removido DEPOIS da copia bem-sucedida — falha de copia
    aborta a inicializacao sem destruir dados.
    """
    arquivo = _caminho_arquivo(path)
    if os.path.exists(arquivo):
        # Nunca sobrescrever um arquivo anterior: varia o sufixo.
        n = 2
        while os.path.exists(f"{os.path.splitext(arquivo)[0]}-{n}{os.path.splitext(arquivo)[1]}"):
            n += 1
        raiz, ext = os.path.splitext(arquivo)
        arquivo = f"{raiz}-{n}{ext}"

    _vacuum_into(path, arquivo)

    for sufixo in ('', '-wal', '-shm'):
        try:
            os.remove(path + sufixo)
        except FileNotFoundError:
            pass


def _semear_monitoramento_padrao(conn, config_path=None):
    """Seed do banco novo (Q10/Q5): 1 Monitoramento com os parametros atuais.

    Le `parameters.json` (lista de modelos); tolerante a arquivo ausente ou
    invalido — nesse caso o Monitoramento nasce sem parametros (editavel
    depois pela API da Fase 3). Nunca roda em banco ja semeado.
    """
    if conn.execute('SELECT COUNT(*) AS n FROM monitoramento').fetchone()['n'] > 0:
        return
    config_path = config_path or _PARAMETERS_PATH
    parametros = []
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            dados = json.load(f)
        if isinstance(dados, list):
            parametros = dados
    except (OSError, ValueError):
        parametros = []

    cur = conn.execute(
        'INSERT INTO monitoramento (titulo, estado, frequencia, notificar, criado_em)'
        " VALUES (?, 'ativo', '30m', 1, datetime('now'))",
        (_TITULO_SEED,)
    )
    monitoramento_id = cur.lastrowid
    for p in parametros:
        if not isinstance(p, dict):
            continue
        conn.execute(
            'INSERT INTO monitoramento_parametro'
            ' (monitoramento_id, marca, modelo, ano_min, ano_max, preco_min, preco_max, localizacao)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (
                monitoramento_id,
                p.get('marca'),
                p.get('modelo') or '',
                p.get('ano_min'),
                p.get('ano_max'),
                p.get('preco_min'),
                p.get('preco_max'),
                p.get('localizacao'),
            )
        )


def _migrar_v2(conn):
    """(legado) v1 -> v2: colunas de exclusao do anuncio (B-012/B-013).

    DBs pre-v4 sao arquivadas e recriadas, entao esta funcao so executa
    como no-op de seguranca em bancos v4 (colunas ja presentes na _SCHEMA).
    """
    colunas = {r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()}
    if 'excluido' not in colunas:
        conn.execute('ALTER TABLE anuncio ADD COLUMN excluido INTEGER NOT NULL DEFAULT 0')
    if 'excluido_em' not in colunas:
        conn.execute('ALTER TABLE anuncio ADD COLUMN excluido_em TEXT')
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_anuncio_excluido ON anuncio(excluido, ultimo_visto DESC)'
    )
    _carimbar_versao(conn, 2)


def _migrar_v3(conn):
    """(legado) v2 -> v3: indice de preco atual (listagem da aba Ofertas).

    No-op de seguranca em bancos v4 (indice ja presente na _SCHEMA).
    Medicao pre-migracao (396 anuncios, ~41k ofertas): COUNT 134 ms -> 2 ms.
    """
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_oferta_anuncio_capturada'
        ' ON oferta(anuncio_id, capturada_em DESC, id DESC)'
    )
    _carimbar_versao(conn, 3)


def _migrar_v4(conn):
    """v(<=3) -> v4: Monitoramentos (desenho docs/DESENHO_MONITORAMENTOS.md).

    A "migracao" do desenho e arquivamento + banco novo (Q10), executada
    antes desta funcao em init_db(); aqui resta apenas garantir o indice de
    escopo e a marca de versao em bancos ja nascidos na v4.
    """
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_verificacao_monitoramento ON verificacao(monitoramento_id)'
    )
    _carimbar_versao(conn, 4)


def _migrar_colunas_localizacao(conn):
    """Colunas cidade/bairro em oferta (localizacao estruturada da coleta).

    Aditiva e idempotente, sem versao propria: roda em todo boot e so age
    quando a coluna falta. Bancos novos ja nascem com as colunas pela
    _SCHEMA; bancos v4 existentes ganham via ALTER.
    """
    colunas = {r['name'] for r in conn.execute('PRAGMA table_info(oferta)').fetchall()}
    if 'cidade' not in colunas:
        conn.execute('ALTER TABLE oferta ADD COLUMN cidade TEXT')
    if 'bairro' not in colunas:
        conn.execute('ALTER TABLE oferta ADD COLUMN bairro TEXT')


def _carimbar_versao(conn, versao):
    """Registra que o banco chegou a `versao` — sem nunca rebaixar.

    Cada migracao carimba a PROPRIA versao: carimbar SCHEMA_VERSION faria
    uma migracao antiga declarar pronta uma mudanca que ainda nao rodou.
    """
    conn.execute('UPDATE schema_info SET version = ? WHERE version < ?', (versao, versao))


# ------------------------------------------------------------------
# v5 — presenca por Monitoramento + estado da oferta
# (docs/DESENHO_DEDUP_OFERTA.md, secoes 4 e 10)
# ------------------------------------------------------------------

def _precisa_backup_pre_v5(path):
    """Banco v4 COM verificacoes que ainda nao passou pela v5."""
    if not os.path.exists(path) or not _tabela_existe(path, 'verificacao'):
        return False
    if not (_VERSAO_MONITORAMENTOS <= _versao_schema(path) < _VERSAO_DEDUP):
        return False
    conn = sqlite3.connect(path)
    try:
        return conn.execute('SELECT 1 FROM verificacao LIMIT 1').fetchone() is not None
    finally:
        conn.close()


def _backup_pre_v5(path):
    """Copia consistente NAO destrutiva antes da migracao v5 (`*-pre-v5.db`).

    O original continua no lugar e e migrado em seguida; o backup e o
    plano B de rollback (secao 12). Nunca sobrescreve um backup anterior.
    """
    raiz, ext = os.path.splitext(path)
    destino = f'{raiz}-pre-v5{ext}'
    n = 2
    while os.path.exists(destino):
        destino = f'{raiz}-pre-v5-{n}{ext}'
        n += 1
    _vacuum_into(path, destino)
    return destino


def _versao_conn(conn):
    row = conn.execute('SELECT MAX(version) AS v FROM schema_info').fetchone()
    return row['v'] if row and row['v'] is not None else 1


def _migrar_v5(conn):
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
        migrando = _versao_conn(conn) < _VERSAO_DEDUP
        if migrando or _precisa_reconciliar(conn):
            _sincronizar_presenca(conn)
            _sincronizar_estados(conn)
        if migrando:
            _carimbar_versao(conn, _VERSAO_DEDUP)
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _precisa_reconciliar(conn):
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
