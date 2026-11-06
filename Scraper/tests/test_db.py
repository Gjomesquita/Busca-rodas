"""Testes do db.py: schema, idempotencia, WAL e foreign keys.

Design: docs/DESENHO_ABA_OFERTAS.md (secao 6).
"""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import db


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / 'test.db')


def test_init_db_cria_schema(db_path):
    db.init_db(db_path)
    conn = sqlite3.connect(db_path)
    tabelas = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    conn.close()
    assert {'verificacao', 'anuncio', 'oferta', 'schema_info'} <= tabelas


def test_init_db_e_idempotente(db_path):
    db.init_db(db_path)
    db.init_db(db_path)  # nao pode levantar nem duplicar
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='verificacao'").fetchone()[0]
    conn.close()
    assert n == 1


def test_wal_ativo(db_path):
    conn = db.connect(db_path)
    mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
    conn.close()
    assert mode == 'wal'


def test_foreign_keys_ativas(db_path):
    db.init_db(db_path)
    conn = db.connect(db_path)
    fk = conn.execute('PRAGMA foreign_keys').fetchone()[0]
    conn.close()
    assert fk == 1


def test_fk_rejeita_oferta_sem_anuncio(db_path):
    db.init_db(db_path)
    conn = db.connect(db_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO oferta (anuncio_id, verificacao_id, capturada_em)"
            " VALUES (999, 999, '2026-10-21T00:00:00')"
        )
    conn.close()


# ------------------------------------------------------------------
# Migracao v1 -> v2 (exclusao do anuncio)
# ------------------------------------------------------------------

def test_migracao_v1_v2_adiciona_colunas(tmp_path):
    """DB criada no schema v1 (sem colunas de exclusao) migra no init_db."""
    db_path = str(tmp_path / 'old.db')
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE verificacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, iniciada_em TEXT NOT NULL,
            origem TEXT NOT NULL DEFAULT 'manual', total_ofertas INTEGER NOT NULL DEFAULT 0,
            vista INTEGER NOT NULL DEFAULT 0, vista_em TEXT);
        CREATE TABLE anuncio (
            id INTEGER PRIMARY KEY AUTOINCREMENT, link TEXT NOT NULL UNIQUE,
            titulo TEXT NOT NULL, site TEXT NOT NULL, imagem TEXT,
            favorito INTEGER NOT NULL DEFAULT 0, favorito_em TEXT,
            primeira_vez TEXT NOT NULL, ultimo_visto TEXT NOT NULL);
        CREATE TABLE oferta (
            id INTEGER PRIMARY KEY AUTOINCREMENT, anuncio_id INTEGER NOT NULL,
            verificacao_id INTEGER NOT NULL, preco REAL, localizacao TEXT,
            uf TEXT, detalhes TEXT, data_leilao TEXT,
            descobridora INTEGER NOT NULL DEFAULT 0, capturada_em TEXT NOT NULL,
            UNIQUE (anuncio_id, verificacao_id));
        INSERT INTO anuncio (link, titulo, site, primeira_vez, ultimo_visto)
            VALUES ('https://x.com/a', 'A', 'olx', '2026-01-01', '2026-01-01');
        CREATE TABLE schema_info (version INTEGER NOT NULL, criado_em TEXT NOT NULL);
        INSERT INTO schema_info VALUES (1, '2026-01-01');
    """)
    conn.commit()
    conn.close()

    db.init_db(db_path)  # migra no boot
    conn = db.connect(db_path)
    colunas = {r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()}
    versao = conn.execute('SELECT version FROM schema_info').fetchone()['version']
    dados = conn.execute('SELECT link FROM anuncio WHERE excluido = 0').fetchall()
    conn.close()

    assert {'excluido', 'excluido_em'} <= colunas
    assert versao == db.SCHEMA_VERSION
    assert len(dados) == 1          # dados existentes preservados, excluido=0


def test_init_db_v2_e_idempotente(db_path):
    db.init_db(db_path)
    db.init_db(db_path)
    conn = db.connect(db_path)
    colunas = [r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()]
    conn.close()
    assert colunas.count('excluido') == 1
    assert colunas.count('excluido_em') == 1
