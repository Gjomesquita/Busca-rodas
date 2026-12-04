"""Deletar um Monitoramento com presenca e estados (B-023, D5).

Design: docs/DESENHO_DEDUP_OFERTA.md (secao 11; lote 5).
- presenca do dono cai no ON DELETE CASCADE; ofertas e verificacoes do
  dono sao apagadas como antes;
- estados (oferta_estado) sao globais por anuncio e FICAM;
- a lista, o painel, as novidades e os precos de outro Monitoramento nao
  mudam.
"""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import db  # noqa: E402
from offer_store import OfferStore  # noqa: E402


def _oferta(nome, preco=50000.0):
    return {'titulo': nome, 'link': f'https://x.com/{nome}', 'preco': preco, 'site': 'olx',
            'localizacao': 'Bauru, Centro', 'uf': 'SP'}


@pytest.fixture
def cenario(tmp_path):
    """M1 ve a, b e c; M2 ve b e c. c muda de preco (visto por M1 e por M2)."""
    store = OfferStore(str(tmp_path / 't.db'))
    m1 = store.listar_monitoramentos()[0]['id']
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('povoa')], monitoramento_id=m1)    # 1a execucao
    store.registrar_verificacao([_oferta('a'), _oferta('b'), _oferta('c', 100)],
                                monitoramento_id=m1)
    store.registrar_verificacao([_oferta('b'), _oferta('c', 100)], monitoramento_id=m2)
    store.registrar_verificacao([_oferta('c', 90)], monitoramento_id=m1)    # queda vista por M1
    store.registrar_verificacao([_oferta('b'), _oferta('c', 90)], monitoramento_id=m2)
    return store, m1, m2


def _q(store, sql, *args):
    conn = sqlite3.connect(store.db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def _foto_de_m2(store, m2):
    lista = store.listar_anuncios(monitoramento_id=m2, sort='titulo', direction='asc')
    return {
        'lista': [(i['titulo'], i['preco_atual'], i['uf']) for i in lista['items']],
        'painel': store.resumo_monitoramentos()[m2],
        'novidades': sorted(n['titulo'] for n in
                            store.novidades_nao_vistas(monitoramento_id=m2)['items']),
        'presenca': _q(store, 'SELECT * FROM anuncio_monitoramento WHERE monitoramento_id = ?'
                              ' ORDER BY anuncio_id', m2),
    }


def test_deletar_m1_preserva_presenca_e_lista_de_m2(cenario):
    store, m1, m2 = cenario
    antes = _foto_de_m2(store, m2)

    store.deletar_monitoramento(m1)

    assert _foto_de_m2(store, m2) == antes
    assert antes['lista'] == [('b', 50000.0, 'SP'), ('c', 90.0, 'SP')]


def test_deletar_remove_presenca_e_entradas_do_dono(cenario):
    store, m1, _ = cenario
    store.deletar_monitoramento(m1)

    assert _q(store, 'SELECT * FROM anuncio_monitoramento WHERE monitoramento_id = ?', m1) == []
    assert _q(store, 'SELECT * FROM verificacao WHERE monitoramento_id = ?', m1) == []
    # entradas de oferta que sobram sao todas de verificacoes de M2
    orfas = _q(store, 'SELECT o.id FROM oferta o LEFT JOIN verificacao v'
                      ' ON v.id = o.verificacao_id WHERE v.id IS NULL')
    assert orfas == []
    assert m1 not in store.resumo_monitoramentos()


def test_deletar_monitoramento_mantem_estados(cenario):
    store, m1, _ = cenario
    antes = _q(store, 'SELECT * FROM oferta_estado ORDER BY id')

    store.deletar_monitoramento(m1)

    assert _q(store, 'SELECT * FROM oferta_estado ORDER BY id') == antes
    # inclusive do anuncio que so M1 via (D5: estado e global, como o anuncio)
    a = _q(store, "SELECT id FROM anuncio WHERE link = 'https://x.com/a'")[0]['id']
    assert len(_q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', a)) == 1


def test_deletar_nao_muda_preco_atual_compartilhado(cenario):
    store, m1, m2 = cenario
    preco_c = lambda: {i['titulo']: i['preco_atual']  # noqa: E731
                       for i in store.listar_anuncios()['items']}['c']
    assert preco_c() == 90

    store.deletar_monitoramento(m1)

    assert preco_c() == 90
    # e o historico do estado de c (100 -> 90) continua inteiro
    precos = [e['preco'] for e in _q(store, 'SELECT e.preco FROM oferta_estado e'
                                            " JOIN anuncio a ON a.id = e.anuncio_id"
                                            " WHERE a.link = 'https://x.com/c' ORDER BY e.id")]
    assert precos == [100.0, 90.0]


def test_anuncio_so_de_m1_continua_global_com_preco(cenario):
    store, m1, m2 = cenario
    store.deletar_monitoramento(m1)
    itens = {i['titulo']: i for i in store.listar_anuncios()['items']}
    assert itens['a']['preco_atual'] == 50000.0          # estado preservado (D5)
    assert 'a' not in {i['titulo'] for i in store.listar_anuncios(monitoramento_id=m2)['items']}


def test_m2_continua_gravando_depois_da_delecao(cenario):
    store, m1, m2 = cenario
    store.deletar_monitoramento(m1)

    res = store.registrar_verificacao([_oferta('a'), _oferta('c', 80)], monitoramento_id=m2)

    assert [n['titulo'] for n in res['novidades']] == ['a']   # a entra em M2 agora
    assert store.resumo_monitoramentos()[m2]['n_ofertas'] == 3
    correntes = _q(store, 'SELECT anuncio_id, COUNT(*) AS n FROM oferta_estado'
                          ' WHERE substituido_em IS NULL GROUP BY anuncio_id HAVING n > 1')
    assert correntes == []
    # boot depois da delecao + gravacao: nada a reconciliar, nada muda
    antes = _q(store, 'SELECT * FROM oferta_estado ORDER BY id')
    db.init_db(store.db_path)
    assert _q(store, 'SELECT * FROM oferta_estado ORDER BY id') == antes
