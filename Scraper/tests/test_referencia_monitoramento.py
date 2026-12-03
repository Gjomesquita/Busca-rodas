"""Cidade de referencia do Monitoramento (usada para a distancia na lista).

Fluxo: o front escolhe {cidade, uf} na lista de municipios do IBGE e grava
no Monitoramento; a API devolve a referencia junto do monitoramento.
"""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import db  # noqa: E402
from offer_store import REFERENCIA_NAO_INFORMADA, OfferStore  # noqa: E402


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


def _param(modelo='Sprinter'):
    return {'marca': 'x', 'modelo': modelo, 'ano_min': 2000, 'ano_max': 2015,
            'preco_min': 1000, 'preco_max': 90000, 'localizacao': 'SP'}


def test_migracao_adiciona_colunas_em_banco_antigo(tmp_path):
    caminho = str(tmp_path / 'antigo.db')
    db.init_db(caminho)
    conn = sqlite3.connect(caminho)
    conn.execute('ALTER TABLE monitoramento DROP COLUMN referencia_cidade')
    conn.execute('ALTER TABLE monitoramento DROP COLUMN referencia_uf')
    conn.commit()
    conn.close()

    db.init_db(caminho)   # boot: migra no lugar
    db.init_db(caminho)   # idempotente

    conn = sqlite3.connect(caminho)
    colunas = {r[1] for r in conn.execute('PRAGMA table_info(monitoramento)')}
    versao = conn.execute('SELECT MAX(version) FROM schema_info').fetchone()[0]
    conn.close()
    assert {'referencia_cidade', 'referencia_uf'} <= colunas
    assert versao == db.SCHEMA_VERSION      # nao sobe a versao (ver db.py)


def test_monitoramento_sem_referencia(store):
    mid = store.criar_monitoramento('Vans', '30m', [_param()])
    assert store.obter_monitoramento(mid)['referencia'] is None


def test_criar_com_referencia_normaliza(store):
    mid = store.criar_monitoramento('Vans', '30m', [_param()],
                                    referencia={'cidade': '  Bauru ', 'uf': 'sp'})
    assert store.obter_monitoramento(mid)['referencia'] == {'cidade': 'Bauru', 'uf': 'SP'}


def test_listar_traz_a_referencia(store):
    a = store.criar_monitoramento('A', '30m', [_param()], referencia={'cidade': 'Bauru', 'uf': 'SP'})
    b = store.criar_monitoramento('B', '30m', [_param()])
    por_id = {m['id']: m['referencia'] for m in store.listar_monitoramentos()}
    assert por_id[a] == {'cidade': 'Bauru', 'uf': 'SP'}
    assert por_id[b] is None


def test_editar_sem_o_campo_mantem_a_referencia(store):
    mid = store.criar_monitoramento('Vans', '30m', [_param()],
                                    referencia={'cidade': 'Bauru', 'uf': 'SP'})
    store.atualizar_monitoramento(mid, titulo='Vans 2')
    assert store.obter_monitoramento(mid)['referencia'] == {'cidade': 'Bauru', 'uf': 'SP'}


def test_editar_troca_e_limpa_a_referencia(store):
    mid = store.criar_monitoramento('Vans', '30m', [_param()],
                                    referencia={'cidade': 'Bauru', 'uf': 'SP'})
    store.atualizar_monitoramento(mid, referencia={'cidade': 'Salvador', 'uf': 'BA'})
    assert store.obter_monitoramento(mid)['referencia'] == {'cidade': 'Salvador', 'uf': 'BA'}
    store.atualizar_monitoramento(mid, referencia=None)
    assert store.obter_monitoramento(mid)['referencia'] is None


@pytest.mark.parametrize('ref', [
    {'cidade': 'Bauru', 'uf': 'XX'},
    {'cidade': '   ', 'uf': 'SP'},
    {'cidade': 'Bauru'},
    'Bauru/SP',
])
def test_referencia_invalida_e_recusada(store, ref):
    antes = len(store.listar_monitoramentos())   # o banco novo ja traz o seed
    with pytest.raises(ValueError):
        store.criar_monitoramento('Vans', '30m', [_param()], referencia=ref)
    assert len(store.listar_monitoramentos()) == antes   # nada foi criado pela metade


def test_editar_com_referencia_invalida_nao_muda_nada(store):
    mid = store.criar_monitoramento('Vans', '30m', [_param()],
                                    referencia={'cidade': 'Bauru', 'uf': 'SP'})
    with pytest.raises(ValueError):
        store.atualizar_monitoramento(mid, titulo='Novo', referencia={'cidade': 'X', 'uf': 'ZZ'})
    mon = store.obter_monitoramento(mid)
    assert mon['titulo'] == 'Vans'
    assert mon['referencia'] == {'cidade': 'Bauru', 'uf': 'SP'}


def test_sentinela_e_distinta_de_none():
    assert REFERENCIA_NAO_INFORMADA is not None
