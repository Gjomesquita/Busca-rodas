"""Conexao SQLite e criacao de schema para o historico de ofertas.

Design: docs/DESENHO_ABA_OFERTAS.md (secao 2 - Modelo de dados).

Somente stdlib: sqlite3, os, threading.
- WAL mode para leitura concorrente com a API.
- check_same_thread=False + lock (cron e FastAPI compartilham o processo).
- Caminho configuravel via env SQLITE_PATH (padrao: Scraper/data/ofertas.db).
"""

import os
import sqlite3
import threading

_DEFAULT_PATH = os.path.join(os.path.dirname(__file__), 'data', 'ofertas.db')

_SCHEMA = """
CREATE TABLE IF NOT EXISTS verificacao (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em   TEXT NOT NULL,
    origem        TEXT NOT NULL DEFAULT 'manual',
    total_ofertas INTEGER NOT NULL DEFAULT 0,
    vista         INTEGER NOT NULL DEFAULT 0,
    vista_em      TEXT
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
    detalhes       TEXT,
    data_leilao    TEXT,
    descobridora   INTEGER NOT NULL DEFAULT 0,
    capturada_em   TEXT NOT NULL,
    UNIQUE (anuncio_id, verificacao_id)
);

CREATE INDEX IF NOT EXISTS idx_oferta_verificacao ON oferta(verificacao_id, descobridora);
CREATE INDEX IF NOT EXISTS idx_oferta_capturada   ON oferta(capturada_em DESC);
CREATE INDEX IF NOT EXISTS idx_anuncio_favorito   ON anuncio(favorito, ultimo_visto DESC);
"""

SCHEMA_VERSION = 2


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


def init_db(db_path=None):
    """Cria o schema se ainda nao existir. Idempotente."""
    conn = connect(db_path)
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
        conn.commit()
    finally:
        conn.close()


def _migrar_v2(conn):
    """v1 -> v2: colunas de exclusao do anuncio (desenho B-012/B-013).

    Idempotente: verifica PRAGMA table_info antes de cada ALTER, pois DBs
    criadas com a _SCHEMA atual ja possuem as colunas.
    """
    colunas = {r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()}
    if 'excluido' not in colunas:
        conn.execute('ALTER TABLE anuncio ADD COLUMN excluido INTEGER NOT NULL DEFAULT 0')
    if 'excluido_em' not in colunas:
        conn.execute('ALTER TABLE anuncio ADD COLUMN excluido_em TEXT')
    # Indice da v2 criado aqui (depois das colunas existirem — _SCHEMA v2
    # nao o declara porque DBs v1 migradas ainda nao teriam a coluna)
    conn.execute(
        'CREATE INDEX IF NOT EXISTS idx_anuncio_excluido ON anuncio(excluido, ultimo_visto DESC)'
    )
    conn.execute(
        'UPDATE schema_info SET version = ? WHERE version < ?',
        (SCHEMA_VERSION, SCHEMA_VERSION)
    )
