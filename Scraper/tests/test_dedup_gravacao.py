"""Gravacao deduplicada: presenca por Monitoramento + estado da oferta.

Design: docs/DESENHO_DEDUP_OFERTA.md (secoes 6, 8 e 9; lote 4).
A suite antiga (test_offer_store, test_monitoramentos, test_api_*,
test_scheduler) e o contrato de comportamento e roda sem mudar asserts.
"""
import os
import sqlite3
import subprocess
import sys
import textwrap

import pytest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, RAIZ)

import db  # noqa: E402
import migracao_v5  # noqa: E402
from offer_store import OfferStore  # noqa: E402


def _oferta(nome, preco=50000.0, **extra):
    d = {'titulo': nome, 'link': f'https://x.com/{nome}', 'preco': preco, 'site': 'olx',
         'localizacao': 'Bauru, Centro', 'uf': 'SP', 'cidade': 'Bauru', 'bairro': 'Centro'}
    d.update(extra)
    return d


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


@pytest.fixture
def m1(store):
    return store.listar_monitoramentos()[0]['id']


def _q(store, sql, *args):
    conn = sqlite3.connect(store.db_path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def _instante(store, verificacao_id):
    return _q(store, 'SELECT iniciada_em FROM verificacao WHERE id = ?', verificacao_id)[0]['iniciada_em']


def _anuncio_id(store, nome):
    return _q(store, 'SELECT id FROM anuncio WHERE link = ?', f'https://x.com/{nome}')[0]['id']


# ------------------------------------------------------------------
# Escrita
# ------------------------------------------------------------------

def test_verificacoes_iguais_um_estado_uma_entrada(store, m1):
    ids = [store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)['verificacao_id']
           for _ in range(10)]
    a = _anuncio_id(store, 'a')

    assert len(_q(store, 'SELECT * FROM oferta WHERE anuncio_id = ?', a)) == 1     # so a entrada
    [estado] = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', a)
    assert estado['vigente_desde'] == _instante(store, ids[0])
    assert estado['visto_ate'] == _instante(store, ids[-1])
    assert estado['substituido_em'] is None
    [presenca] = _q(store, 'SELECT * FROM anuncio_monitoramento WHERE anuncio_id = ?', a)
    assert (presenca['primeira_vez'], presenca['ultima_vez']) == \
        (_instante(store, ids[0]), _instante(store, ids[-1]))


def test_mudanca_preco_fecha_e_abre_estado(store, m1):
    v1 = store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)['verificacao_id']
    v2 = store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)['verificacao_id']
    v3 = store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m1)['verificacao_id']
    a = _anuncio_id(store, 'a')

    antigo, atual = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ? ORDER BY id', a)
    assert (antigo['preco'], antigo['vigente_desde'], antigo['visto_ate'], antigo['substituido_em']) == \
        (100, _instante(store, v1), _instante(store, v2), _instante(store, v3))
    assert (atual['preco'], atual['vigente_desde'], atual['visto_ate'], atual['substituido_em']) == \
        (90, _instante(store, v3), _instante(store, v3), None)
    assert antigo['substituido_em'] == atual['vigente_desde']
    [presenca] = _q(store, 'SELECT ultimo_preco FROM anuncio_monitoramento WHERE anuncio_id = ?', a)
    assert presenca['ultimo_preco'] == 90


def test_mesmo_anuncio_dois_monitoramentos(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)            # 1a: povoa
    r1 = store.registrar_verificacao([_oferta('b')], monitoramento_id=m1)
    r2 = store.registrar_verificacao([_oferta('b')], monitoramento_id=m2)
    b = _anuncio_id(store, 'b')

    assert [n['titulo'] for n in r1['novidades']] == ['b']                       # novo em M1
    assert [n['titulo'] for n in r2['novidades']] == ['b']                       # e em M2 (Q8a)
    assert len(_q(store, 'SELECT * FROM anuncio_monitoramento WHERE anuncio_id = ?', b)) == 2
    assert len(_q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', b)) == 1
    assert len(_q(store, 'SELECT * FROM oferta WHERE anuncio_id = ?', b)) == 2   # uma entrada por M
    # terceira visita de M2: nem novidade nem linha nova
    r3 = store.registrar_verificacao([_oferta('b')], monitoramento_id=m2)
    assert r3['novidades'] == []
    assert len(_q(store, 'SELECT * FROM oferta WHERE anuncio_id = ?', b)) == 2


def test_link_repetido_na_mesma_verificacao(store, m1):
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)            # povoa
    res = store.registrar_verificacao([_oferta('b'), _oferta('b')], monitoramento_id=m1)
    assert len(res['novidades']) == 1
    assert len(_q(store, 'SELECT * FROM oferta WHERE anuncio_id = ?', _anuncio_id(store, 'b'))) == 1


def test_uf_ausente_na_gravacao_nao_abre_estado(store, m1):
    store.registrar_verificacao([_oferta('a', uf='SP')], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('a', uf=None, cidade=None, bairro=None)],
                                monitoramento_id=m1)
    [estado] = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', _anuncio_id(store, 'a'))
    assert (estado['uf'], estado['cidade']) == ('SP', 'Bauru')


def test_localizacao_com_data_colada_nao_abre_estado(store, m1):
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('a', localizacao='Bauru, CentroHoje, 12:18')],
                                monitoramento_id=m1)
    assert len(_q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?',
                  _anuncio_id(store, 'a'))) == 1


def test_escrita_deduplicada_nao_dispara_reconciliacao(store, m1):
    for preco in (100, 100, 90):
        store.registrar_verificacao([_oferta('a', preco), _oferta('b')], monitoramento_id=m1)
    conn = db.connect(store.db_path)
    try:
        assert migracao_v5.precisa_reconciliar(conn) is False
    finally:
        conn.close()
    antes = _q(store, 'SELECT * FROM oferta_estado ORDER BY id')
    db.init_db(store.db_path)                                                   # boot
    assert _q(store, 'SELECT * FROM oferta_estado ORDER BY id') == antes


# ------------------------------------------------------------------
# Leituras
# ------------------------------------------------------------------

def test_listagem_preco_atual_do_estado_corrente(store, m1):
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('a', 90, localizacao='Agudos, Centro',
                                         cidade='Agudos', uf='SP')], monitoramento_id=m1)

    for res in (store.listar_anuncios(), store.listar_anuncios(monitoramento_id=m1)):
        [item] = res['items']
        assert (item['preco_atual'], item['localizacao'], item['cidade']) == (90, 'Agudos, Centro', 'Agudos')
    assert store.listar_anuncios(preco_max=95)['total'] == 1
    assert store.listar_anuncios(preco_min=95)['total'] == 0
    assert store.listar_anuncios(localizacao='Agudos')['total'] == 1


def test_novidade_mostra_preco_da_descoberta(store, m1):
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)            # povoa
    res = store.registrar_verificacao([_oferta('b', 100)], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('b', 80)], monitoramento_id=m1)

    [nov] = store.ofertas_da_verificacao(res['verificacao_id'])
    assert nov['preco'] == 100                                                  # snapshot da entrada
    precos = {i['titulo']: i['preco_atual'] for i in store.listar_anuncios()['items']}
    assert precos['b'] == 80                                                    # preco corrente


def test_painel_n_ofertas_pela_presenca(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a'), _oferta('b')], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('b'), _oferta('c')], monitoramento_id=m2)
    store.registrar_verificacao([_oferta('a'), _oferta('b')], monitoramento_id=m1)
    resumo = store.resumo_monitoramentos()
    assert resumo[m1]['n_ofertas'] == 2
    assert resumo[m2]['n_ofertas'] == 2
    assert resumo[m2]['n_novidades'] == 2       # b e c sao novos em M2 (1a de M2, nao do sistema)
    assert store.listar_anuncios(monitoramento_id=m2)['total'] == 2


# ------------------------------------------------------------------
# Concorrencia (dois processos, como o CLI main.py ao lado do servico)
# ------------------------------------------------------------------

_SCRIPT_ESCRITOR = textwrap.dedent('''
    import sys
    sys.path.insert(0, sys.argv[1])
    from offer_store import OfferStore
    store = OfferStore(sys.argv[2])
    mid, base = int(sys.argv[3]), float(sys.argv[4])
    for i in range(25):
        preco = base + (i % 2)
        store.registrar_verificacao(
            [{'titulo': 'x', 'link': 'https://x.com/disputado', 'preco': preco, 'site': 'olx'}],
            monitoramento_id=mid)
''')


def test_um_estado_corrente_sob_concorrencia(store, m1, tmp_path):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('povoa')], monitoramento_id=m1)
    script = tmp_path / 'escritor.py'
    script.write_text(_SCRIPT_ESCRITOR, encoding='utf-8')

    procs = [subprocess.Popen([sys.executable, str(script), RAIZ, store.db_path, str(mid), base],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
             for mid, base in ((m1, '1000'), (m2, '2000'))]
    saidas = [p.communicate(timeout=120) for p in procs]
    for p, (_, err) in zip(procs, saidas):
        assert p.returncode == 0, err.decode('utf-8', 'replace')[-2000:]

    a = _anuncio_id(store, 'disputado')
    estados = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ? ORDER BY id', a)
    correntes = [e for e in estados if e['substituido_em'] is None]
    assert len(correntes) == 1
    # cadeia coerente: cada estado fechado termina quando o seguinte comeca
    for antes, depois in zip(estados, estados[1:]):
        assert antes['substituido_em'] == depois['vigente_desde']
    assert len(_q(store, 'SELECT * FROM verificacao WHERE monitoramento_id IN (?, ?)', m1, m2)) == 51
    assert len(_q(store, 'SELECT * FROM anuncio_monitoramento WHERE anuncio_id = ?', a)) == 2


def test_link_repetido_na_entrada_nao_vira_queda(store, m1):
    # Mesmo anuncio duas vezes na verificacao em que entrou no Monitoramento:
    # e uma novidade com o ultimo preco lido, nao uma queda de 100 para 90.
    store.registrar_verificacao([_oferta('a', 1)], monitoramento_id=m1)   # povoa
    res = store.registrar_verificacao([_oferta('b', 100), _oferta('b', 90)], monitoramento_id=m1)
    assert len(res['novidades']) == 1
    assert res['novidades'][0]['preco'] == 90.0
    assert res['quedas_preco'] == []
    estados = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?', _anuncio_id(store, 'b'))
    assert len(estados) == 1 and estados[0]['preco'] == 90.0
    assert len(_q(store, 'SELECT * FROM oferta WHERE anuncio_id = ?', _anuncio_id(store, 'b'))) == 1


def test_link_repetido_com_tracking_e_o_mesmo_anuncio(store, m1):
    store.registrar_verificacao([_oferta('a', 1)], monitoramento_id=m1)
    res = store.registrar_verificacao(
        [_oferta('b', 100), _oferta('b', 90, link='https://x.com/b?utm_source=feed')],
        monitoramento_id=m1)
    assert len(res['novidades']) == 1
    assert res['quedas_preco'] == []
    assert len(_q(store, 'SELECT * FROM anuncio WHERE link LIKE ?', '%/b%')) == 1


def test_mudanca_de_cidade_sem_uf_nao_herda_uf_antiga(store, m1):
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)
    store.registrar_verificacao(
        [_oferta('a', localizacao='Curitiba, Batel', uf=None, cidade='Curitiba', bairro='Batel')],
        monitoramento_id=m1)
    [corrente] = _q(store, 'SELECT * FROM oferta_estado WHERE anuncio_id = ?'
                    ' AND substituido_em IS NULL', _anuncio_id(store, 'a'))
    assert (corrente['localizacao'], corrente['uf'], corrente['cidade']) == (
        'Curitiba, Batel', None, 'Curitiba')


def test_entrada_em_outro_monitoramento_herda_uf_do_estado(store, m1):
    # M2 ve o anuncio sem UF (payload da OLX faltou): a linha de entrada herda
    # UF/cidade/bairro do estado global, como o proprio estado faria.
    store.registrar_verificacao([_oferta('a')], monitoramento_id=m1)
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', uf=None, cidade=None, bairro=None)],
                                monitoramento_id=m2)
    entrada = _q(store, 'SELECT o.uf, o.cidade, o.bairro, o.descobridora FROM oferta o'
                 ' JOIN verificacao v ON v.id = o.verificacao_id'
                 ' WHERE v.monitoramento_id = ?', m2)
    assert entrada == [{'uf': 'SP', 'cidade': 'Bauru', 'bairro': 'Centro', 'descobridora': 1}]
