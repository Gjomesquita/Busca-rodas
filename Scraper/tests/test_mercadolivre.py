"""Mercado Livre — URLs de busca e deteccao de bloqueio (docs/ESTUDO_MERCADO_LIVRE.md).

Sem rede: `requests.get` do motor e substituido por um fake.
"""
import asyncio
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from engines import adaptive_scraper as motor
from engines.adaptive_scraper import AdaptiveScraper, FonteBloqueadaError, FontePausadaError
from fonte_estado import EstadoFontes
from engines.pattern_manager import PatternManager

ML = 'https://lista.mercadolivre.com.br/veiculos'


def _sprinter(**extra):
    p = {'marca': 'mercedes-benz', 'modelo': 'Sprinter', 'ano_min': 2005,
         'ano_max': 2015, 'preco_min': 10000, 'preco_max': 80000,
         'localizacao': 'São Paulo'}
    p.update(extra)
    return p


# ------------------------------------------------------------------
# URLs
# ------------------------------------------------------------------

def test_ml_gera_uma_url_por_categoria_com_ano_e_preco():
    urls = PatternManager().build_search_urls('mercadolivre', _sprinter())
    assert urls == [
        f'{ML}/carros-caminhonetes/mercedes-benz/sprinter_YearRange_2005-2015_PriceRange_10000-80000_NoIndex_True',
        f'{ML}/caminhoes/mercedes-benz/sprinter_YearRange_2005-2015_PriceRange_10000-80000_NoIndex_True',
    ]


def test_ml_precos_reais_do_banco_sem_ponto_zero():
    # monitoramento_parametro.preco_* e REAL: chega 10000.0
    url = PatternManager().build_search_url(
        'mercadolivre', _sprinter(preco_min=10000.0, preco_max=80000.0))
    assert '_PriceRange_10000-80000_' in url


def test_ml_segmentos_opcionais_somem_ou_abrem_com_zero():
    pm = PatternManager()
    sem_ano = pm.build_search_url('mercadolivre', _sprinter(ano_min=None, ano_max=None))
    assert '_YearRange_' not in sem_ano

    so_teto = pm.build_search_url('mercadolivre', _sprinter(ano_min=None, preco_min=None))
    assert '_YearRange_0-2015_PriceRange_0-80000_' in so_teto

    sem_preco = pm.build_search_url('mercadolivre', {'modelo': 'Daily'})
    assert sem_preco == f'{ML}/carros-caminhonetes/daily_NoIndex_True'


def test_ml_marca_e_modelo_viram_slug():
    url = PatternManager().build_search_url(
        'mercadolivre', {'marca': 'Mercedes Benz', 'modelo': 'Sprinter 415',
                         'preco_max': 80000})
    assert url == (f'{ML}/carros-caminhonetes/mercedes-benz/sprinter-415'
                   f'_PriceRange_0-80000_NoIndex_True')


def test_olx_inalterada_exceto_normalizacao_numerica():
    url = PatternManager().build_search_url(
        'olx', _sprinter(preco_min=10000.0, preco_max=80000.0))
    assert url == ('https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/'
                   'mercedes-benz/sprinter?ps=10000&pe=80000&rs=2005&re=2015')


# ------------------------------------------------------------------
# Bloqueio + multiplas URLs
# ------------------------------------------------------------------

CARD = ('<li class="ui-search-layout__item"><div class="ui-search-result__wrapper">'
        '<a class="poly-component__title" href="{link}">{titulo}</a>'
        '<span class="andes-money-amount__fraction">{preco}</span></div></li>')

DESAFIO = ('<html><head><title>Daily | Mercado Livre</title>'
           '<script src="https://www.google.com/recaptcha/enterprise.js"></script></head>'
           '<body>This page requires JavaScript to work.</body></html>')


def _pagina(*cards):
    return '<html><body><ol>' + ''.join(CARD.format(**c) for c in cards) + '</ol></body></html>'


@pytest.fixture
def fake_http(monkeypatch, tmp_path):
    """Roteia requests.get por trecho da URL; delay zerado; debug no tmp."""
    rotas = {}
    chamadas = []
    cookies_vistos = []

    def get(url, impersonate=None, cookies=None):
        chamadas.append(url)
        cookies_vistos.append(cookies)
        for trecho, (html, final) in rotas.items():
            if trecho in url:
                return SimpleNamespace(status_code=200, text=html, url=final or url)
        return SimpleNamespace(status_code=200, text=_pagina(), url=url)

    async def sem_delay(_):
        return None

    monkeypatch.setattr(motor.requests, 'get', get)
    monkeypatch.setattr(motor.asyncio, 'sleep', sem_delay)
    monkeypatch.chdir(tmp_path)
    # Sessao e estado isolados do disco real: por padrao ha sessao salva (em
    # t=1000) e nenhum episodio de bloqueio; alertas ficam registrados.
    sessao = {'cookies': {'ssid': 'x'}, 'salva_ts': 1000.0}
    monkeypatch.setitem(motor._SESSOES, 'ml', lambda: sessao['cookies'])
    monkeypatch.setitem(motor._SESSAO_SALVA_TS, 'ml', lambda: sessao['salva_ts'])
    relogio = {'t': 5000.0}
    estados = EstadoFontes(str(tmp_path / 'estado.json'), relogio=lambda: relogio['t'])
    monkeypatch.setattr(motor, 'ESTADOS_FONTES', estados)
    alertas = []
    monkeypatch.setattr(motor, '_alerta_padrao',
                        lambda tipo, rotulo, motivo=None, horas=None: alertas.append((tipo, rotulo, horas)))
    monkeypatch.setattr(motor.time, 'time', lambda: relogio['t'])
    return SimpleNamespace(rotas=rotas, chamadas=chamadas, cookies=cookies_vistos,
                           sessao=sessao, estados=estados, alertas=alertas, relogio=relogio)


def _scrape(params):
    return asyncio.run(AdaptiveScraper().scrape_site('mercadolivre', params))


def test_desafio_com_http_200_vira_erro_da_fonte(fake_http):
    fake_http.rotas['carros-caminhonetes'] = (DESAFIO, None)
    with pytest.raises(FonteBloqueadaError, match='verificacao'):
        _scrape([_sprinter()])


def test_redirect_para_account_verification_vira_erro(fake_http):
    fake_http.rotas['carros-caminhonetes'] = (
        '<html><body>Para continuar, acesse sua conta</body></html>',
        'https://www.mercadolivre.com.br/gz/account-verification?go=x')
    with pytest.raises(FonteBloqueadaError, match='account-verification'):
        _scrape([_sprinter()])


def test_listagem_vazia_legitima_nao_e_bloqueio(fake_http):
    assert _scrape([_sprinter()]) == []
    assert len(fake_http.chamadas) == 2  # as duas categorias


def test_junta_categorias_e_deduplica_por_link(fake_http):
    a = {'link': 'https://carro.mercadolivre.com.br/MLB-1', 'titulo': 'Sprinter A', 'preco': '50.000'}
    b = {'link': 'https://carro.mercadolivre.com.br/MLB-2', 'titulo': 'Sprinter B', 'preco': '60.000'}
    fake_http.rotas['carros-caminhonetes'] = (_pagina(a, b), None)
    fake_http.rotas['caminhoes'] = (_pagina(b), None)

    ofertas = _scrape([_sprinter()])

    assert [o['link'] for o in ofertas] == [a['link'], b['link']]
    assert {o['preco'] for o in ofertas} == {50000.0, 60000.0}
    assert sorted(os.listdir('debug')) == [
        'mercadolivre_sprinter_1_debug.html', 'mercadolivre_sprinter_debug.html']


# ------------------------------------------------------------------
# Sessao logada + JSON embutido (polycards)
# ------------------------------------------------------------------

def _polycard(id_, titulo, preco, local, attrs=('2010', '300.000 Km'), foto='111-MLB1_012026'):
    return {'id': 'POLYCARD', 'state': 'VISIBLE', 'polycard': {
        'metadata': {'id': id_, 'url': f'carro.mercadolivre.com.br/{id_}-x-_JM'},
        'pictures': {'pictures': [{'id': foto}]},
        'components': [
            {'type': 'headline', 'id': 'headline', 'headline': {'text': 'Placa verificada'}},
            {'type': 'title', 'id': 'title', 'title': {'text': titulo}},
            {'type': 'price', 'id': 'price',
             'price': {'current_price': {'value': preco, 'currency': 'BRL'}}},
            {'type': 'attributes_list', 'id': 'attributes_list',
             'attributes_list': {'texts': list(attrs)}},
            {'type': 'location', 'id': 'location', 'location': {'text': local}},
        ]}}


def _pagina_stream(*polycards):
    """Pagina logada: sem cards HTML, anuncios no stream `_n.ctx.s["nr"].q("...")`."""
    import json as _json
    payload = '0:' + _json.dumps({'optimizedResponse': {'results': list(polycards)}},
                                    separators=(',', ':'))   # compacto, como o ML manda
    return ('<html><body><script>_n.ctx.r={"flags":{"stream":true}}</script>'
            '<script>_n.ctx.s["nr"].q(' + _json.dumps(payload) + ')</script></body></html>')


def test_extrai_ofertas_do_json_embutido():
    from engines.ml_polycard import extrair_polycards
    html = _pagina_stream(
        _polycard('MLB1', 'Mercedes-Benz Sprinter Van 2010', 62000, 'Santos - São Paulo'),
        _polycard('MLB2', 'Iveco Daily 4x2 2002', 69999, 'Formosa - Goiás',
                  attrs=('2002', '330.000 Km')),
        _polycard('MLB1', 'duplicado', 1, 'x'),
        {'id': 'POLYCARD', 'state': 'HIDDEN',
         'polycard': {'metadata': {'url': 'x/MLB9'}, 'components': []}},
    )
    ofertas = extrair_polycards(html)
    assert [o['link'] for o in ofertas] == [
        'https://carro.mercadolivre.com.br/MLB1-x-_JM',
        'https://carro.mercadolivre.com.br/MLB2-x-_JM']
    o = ofertas[0]
    assert o['titulo'] == 'Mercedes-Benz Sprinter Van 2010'
    assert o['preco'] == 62000.0
    assert o['localizacao'] == 'Santos - São Paulo'
    assert o['detalhes'] == {'ano': '2010', 'km': '300.000 Km'}
    assert o['imagem'] == 'https://http2.mlstatic.com/D_NQ_NP_111-MLB1_012026-F.webp'


def test_sem_stream_devolve_vazio():
    from engines.ml_polycard import extrair_polycards
    assert extrair_polycards('<html><body>nada</body></html>') == []
    assert extrair_polycards('<script>_n.ctx.s["nr"].q("lixo sem json")</script>') == []


def test_scraper_logado_le_json_embutido_e_envia_cookies(fake_http, monkeypatch):
    monkeypatch.setitem(motor._SESSOES, 'ml', lambda: {'orguserid': '1', 'ssid': 'abc'})
    fake_http.rotas['carros-caminhonetes'] = (_pagina_stream(
        _polycard('MLB1', 'Mercedes-Benz Sprinter Van 2010', 62000, 'Santos - São Paulo'),
        _polycard('MLB2', 'Sprinter caro', 250000, 'Santos - São Paulo')), None)

    ofertas = _scrape([_sprinter()])

    assert [o['link'].split('/')[-1][:4] for o in ofertas] == ['MLB1']   # MLB2 fora da faixa
    assert ofertas[0]['site'] == 'mercadolivre' and ofertas[0]['modelo'] == 'Sprinter'
    assert all(c == {'orguserid': '1', 'ssid': 'abc'} for c in fake_http.cookies)


def test_sem_sessao_fonte_fica_pausada_sem_requisicao_e_sem_push(fake_http):
    fake_http.sessao['cookies'] = {}
    with pytest.raises(FontePausadaError, match='ml_sessao.py login'):
        _scrape([_sprinter()])
    assert fake_http.chamadas == [] and fake_http.alertas == []   # nunca configurada: sem push


def test_desafio_com_sessao_abre_episodio_avisa_uma_vez_e_pausa(fake_http):
    fake_http.rotas['carros-caminhonetes'] = (DESAFIO, None)
    with pytest.raises(FonteBloqueadaError, match='ml_sessao.py login'):
        _scrape([_sprinter()])
    assert fake_http.alertas == [('expirada', 'Mercado Livre', None)]
    assert fake_http.estados.bloqueada('mercadolivre')
    chamadas = len(fake_http.chamadas)

    # proximas execucoes: pausada, sem tocar o site e sem novo aviso
    for _ in range(3):
        with pytest.raises(FontePausadaError, match='sessao expirada'):
            _scrape([_sprinter()])
    assert len(fake_http.chamadas) == chamadas
    assert fake_http.alertas == [('expirada', 'Mercado Livre', None)]


def test_carregar_cookies_filtra_dominio_e_expirados(tmp_path):
    import time
    from ml_sessao import carregar_cookies, salvar_sessao, status_sessao
    caminho = str(tmp_path / 's.json')
    assert carregar_cookies(caminho) == {} and status_sessao(caminho)['existe'] is False
    agora = time.time()
    salvar_sessao([
        {'name': 'ssid', 'value': 'ok', 'domain': '.mercadolivre.com.br', 'expires': agora + 3600},
        {'name': 'sessao', 'value': 's', 'domain': 'www.mercadolivre.com.br', 'expires': -1},
        {'name': 'velho', 'value': 'x', 'domain': '.mercadolivre.com.br', 'expires': agora - 10},
        {'name': 'outro', 'value': 'y', 'domain': '.google.com', 'expires': agora + 3600},
    ], caminho)
    assert carregar_cookies(caminho) == {'ssid': 'ok', 'sessao': 's'}
    assert status_sessao(caminho)['cookies'] == 2
    with open(caminho, 'w') as f:
        f.write('{quebrado')
    assert carregar_cookies(caminho) == {}
