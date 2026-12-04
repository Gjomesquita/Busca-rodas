"""Testes do db.py: schema, idempotencia, WAL e foreign keys.

Design: docs/DESENHO_ABA_OFERTAS.md (secao 6).
"""
import json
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

def test_migracao_v1_v4_arquiva_dados(tmp_path):
    """DB v1 migra no boot: dados sao ARQUIVADOS em copia `*-v2.db` (Q10,
    desenho Monitoramentos) e o banco novo nasce zerado, semeado."""
    db_path = str(tmp_path / 'old.db')
    config = str(tmp_path / 'parameters.json')
    with open(config, 'w', encoding='utf-8') as f:
        json.dump([], f)
    _criar_db_v1(db_path)

    db.init_db(db_path, seed_config_path=config)  # migra no boot
    conn = db.connect(db_path)
    colunas_anuncio = {r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()}
    colunas_verificacao = {r['name'] for r in conn.execute('PRAGMA table_info(verificacao)').fetchall()}
    versao = conn.execute('SELECT version FROM schema_info').fetchone()['version']
    n_anuncios = conn.execute('SELECT COUNT(*) AS n FROM anuncio').fetchone()['n']
    n_monit = conn.execute('SELECT COUNT(*) AS n FROM monitoramento').fetchone()['n']
    conn.close()

    assert {'excluido', 'excluido_em'} <= colunas_anuncio
    assert 'monitoramento_id' in colunas_verificacao
    assert versao == db.SCHEMA_VERSION
    assert n_anuncios == 0             # banco novo nasce zerado (Q10)
    assert n_monit == 1                # seed do monitoramento padrao

    # dados v1 preservados fora do ar
    arq = sqlite3.connect(str(tmp_path / 'old-v2.db'))
    links = [r[0] for r in arq.execute('SELECT link FROM anuncio')]
    arq.close()
    assert links == ['https://x.com/a']


def _criar_db_v1(path):
    conn = sqlite3.connect(path)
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


def test_init_db_v2_e_idempotente(db_path):
    db.init_db(db_path)
    db.init_db(db_path)
    conn = db.connect(db_path)
    colunas = [r['name'] for r in conn.execute('PRAGMA table_info(anuncio)').fetchall()]
    conn.close()
    assert colunas.count('excluido') == 1
    assert colunas.count('excluido_em') == 1


# ------------------------------------------------------------------
# Lote 1 da deduplicacao (docs/DESENHO_DEDUP_OFERTA.md, secao 10):
# subir SCHEMA_VERSION nao pode arquivar bancos v4, e cada migracao
# carimba a PROPRIA versao.
# ------------------------------------------------------------------

def _banco_v4_com_dados(path):
    """Banco no schema v4 (o atual) com 1 anuncio, 1 verificacao e 1 oferta."""
    db.init_db(path)
    conn = db.connect(path)
    mid = conn.execute('SELECT id FROM monitoramento').fetchone()['id']
    vid = conn.execute(
        "INSERT INTO verificacao (iniciada_em, monitoramento_id) VALUES ('2026-11-01T10:00:00', ?)",
        (mid,)).lastrowid
    aid = conn.execute(
        "INSERT INTO anuncio (link, titulo, site, primeira_vez, ultimo_visto)"
        " VALUES ('https://x.com/a', 'A', 'olx', '2026-11-01', '2026-11-01')").lastrowid
    conn.execute(
        "INSERT INTO oferta (anuncio_id, verificacao_id, preco, capturada_em)"
        " VALUES (?, ?, 1000, '2026-11-01T10:00:00')", (aid, vid))
    conn.commit()
    conn.close()


def test_banco_v4_nao_e_arquivado_quando_schema_sobe(tmp_path, monkeypatch):
    path = str(tmp_path / 'v4.db')
    _banco_v4_com_dados(path)
    monkeypatch.setattr(db, 'SCHEMA_VERSION', 5)   # simula o codigo da v5

    assert db._e_db_legada(path) is False
    db.init_db(path)

    conn = db.connect(path)
    links = [r['link'] for r in conn.execute('SELECT link FROM anuncio')]
    n_oferta = conn.execute('SELECT COUNT(*) AS n FROM oferta').fetchone()['n']
    n_monit = conn.execute('SELECT COUNT(*) AS n FROM monitoramento').fetchone()['n']
    conn.close()
    assert links == ['https://x.com/a']       # dados no lugar, nao zerados
    assert n_oferta == 1
    assert n_monit == 1                        # sem re-seed
    assert [f for f in os.listdir(str(tmp_path)) if '-v2' in f] == []   # nada arquivado


def test_migracoes_antigas_carimbam_versao_propria(db_path, monkeypatch):
    db.init_db(db_path)
    monkeypatch.setattr(db, 'SCHEMA_VERSION', 5)
    conn = db.connect(db_path)

    def versao():
        return conn.execute('SELECT MAX(version) AS v FROM schema_info').fetchone()['v']

    conn.execute('UPDATE schema_info SET version = 1')
    db._migrar_v2(conn)
    assert versao() == 2          # antes: carimbava SCHEMA_VERSION (5)
    db._migrar_v3(conn)
    assert versao() == 3
    db._migrar_v4(conn)
    assert versao() == 4
    conn.close()


def test_migracoes_nao_rebaixam_versao_maior(db_path, monkeypatch):
    db.init_db(db_path)
    monkeypatch.setattr(db, 'SCHEMA_VERSION', 5)
    conn = db.connect(db_path)
    conn.execute('UPDATE schema_info SET version = 5')
    db._migrar_v2(conn)
    db._migrar_v3(conn)
    db._migrar_v4(conn)
    assert conn.execute('SELECT MAX(version) AS v FROM schema_info').fetchone()['v'] == 5
    conn.close()


@pytest.mark.parametrize('versao', [1, 2, 3])
def test_banco_anterior_a_v4_continua_sendo_arquivado(tmp_path, monkeypatch, versao):
    path = str(tmp_path / 'old.db')
    _criar_db_v1(path)
    conn = sqlite3.connect(path)
    conn.execute('UPDATE schema_info SET version = ?', (versao,))
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, 'SCHEMA_VERSION', 5)

    assert db._e_db_legada(path) is True
    db.init_db(path)
    assert os.path.exists(str(tmp_path / 'old-v2.db'))
