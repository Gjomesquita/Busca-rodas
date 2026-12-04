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
from engines.adaptive_scraper import AdaptiveScraper, FonteBloqueadaError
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

    def get(url, impersonate=None):
        chamadas.append(url)
        for trecho, (html, final) in rotas.items():
            if trecho in url:
                return SimpleNamespace(status_code=200, text=html, url=final or url)
        return SimpleNamespace(status_code=200, text=_pagina(), url=url)

    async def sem_delay(_):
        return None

    monkeypatch.setattr(motor.requests, 'get', get)
    monkeypatch.setattr(motor.asyncio, 'sleep', sem_delay)
    monkeypatch.chdir(tmp_path)
    return SimpleNamespace(rotas=rotas, chamadas=chamadas)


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
