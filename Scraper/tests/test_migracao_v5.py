"""Migracao v4 -> v5: presenca por Monitoramento + estado corrente da oferta.

Design: docs/DESENHO_DEDUP_OFERTA.md (secoes 4, 10 e 15, lote 2).
Um banco v4 e simulado a partir do schema atual: as tabelas da v5 sao
removidas e a versao volta para 4 — o resto do schema e identico.
"""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import db  # noqa: E402
import migracao_v5  # noqa: E402

T = {i: f'2026-11-{i:02d}T10:00:00' for i in range(1, 29)}


def _config(tmp_path):
    caminho = str(tmp_path / 'parameters.json')
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump([], f)
    return caminho


class BancoV4:
    """Monta um banco v4 com dados e devolve ids para os asserts."""

    def __init__(self, path, config):
        self.path = path
        db.init_db(path, seed_config_path=config)
        conn = sqlite3.connect(path)
        conn.executescript(
            'DROP TABLE IF EXISTS anuncio_monitoramento;'
            'DROP TABLE IF EXISTS oferta_estado;'
            'UPDATE schema_info SET version = 4;'
        )
        conn.commit()
        self.conn = conn
        self.m1 = conn.execute('SELECT id FROM monitoramento').fetchone()[0]
        self.m2 = conn.execute(
            "INSERT INTO monitoramento (titulo, frequencia, criado_em)"
            " VALUES ('M2', '1h', '2026-11-01')").lastrowid
        self._verificacoes = {}

    def anuncio(self, nome):
        return self.conn.execute(
            'INSERT INTO anuncio (link, titulo, site, primeira_vez, ultimo_visto)'
            " VALUES (?, ?, 'olx', '2026-11-01', '2026-11-01')",
            (f'https://x.com/{nome}', nome)).lastrowid

    def oferta(self, monitoramento, anuncio, dia, preco=1000.0, localizacao='Bauru, Centro',
               uf=None, detalhes=None):
        chave = (monitoramento, dia)
        if chave not in self._verificacoes:
            self._verificacoes[chave] = self.conn.execute(
                'INSERT INTO verificacao (iniciada_em, monitoramento_id) VALUES (?, ?)',
                (T[dia], monitoramento)).lastrowid
        self.conn.execute(
            'INSERT INTO oferta (anuncio_id, verificacao_id, preco, localizacao, uf,'
            ' detalhes, capturada_em) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (anuncio, self._verificacoes[chave], preco, localizacao, uf,
             json.dumps(detalhes) if detalhes else None, T[dia]))

    def fechar(self):
        self.conn.commit()
        self.conn.close()


def _q(path, sql, *args):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def _versao(path):
    return _q(path, 'SELECT MAX(version) AS v FROM schema_info')[0]['v']


@pytest.fixture
def banco(tmp_path):
    b = BancoV4(str(tmp_path / 'ofertas.db'), _config(tmp_path))
    yield b
    try:
        b.conn.close()
    except sqlite3.ProgrammingError:
        pass


# ------------------------------------------------------------------
# Migracao no lugar, com backup
# ------------------------------------------------------------------

def test_migracao_v4_v5_sem_arquivar(banco, tmp_path):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1)
    banco.oferta(banco.m1, a, 2)
    banco.fechar()

    db.init_db(banco.path)

    assert _versao(banco.path) == 5
    assert _q(banco.path, 'SELECT COUNT(*) AS n FROM oferta')[0]['n'] == 2   # nada apagado
    assert not os.path.exists(str(tmp_path / 'ofertas-v2.db'))              # nada arquivado
    backup = str(tmp_path / 'ofertas-pre-v5.db')
    assert os.path.exists(backup)
    assert _versao(backup) == 4
    assert _q(backup, 'SELECT COUNT(*) AS n FROM oferta')[0]['n'] == 2


def test_backfill_presenca_pares_e_datas(banco):
    a, b = banco.anuncio('a'), banco.anuncio('b')
    banco.oferta(banco.m1, a, 1, preco=100)
    banco.oferta(banco.m1, a, 2, preco=90)
    banco.oferta(banco.m1, b, 2, preco=500)
    banco.oferta(banco.m2, a, 3, preco=90)
    banco.fechar()

    db.init_db(banco.path)

    presenca = {(r['monitoramento_id'], r['anuncio_id']): r for r in
                _q(banco.path, 'SELECT * FROM anuncio_monitoramento')}
    assert set(presenca) == {(banco.m1, a), (banco.m1, b), (banco.m2, a)}
    assert (presenca[(banco.m1, a)]['primeira_vez'], presenca[(banco.m1, a)]['ultima_vez']) == (T[1], T[2])
    assert presenca[(banco.m1, a)]['ultimo_preco'] == 90
    assert (presenca[(banco.m2, a)]['primeira_vez'], presenca[(banco.m2, a)]['ultima_vez']) == (T[3], T[3])
    assert presenca[(banco.m1, b)]['ultimo_preco'] == 500


def test_backfill_ultimo_preco_ignora_preco_nulo(banco):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1, preco=100)
    banco.oferta(banco.m1, a, 2, preco=None)
    banco.fechar()
    db.init_db(banco.path)
    assert _q(banco.path, 'SELECT ultimo_preco FROM anuncio_monitoramento')[0]['ultimo_preco'] == 100


def test_backfill_um_estado_corrente_por_anuncio(banco):
    """D4: so o estado CORRENTE; vigente_desde = inicio da sequencia final igual."""
    a, b = banco.anuncio('a'), banco.anuncio('b')
    banco.oferta(banco.m1, a, 1, preco=100)
    banco.oferta(banco.m1, a, 2, preco=90)
    banco.oferta(banco.m1, a, 3, preco=90, localizacao='Bauru, CentroHoje, 10:00')  # igual
    banco.oferta(banco.m2, a, 4, preco=90.004)                                       # igual
    banco.oferta(banco.m1, b, 1, preco=700, detalhes={'km': '1 km', 'motor': '2.0'})
    banco.fechar()

    db.init_db(banco.path)

    estados = {r['anuncio_id']: r for r in _q(banco.path, 'SELECT * FROM oferta_estado')}
    assert len(_q(banco.path, 'SELECT * FROM oferta_estado')) == 2   # um por anuncio
    ea = estados[a]
    assert (ea['preco'], ea['localizacao']) == (90, 'Bauru, Centro')
    assert (ea['vigente_desde'], ea['visto_ate'], ea['substituido_em']) == (T[2], T[4], None)
    assert estados[b]['detalhes'] == '{"km":"1 km","motor":"2.0"}'   # JSON canonico
    assert (estados[b]['vigente_desde'], estados[b]['visto_ate']) == (T[1], T[1])


def test_migracao_v5_idempotente(banco, tmp_path):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1)
    banco.fechar()

    db.init_db(banco.path)
    antes = (_q(banco.path, 'SELECT * FROM anuncio_monitoramento'),
             _q(banco.path, 'SELECT * FROM oferta_estado'))
    db.init_db(banco.path)
    depois = (_q(banco.path, 'SELECT * FROM anuncio_monitoramento'),
              _q(banco.path, 'SELECT * FROM oferta_estado'))

    assert antes == depois
    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == ['ofertas-pre-v5.db']


def test_migracao_falha_e_atomica(banco, monkeypatch):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1)
    banco.fechar()

    def quebra(*_a, **_k):
        raise RuntimeError('falha simulada no meio da migracao')

    monkeypatch.setattr(migracao_v5, '_semear_estado_corrente', quebra)
    with pytest.raises(RuntimeError):
        db.init_db(banco.path)

    assert _versao(banco.path) == 4                                       # nao carimbou
    assert _q(banco.path, 'SELECT COUNT(*) AS n FROM anuncio_monitoramento')[0]['n'] == 0
    assert _q(banco.path, 'SELECT COUNT(*) AS n FROM oferta')[0]['n'] == 1

    monkeypatch.undo()
    db.init_db(banco.path)                                                # segunda tentativa
    assert _versao(banco.path) == 5
    assert _q(banco.path, 'SELECT COUNT(*) AS n FROM anuncio_monitoramento')[0]['n'] == 1


def test_migracao_que_falha_a_cada_boot_nao_acumula_backups(banco, tmp_path, monkeypatch):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1)
    banco.fechar()

    def quebra(*_a, **_k):
        raise RuntimeError('falha simulada')

    monkeypatch.setattr(migracao_v5, '_semear_estado_corrente', quebra)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            db.init_db(banco.path)

    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == ['ofertas-pre-v5.db']


# ------------------------------------------------------------------
# Nascimento e legado
# ------------------------------------------------------------------

def test_banco_novo_nasce_v5(tmp_path):
    path = str(tmp_path / 'novo.db')
    db.init_db(path, seed_config_path=_config(tmp_path))
    assert _versao(path) == 5
    tabelas = {r['name'] for r in _q(path, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {'anuncio_monitoramento', 'oferta_estado'} <= tabelas
    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == []   # sem backup


def test_banco_v4_vazio_nao_gera_backup(banco, tmp_path):
    banco.conn.execute('DELETE FROM verificacao')
    banco.fechar()
    db.init_db(banco.path)
    assert _versao(banco.path) == 5
    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == []


def test_pre_v4_arquiva_e_nasce_v5(tmp_path):
    path = str(tmp_path / 'old.db')
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE verificacao (id INTEGER PRIMARY KEY, iniciada_em TEXT NOT NULL);
        CREATE TABLE schema_info (version INTEGER NOT NULL, criado_em TEXT NOT NULL);
        INSERT INTO verificacao (iniciada_em) VALUES ('2026-01-01');
        INSERT INTO schema_info VALUES (3, '2026-01-01');
    """)
    conn.commit()
    conn.close()

    db.init_db(path, seed_config_path=_config(tmp_path))

    assert os.path.exists(str(tmp_path / 'old-v2.db'))
    assert _versao(path) == 5
    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == []


def test_indice_unico_rejeita_segundo_estado_corrente(tmp_path):
    path = str(tmp_path / 'novo.db')
    db.init_db(path, seed_config_path=_config(tmp_path))
    conn = db.connect(path)
    aid = conn.execute(
        "INSERT INTO anuncio (link, titulo, site, primeira_vez, ultimo_visto)"
        " VALUES ('https://x.com/a', 'a', 'olx', 'x', 'x')").lastrowid
    inserir = ('INSERT INTO oferta_estado (anuncio_id, preco, vigente_desde, visto_ate)'
               ' VALUES (?, ?, ?, ?)')
    conn.execute(inserir, (aid, 100, T[1], T[1]))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(inserir, (aid, 90, T[2], T[2]))
    # fechado + novo corrente: permitido
    conn.execute('UPDATE oferta_estado SET substituido_em = ? WHERE anuncio_id = ?', (T[2], aid))
    conn.execute(inserir, (aid, 90, T[2], T[2]))
    conn.close()


# ------------------------------------------------------------------
# Reconciliacao a cada boot (ofertas gravadas depois da migracao)
# ------------------------------------------------------------------

def _ofertas_depois_da_migracao(path, monitoramento, anuncio, dias_precos, uf=None):
    conn = sqlite3.connect(path)
    for dia, preco in dias_precos:
        vid = conn.execute('INSERT INTO verificacao (iniciada_em, monitoramento_id) VALUES (?, ?)',
                           (T[dia], monitoramento)).lastrowid
        conn.execute(
            "INSERT INTO oferta (anuncio_id, verificacao_id, preco, localizacao, uf, capturada_em)"
            " VALUES (?, ?, ?, 'Bauru, Centro', ?, ?)", (anuncio, vid, preco, uf, T[dia]))
    conn.commit()
    conn.close()


def test_reconciliacao_absorve_ofertas_novas(banco):
    a, b = banco.anuncio('a'), banco.anuncio('b')
    banco.oferta(banco.m1, a, 1, preco=100)
    banco.fechar()
    db.init_db(banco.path)

    # depois da migracao: a cai de preco em M1 (dias 5 e 6), aparece em M2, b surge
    _ofertas_depois_da_migracao(banco.path, banco.m1, a, [(5, 80), (6, 80)])
    _ofertas_depois_da_migracao(banco.path, banco.m2, a, [(7, 80)])
    _ofertas_depois_da_migracao(banco.path, banco.m1, b, [(7, 300)])
    db.init_db(banco.path)

    estados_a = _q(banco.path, 'SELECT * FROM oferta_estado WHERE anuncio_id = ? ORDER BY id', a)
    assert [(e['preco'], e['vigente_desde'], e['visto_ate'], e['substituido_em'])
            for e in estados_a] == [(100, T[1], T[1], T[5]), (80, T[5], T[7], None)]
    presenca = {(r['monitoramento_id'], r['anuncio_id']): r for r in
                _q(banco.path, 'SELECT * FROM anuncio_monitoramento')}
    assert (presenca[(banco.m1, a)]['ultima_vez'], presenca[(banco.m1, a)]['ultimo_preco']) == (T[6], 80)
    assert presenca[(banco.m1, a)]['primeira_vez'] == T[1]
    assert (banco.m2, a) in presenca and (banco.m1, b) in presenca
    assert len(_q(banco.path, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', b)) == 1


def test_reconciliacao_uf_ausente_nao_abre_estado(banco):
    a = banco.anuncio('a')
    banco.oferta(banco.m1, a, 1, uf='SP')
    banco.fechar()
    db.init_db(banco.path)

    _ofertas_depois_da_migracao(banco.path, banco.m1, a, [(2, 1000)], uf=None)
    _ofertas_depois_da_migracao(banco.path, banco.m1, a, [(3, 1000)], uf='SP')
    db.init_db(banco.path)

    [estado] = _q(banco.path, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', a)
    assert (estado['uf'], estado['vigente_desde'], estado['visto_ate']) == ('SP', T[1], T[3])
