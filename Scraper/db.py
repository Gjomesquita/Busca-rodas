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
cada migracao carimba a propria versao (sqlite_util.carimbar_versao), de modo que
subir SCHEMA_VERSION nunca zera um banco com dados.

A migracao v4 -> v5 (presenca + estado da oferta) vive em migracao_v5.py e os
helpers de versao/backup em sqlite_util.py; este modulo cuida de conexao, schema
e migracoes simples.
"""

import json
import os
import sqlite3
import threading
from datetime import datetime

import migracao_v5  # modulo local: migracao v4 -> v5 (presenca + estado da oferta)
import sqlite_util  # modulo local: helpers de versao e backup do schema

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
        banco_novo = not sqlite_util.tabela_existe(path, 'verificacao')
        if migracao_v5.precisa_backup_pre_v5(path):
            migracao_v5.backup_pre_v5(path)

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
        _migrar_referencia_monitoramento(conn)
        if banco_novo:
            _semear_monitoramento_padrao(conn, seed_config_path)
        conn.commit()
        migracao_v5.migrar_v5(conn)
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
    if not sqlite_util.tabela_existe(path, 'verificacao'):
        return False
    return sqlite_util.versao_schema(path) < _VERSAO_MONITORAMENTOS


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

    sqlite_util.vacuum_into(path, arquivo)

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
    sqlite_util.carimbar_versao(conn, 2)


def _migrar_v3(conn):
    """(legado) v2 -> v3: indice de preco atual (listagem da aba Ofertas).

    No-op de seguranca em bancos v4 (indice ja presente na _SCHEMA).
    Medicao pre-migracao (396 anuncios, ~41k ofertas): COUNT 134 ms -> 2 ms.
    """
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_oferta_anuncio_capturada'
        ' ON oferta(anuncio_id, capturada_em DESC, id DESC)'
    )
    sqlite_util.carimbar_versao(conn, 3)


def _migrar_v4(conn):
    """v(<=3) -> v4: Monitoramentos (desenho docs/DESENHO_MONITORAMENTOS.md).

    A "migracao" do desenho e arquivamento + banco novo (Q10), executada
    antes desta funcao em init_db(); aqui resta apenas garantir o indice de
    escopo e a marca de versao em bancos ja nascidos na v4.
    """
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_verificacao_monitoramento ON verificacao(monitoramento_id)'
    )
    sqlite_util.carimbar_versao(conn, 4)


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


def _migrar_referencia_monitoramento(conn):
    """Cidade de referencia do Monitoramento (referencia_cidade/uf).

    Aditiva e idempotente, como _migrar_colunas_localizacao: roda em todo
    boot, cria so as colunas que faltam e NAO muda SCHEMA_VERSION (subir a
    versao aqui conflitaria com as migracoes de outras mudancas).
    """
    colunas = {r['name'] for r in conn.execute('PRAGMA table_info(monitoramento)').fetchall()}
    if 'referencia_cidade' not in colunas:
        conn.execute('ALTER TABLE monitoramento ADD COLUMN referencia_cidade TEXT')
    if 'referencia_uf' not in colunas:
        conn.execute('ALTER TABLE monitoramento ADD COLUMN referencia_uf TEXT')
