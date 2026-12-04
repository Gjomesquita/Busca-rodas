"""Testes da localizacao dos anuncios (texto limpo, cidade, bairro, UF).

Casos reais tirados do banco (OLX com data relativa colada; ML com
estado por extenso). O HTML
da OLX aqui e SINTETICO (mesma estrutura do card e do payload interno),
sem dados reais de anunciantes.
"""
import json
import os
import sqlite3
import sys

import pytest

RAIZ = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, RAIZ)

import db
from difference_detector import DifferenceDetector
from localizacao import (
    dividir_cidade_bairro,
    enriquecer_localizacao,
    list_id_do_link,
    locais_olx,
    REGIOES,
    UFS,
    normalizar_localizacao,
    normalizar_regiao,
    normalizar_uf,
    parse_cidade_estado,
    regiao_da_uf,
    separar_data_relativa,
    uf_de_estado,
)
from offer_store import OfferStore


def _padroes():
    with open(os.path.join(RAIZ, 'config', 'site_patterns.json'), encoding='utf-8') as f:
        return json.load(f)['sites']


# ------------------------------------------------------------------
# Data relativa da OLX colada na localizacao
# ------------------------------------------------------------------

@pytest.mark.parametrize('entrada, localizacao, data', [
    ('Bauru, Jardim Terra BrancaHoje, 12:18', 'Bauru, Jardim Terra Branca', 'Hoje, 12:18'),
    ('Bauru, Jardim Terra BrancaOntem, 12:18', 'Bauru, Jardim Terra Branca', 'Ontem, 12:18'),
    ('Bauru, Jardim Terra Branca12 de nov, 12:18', 'Bauru, Jardim Terra Branca', '12 de nov, 12:18'),
    ('São Paulo, PinheirosHoje, 10:19', 'São Paulo, Pinheiros', 'Hoje, 10:19'),
    ('Recife, IpsepOntem, 09:02', 'Recife, Ipsep', 'Ontem, 09:02'),
    ('Brasília, Riacho Fundo II15 de out, 20:07', 'Brasília, Riacho Fundo II', '15 de out, 20:07'),
    ('Vinhedo, João XXIII27 de out, 13:52', 'Vinhedo, João XXIII', '27 de out, 13:52'),
    ('Filadélfia9 de nov, 08:00', 'Filadélfia', '9 de nov, 08:00'),
    ('Bauru, CentroHoje,12:18', 'Bauru, Centro', 'Hoje,12:18'),
    ('Bauru, Centro 3 de jan. de 2025, 07:05', 'Bauru, Centro', '3 de jan. de 2025, 07:05'),
    ('Carapicuíba - São Paulo', 'Carapicuíba - São Paulo', None),
    ('  Vila Velha,   ES  ', 'Vila Velha, ES', None),
    (None, None, None),
    ('   ', None, None),
    ('Hoje, 12:18', None, 'Hoje, 12:18'),
])
def test_separar_data_relativa(entrada, localizacao, data):
    assert separar_data_relativa(entrada) == (localizacao, data)


@pytest.mark.parametrize('texto', [
    'Bauru, Jardim Terra BrancaHoje, 12:18',
    'Vinhedo, João XXIII27 de out, 13:52',
    'Carapicuíba - São Paulo',
    'Centro',
])
def test_normalizar_localizacao_idempotente(texto):
    uma = normalizar_localizacao(texto)
    assert normalizar_localizacao(uma) == uma


# ------------------------------------------------------------------
# UF e estado por extenso
# ------------------------------------------------------------------

@pytest.mark.parametrize('entrada, esperado', [
    ('SP', 'SP'), ('sp', 'SP'), (' rj ', 'RJ'), ('XX', None), ('', None),
    (None, None), (35, None), ('São Paulo', None),
])
def test_normalizar_uf(entrada, esperado):
    assert normalizar_uf(entrada) == esperado


@pytest.mark.parametrize('entrada, esperado', [
    ('São Paulo', 'SP'), ('sao paulo', 'SP'), ('SAO  PAULO', 'SP'),
    ('Distrito Federal', 'DF'), ('Pará', 'PA'), ('Paraná', 'PR'),
    ('Mato Grosso', 'MT'), ('Mato Grosso do Sul', 'MS'), ('Espírito Santo', 'ES'),
    ('Rio Grande do Norte', 'RN'), ('Piauí', 'PI'), ('SP', 'SP'),
    ('Atlântida', None), (None, None),
])
def test_uf_de_estado(entrada, esperado):
    assert uf_de_estado(entrada) == esperado


@pytest.mark.parametrize('entrada, esperado', [
    ('Carapicuíba - São Paulo', {'cidade': 'Carapicuíba', 'bairro': None, 'uf': 'SP'}),
    ('Ceilândia - Distrito Federal', {'cidade': 'Ceilândia', 'bairro': None, 'uf': 'DF'}),
    ('Vitória Da Conquista - Bahia', {'cidade': 'Vitória Da Conquista', 'bairro': None, 'uf': 'BA'}),
    ('Barra Velha - Santa Catarina', {'cidade': 'Barra Velha', 'bairro': None, 'uf': 'SC'}),
    ('Sao Paulo - Sao Paulo', {'cidade': 'Sao Paulo', 'bairro': None, 'uf': 'SP'}),
    ('Pará de Minas - Minas Gerais', {'cidade': 'Pará de Minas', 'bairro': None, 'uf': 'MG'}),
    ('Belém - Pará', {'cidade': 'Belém', 'bairro': None, 'uf': 'PA'}),
    ('Moema - São Paulo - São Paulo', {'cidade': 'São Paulo', 'bairro': 'Moema', 'uf': 'SP'}),
    ('Campinas - SP', {'cidade': 'Campinas', 'bairro': None, 'uf': 'SP'}),
    ('Goiânia/GO', {'cidade': 'Goiânia', 'bairro': None, 'uf': 'GO'}),
    ('Recife (PE)', {'cidade': 'Recife', 'bairro': None, 'uf': 'PE'}),
    ('Centro', {'cidade': None, 'bairro': None, 'uf': None}),
    ('Cidade - Estado Inexistente', {'cidade': None, 'bairro': None, 'uf': None}),
    ('Recife, Ip', {'cidade': None, 'bairro': None, 'uf': None}),
    (None, {'cidade': None, 'bairro': None, 'uf': None}),
])
def test_parse_cidade_estado(entrada, esperado):
    assert parse_cidade_estado(entrada) == esperado


def test_dividir_cidade_bairro():
    assert dividir_cidade_bairro('Bauru, Jardim Terra Branca') == ('Bauru', 'Jardim Terra Branca')
    assert dividir_cidade_bairro('Filadélfia') == ('Filadélfia', None)
    assert dividir_cidade_bairro(None) == (None, None)


def test_list_id_do_link():
    base = 'https://sp.olx.com.br/sao-paulo-e-regiao/autos-e-pecas/carros-vans-e-utilitarios/'
    assert list_id_do_link(base + 'sprinter-313-2011-1556502345') == '1556502345'
    assert list_id_do_link(base + 'sprinter-313-2011-1556502345?lis=x') == '1556502345'
    assert list_id_do_link('https://www.olx.com.br/') is None
    assert list_id_do_link(None) is None


# ------------------------------------------------------------------
# OLX: card + payload interno (HTML sintetico)
# ------------------------------------------------------------------

_LINK_A = ('https://sp.olx.com.br/sao-paulo-e-regiao/autos-e-pecas/'
           'carros-vans-e-utilitarios/sprinter-313-chassi-2011-1556502345')
_LINK_B = ('https://df.olx.com.br/distrito-federal-e-regiao/autos-e-pecas/'
           'carros-vans-e-utilitarios/sprinter-415-furgao-2019-1557000001')
_LINK_C = ('https://mg.olx.com.br/belo-horizonte-e-regiao/autos-e-pecas/'
           'carros-vans-e-utilitarios/daily-35s14-2015-1557000002')


def _card(link, titulo, preco, local, data):
    return (
        f'<section class="olx-adcard"><a class="olx-adcard__link" href="{link}">'
        f'<h2 class="olx-adcard__title">{titulo}</h2></a>'
        f'<h3 class="olx-adcard__price">{preco}</h3>'
        '<div class="olx-adcard__location-date">'
        f'<p class="typo-caption olx-adcard__location"><!-- -->{local}</p>'
        f'<p class="typo-caption olx-adcard__date">{data}</p></div></section>'
    )


def _payload(ads):
    texto = '0:{"x":1}\n5:{"props":{"ads":' + json.dumps(ads) + '}}'
    # Mesmo formato do Next.js: string JS com escapes dentro do push
    return f'<script>self.__next_f.push([1,{json.dumps(texto)}])</script>'


def _html_olx(com_payload=True):
    cards = (
        _card(_LINK_A, 'Sprinter 313', 'R$ 75.000', 'Carapicuíba, Jardim Tonato', 'Hoje, 12:19')
        + _card(_LINK_B, 'Sprinter 415', 'R$ 120.000', 'Águas Lindas de Goiás, Jardim Brasília', 'Ontem, 08:00')
        + _card(_LINK_C, 'Daily', 'R$ 90.000', 'Contagem, Eldorado', '12 de nov, 10:00')
    )
    ads = [
        {'listId': 1556502345, 'url': _LINK_A, 'location': 'Carapicuíba, Jardim Tonato',
         'locationDetails': {'municipality': 'Carapicuíba', 'ddd': '11',
                             'neighbourhood': 'Jardim Tonato', 'uf': 'SP'}},
        {'listId': 1557000001, 'url': _LINK_B,
         'locationDetails': {'municipality': 'Águas Lindas de Goiás', 'ddd': '61',
                             'neighbourhood': 'Jardim Brasília', 'uf': 'GO'}},
        {'advertisingId': 'banner-1', 'deviceType': 'desktop'},   # placeholder sem url
    ]   # Daily (C) fora do payload: cai no texto do card, sem UF
    return '<html><body>' + cards + (_payload(ads) if com_payload else '') + '</body></html>'


def test_locais_olx_le_payload():
    locais = locais_olx(_html_olx())
    assert locais == {
        '1556502345': {'cidade': 'Carapicuíba', 'bairro': 'Jardim Tonato', 'uf': 'SP'},
        '1557000001': {'cidade': 'Águas Lindas de Goiás', 'bairro': 'Jardim Brasília', 'uf': 'GO'},
    }


@pytest.mark.parametrize('html', [None, '', '<html></html>',
                                  '<script>self.__next_f.push([1,"\\"ads\\":[{quebrado"])</script>'])
def test_locais_olx_tolerante_a_payload_ausente_ou_quebrado(html):
    assert locais_olx(html) == {}


@pytest.fixture
def scraper(monkeypatch):
    monkeypatch.chdir(RAIZ)   # PatternManager le config/ relativo ao cwd
    from engines.adaptive_scraper import AdaptiveScraper
    return AdaptiveScraper()


def test_extracao_olx_separa_localizacao_cidade_bairro_uf(scraper):
    resultados = scraper._organize_results(_html_olx(), _padroes()['olx'], 'olx', 'sprinter')
    por_link = {r['link']: r for r in resultados}
    assert len(por_link) == 3

    a = por_link[_LINK_A]
    assert a['localizacao'] == 'Carapicuíba, Jardim Tonato'   # antes: "...TonatoHoje, 12:19"
    assert (a['cidade'], a['bairro'], a['uf']) == ('Carapicuíba', 'Jardim Tonato', 'SP')

    b = por_link[_LINK_B]   # Entorno do DF: UF real (GO) vem do payload, nao do subdominio
    assert (b['cidade'], b['uf']) == ('Águas Lindas de Goiás', 'GO')

    c = por_link[_LINK_C]   # fora do payload: cidade/bairro do card, UF vazia
    assert c['localizacao'] == 'Contagem, Eldorado'
    assert (c['cidade'], c['bairro'], c['uf']) == ('Contagem', 'Eldorado', None)


def test_extracao_olx_sem_payload_nao_quebra(scraper):
    resultados = scraper._organize_results(_html_olx(com_payload=False), _padroes()['olx'],
                                           'olx', 'sprinter')
    assert [r['uf'] for r in resultados] == [None, None, None]
    assert resultados[0]['localizacao'] == 'Carapicuíba, Jardim Tonato'
    assert resultados[0]['cidade'] == 'Carapicuíba'


def test_extracao_olx_seletor_antigo_tambem_e_limpo(scraper):
    """Fallback [class*='location'] (layout mudou): a data colada e removida."""
    padrao = dict(_padroes()['olx'])
    padrao['selectors'] = dict(padrao['selectors'], location="[class*='location']")
    resultados = scraper._organize_results(_html_olx(), padrao, 'olx', 'sprinter')
    assert resultados[0]['localizacao'] == 'Carapicuíba, Jardim Tonato'


def test_extracao_mercadolivre_estado_vira_uf(scraper):
    html = (
        '<html><body><div class="ui-search-result__wrapper">'
        '<a class="poly-component__title" href="https://carro.mercadolivre.com.br/MLB-1">Sprinter</a>'
        '<span class="andes-money-amount__fraction">80.000</span>'
        '<span class="poly-component__location">Carapicuíba - São Paulo</span>'
        '</div></body></html>'
    )
    [r] = scraper._organize_results(html, _padroes()['mercadolivre'], 'mercadolivre', 'sprinter')
    assert r['localizacao'] == 'Carapicuíba - São Paulo'
    assert (r['cidade'], r['bairro'], r['uf']) == ('Carapicuíba', None, 'SP')


def test_daniel_garcia_nao_grava_descricao_como_localizacao():
    assert _padroes()['daniel garcia leiloes']['selectors']['location'] == ''


def test_card_que_quebra_nao_derruba_o_site(scraper, monkeypatch):
    original = scraper.infoExtractHelper._extract_info
    chamadas = []

    def falha_no_primeiro(container, pattern):
        chamadas.append(1)
        return None if len(chamadas) == 1 else original(container, pattern)

    monkeypatch.setattr(scraper.infoExtractHelper, '_extract_info', falha_no_primeiro)
    resultados = scraper._organize_results(_html_olx(), _padroes()['olx'], 'olx', 'sprinter')
    assert len(resultados) == 2


def test_enriquecer_sem_formato_so_limpa():
    ofertas = [{'localizacao': 'Bauru, CentroHoje, 12:18', 'uf': 'sp'}]
    enriquecer_localizacao(ofertas)
    assert ofertas[0] == {'localizacao': 'Bauru, Centro', 'uf': 'SP',
                          'cidade': None, 'bairro': None}


# ------------------------------------------------------------------
# Gravacao e listagem (OfferStore)
# ------------------------------------------------------------------

@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


def _oferta(link, **campos):
    d = {'titulo': link, 'link': f'https://x.com/{link}', 'preco': 50000.0, 'site': 'olx'}
    d.update(campos)
    return d


def test_gravacao_limpa_localizacao_e_normaliza_uf(store):
    store.registrar_verificacao([
        _oferta('a', localizacao='Bauru, CentroHoje, 12:18', uf='sp',
                cidade=' Bauru ', bairro='Centro'),
        _oferta('b', localizacao='Recife, Ipsep', uf='XX'),
    ])
    itens = {i['titulo']: i for i in store.listar_anuncios()['items']}
    assert itens['a']['localizacao'] == 'Bauru, Centro'
    assert (itens['a']['uf'], itens['a']['cidade'], itens['a']['bairro']) == ('SP', 'Bauru', 'Centro')
    assert itens['b']['uf'] is None
    assert itens['b']['cidade'] is None


def test_filtro_uf_passa_a_funcionar(store):
    store.registrar_verificacao([
        _oferta('sp1', uf='SP'), _oferta('sp2', uf='sp'), _oferta('df1', uf='DF'), _oferta('sem'),
    ])
    assert store.listar_anuncios(uf='sp')['total'] == 2
    assert store.listar_anuncios(uf='DF')['total'] == 1


def test_novidade_traz_cidade_e_bairro(store):
    store.registrar_verificacao([_oferta('a')])   # 1a execucao: so povoa
    res = store.registrar_verificacao([
        _oferta('b', localizacao='Bauru, Centro', uf='SP', cidade='Bauru', bairro='Centro'),
    ])
    [nov] = store.ofertas_da_verificacao(res['verificacao_id'])
    assert (nov['cidade'], nov['bairro'], nov['uf']) == ('Bauru', 'Centro', 'SP')
    assert store.novidades_nao_vistas()['items'][0]['cidade'] == 'Bauru'


def test_banco_v4_existente_ganha_colunas_sem_ser_arquivado(tmp_path):
    caminho = str(tmp_path / 'v4.db')
    OfferStore(caminho).registrar_verificacao([_oferta('a', localizacao='Bauru, Centro')])
    conn = sqlite3.connect(caminho)   # simula banco v4 de antes das colunas
    conn.execute('ALTER TABLE oferta DROP COLUMN cidade')
    conn.execute('ALTER TABLE oferta DROP COLUMN bairro')
    conn.commit()
    conn.close()

    db.init_db(caminho)

    conn = sqlite3.connect(caminho)
    colunas = {r[1] for r in conn.execute('PRAGMA table_info(oferta)')}
    versao = conn.execute('SELECT MAX(version) FROM schema_info').fetchone()[0]
    n = conn.execute('SELECT COUNT(*) FROM oferta').fetchone()[0]
    conn.close()
    assert {'cidade', 'bairro'} <= colunas
    assert versao == db.SCHEMA_VERSION            # migra no lugar (v4 nao e arquivado)
    assert n == 1                                  # dados preservados
    assert not os.path.exists(str(tmp_path / 'v4-v2.db'))
    db.init_db(caminho)                            # idempotente


def test_difference_detector_aceita_localizacao_nula():
    # __new__: so o hash (puro), sem ler/gravar o historico em results/
    detector = DifferenceDetector.__new__(DifferenceDetector)
    com_nulo = {'titulo': 'a', 'link': 'l', 'site': 'olx', 'preco': 1, 'localizacao': None}
    vazio = dict(com_nulo, localizacao='')
    assert detector._create_offer_hash(com_nulo) == detector._create_offer_hash(vazio)


def test_ordenacao_por_cidade_e_uf(store):
    store.registrar_verificacao([
        _oferta('a', cidade='Santos', uf='SP', localizacao='Santos, Centro'),
        _oferta('b', cidade='Belo Horizonte', uf='MG', localizacao='Belo Horizonte, Savassi'),
        _oferta('c', cidade='Recife', uf='PE', localizacao='Recife, Boa Viagem'),
        _oferta('d', localizacao='Descricao sem cidade'),          # sem cidade/UF
    ])

    def ordem(campo, direcao):
        return [i[campo] for i in store.listar_anuncios(sort=campo, direction=direcao)['items']]

    # vazios sempre no fim, nas duas direcoes (nao abrem a lista com "—")
    assert ordem('cidade', 'asc') == ['Belo Horizonte', 'Recife', 'Santos', None]
    assert ordem('cidade', 'desc') == ['Santos', 'Recife', 'Belo Horizonte', None]
    assert ordem('uf', 'asc') == ['MG', 'PE', 'SP', None]
    assert ordem('uf', 'desc') == ['SP', 'PE', 'MG', None]


def test_ordenacao_por_cidade_e_uf_escopada_no_monitoramento(store):
    store.registrar_verificacao([
        _oferta('a', cidade='Santos', uf='SP'), _oferta('b'), _oferta('c', cidade='Recife', uf='PE'),
    ])
    mid = store.listar_monitoramentos()[0]['id']
    res = store.listar_anuncios(sort='uf', direction='asc', monitoramento_id=mid)
    assert [i['uf'] for i in res['items']] == ['PE', 'SP', None]
    assert res['total'] == 3



# ------------------------------------------------------------------
# Regiao do Brasil (derivada da UF) e filtros por estado/regiao
# ------------------------------------------------------------------

def test_regioes_cobrem_as_27_ufs_sem_repetir():
    todas = [uf for ufs in REGIOES.values() for uf in ufs]
    assert len(todas) == 27
    assert set(todas) == UFS


@pytest.mark.parametrize('uf, regiao', [
    ('SP', 'Sudeste'), ('rj', 'Sudeste'), ('ES', 'Sudeste'), ('MG', 'Sudeste'),
    ('PR', 'Sul'), ('RS', 'Sul'), ('SC', 'Sul'),
    ('DF', 'Centro-Oeste'), ('GO', 'Centro-Oeste'), ('MT', 'Centro-Oeste'), ('MS', 'Centro-Oeste'),
    ('BA', 'Nordeste'), ('PE', 'Nordeste'), ('MA', 'Nordeste'),
    ('AM', 'Norte'), ('PA', 'Norte'), ('TO', 'Norte'),
    ('XX', None), (None, None), ('', None),
])
def test_regiao_da_uf(uf, regiao):
    assert regiao_da_uf(uf) == regiao


@pytest.mark.parametrize('entrada, esperado', [
    ('Sudeste', 'Sudeste'), ('sudeste', 'Sudeste'), (' SUL ', 'Sul'),
    ('centro-oeste', 'Centro-Oeste'), ('Centro Oeste', 'Centro-Oeste'),
    ('Nordeste', 'Nordeste'), ('norte', 'Norte'),
    ('Sudoeste', None), ('', None), (None, None),
])
def test_normalizar_regiao(entrada, esperado):
    assert normalizar_regiao(entrada) == esperado


@pytest.fixture
def store_regioes(store):
    store.registrar_verificacao([
        _oferta('sp', cidade='Campinas', uf='SP'),
        _oferta('rj', cidade='Niterói', uf='RJ'),
        _oferta('pr', cidade='Curitiba', uf='PR'),
        _oferta('go', cidade='Goiânia', uf='GO'),
        _oferta('ba', cidade='Salvador', uf='BA'),
        _oferta('sem', localizacao='Descricao sem cidade'),
    ])
    return store


def test_listagem_traz_regiao(store_regioes):
    itens = {i['titulo']: i for i in store_regioes.listar_anuncios()['items']}
    assert itens['sp']['regiao'] == 'Sudeste'
    assert itens['go']['regiao'] == 'Centro-Oeste'
    assert itens['sem']['regiao'] is None


def test_filtro_por_regiao(store_regioes):
    titulos = lambda **f: sorted(i['titulo'] for i in store_regioes.listar_anuncios(**f)['items'])
    assert titulos(regiao='Sudeste') == ['rj', 'sp']
    assert titulos(regiao='sul') == ['pr']
    assert titulos(regiao='centro-oeste') == ['go']
    assert titulos(regiao='Norte') == []


def test_filtro_por_estado_e_combinado_com_regiao(store_regioes):
    titulos = lambda **f: sorted(i['titulo'] for i in store_regioes.listar_anuncios(**f)['items'])
    assert titulos(uf='rj') == ['rj']
    assert titulos(uf='RJ', regiao='Sudeste') == ['rj']
    assert titulos(uf='RJ', regiao='Sul') == []     # combinacao sem resultado


@pytest.mark.parametrize('filtro', [{'uf': 'XX'}, {'uf': 'Sao Paulo'}, {'regiao': 'Sudoeste'}])
def test_filtro_invalido_e_erro(store_regioes, filtro):
    with pytest.raises(ValueError):
        store_regioes.listar_anuncios(**filtro)


def test_ordenacao_por_regiao_vazios_no_fim(store_regioes):
    def ordem(direcao):
        return [(i['regiao'], i['uf']) for i in
                store_regioes.listar_anuncios(sort='regiao', direction=direcao)['items']]
    assert ordem('asc') == [('Centro-Oeste', 'GO'), ('Nordeste', 'BA'), ('Sudeste', 'RJ'),
                            ('Sudeste', 'SP'), ('Sul', 'PR'), (None, None)]
    assert ordem('desc') == [('Sul', 'PR'), ('Sudeste', 'RJ'), ('Sudeste', 'SP'),
                             ('Nordeste', 'BA'), ('Centro-Oeste', 'GO'), (None, None)]


def test_novidade_traz_regiao(store):
    store.registrar_verificacao([_oferta('a')])
    res = store.registrar_verificacao([_oferta('b', uf='PE', cidade='Recife')])
    [nov] = store.ofertas_da_verificacao(res['verificacao_id'])
    assert nov['regiao'] == 'Nordeste'


def test_filtro_varios_estados(store_regioes):
    titulos = lambda **f: sorted(i['titulo'] for i in store_regioes.listar_anuncios(**f)['items'])
    assert titulos(uf='SP,RJ') == ['rj', 'sp']
    assert titulos(uf=['sp', 'ba']) == ['ba', 'sp']
    assert titulos(uf=' SP , , PR ') == ['pr', 'sp']     # espacos e vazios ignorados
    assert titulos(uf='SP,SP') == ['sp']                 # repetido nao duplica


def test_filtro_varias_regioes(store_regioes):
    titulos = lambda **f: sorted(i['titulo'] for i in store_regioes.listar_anuncios(**f)['items'])
    assert titulos(regiao='Sul,Sudeste') == ['pr', 'rj', 'sp']
    assert titulos(regiao=['nordeste', 'centro-oeste']) == ['ba', 'go']


def test_filtro_lista_com_valor_invalido_e_erro(store_regioes):
    with pytest.raises(ValueError, match='XX'):
        store_regioes.listar_anuncios(uf='SP,XX')
    with pytest.raises(ValueError, match='Sudoeste'):
        store_regioes.listar_anuncios(regiao='Sul,Sudoeste')


def test_filtro_lista_vazia_nao_filtra(store_regioes):
    total = store_regioes.listar_anuncios()['total']
    assert store_regioes.listar_anuncios(uf='')['total'] == total
    assert store_regioes.listar_anuncios(uf=',')['total'] == total
    assert store_regioes.listar_anuncios(regiao=[])['total'] == total
