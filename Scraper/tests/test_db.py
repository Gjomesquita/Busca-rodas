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
