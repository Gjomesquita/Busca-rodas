"""Regressoes da extracao de cards e do push de novidades.

- card sem preco (ou com preco nao numerico) nao derruba os demais cards
  da pagina (antes: TypeError em _organize_results -> [] para o modelo);
- fallback_strategies do pattern funciona (metodo antes inexistente);
- oferta sem preco nao derruba o push (antes: None > 0 -> TypeError).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from engines.adaptive_scraper import AdaptiveScraper
from notification_service import NotificationService

PATTERN = {
    'base_url': 'https://exemplo.com',
    'selectors': {
        'container': 'div.card',
        'title': 'h2',
        'price': 'span.preco',
        'link': 'a',
    },
}


def _card(titulo, href, preco_html=''):
    return (f'<div class="card"><a href="{href}"><h2>{titulo}</h2></a>'
            f'{preco_html}</div>')


def _organizar(html, pattern=PATTERN):
    return AdaptiveScraper()._organize_results(html, pattern, 'exemplo', 'Sprinter')


def test_card_sem_preco_nao_derruba_a_pagina():
    html = (_card('Van A', '/a', '<span class="preco">R$ 129.900</span>')
            + _card('Van B', '/b')
            + _card('Van C', '/c', '<span class="preco">Consulte</span>'))

    ofertas = _organizar(html)

    assert [o['titulo'] for o in ofertas] == ['Van A', 'Van B', 'Van C']
    assert [o['preco'] for o in ofertas] == [129900.0, None, None]
    assert all(o['site'] == 'exemplo' and o['modelo'] == 'Sprinter' for o in ofertas)
    assert ofertas[0]['link'] == 'https://exemplo.com/a'


def test_preco_com_centavos():
    html = _card('Van A', '/a', '<span class="preco">R$ 129.900,50</span>')
    assert _organizar(html)[0]['preco'] == 129900.0


def test_fallback_strategies_do_pattern():
    pattern = {
        **PATTERN,
        'selectors': {**PATTERN['selectors'], 'price': 'span.inexistente'},
        'fallback_strategies': {
            'price': [{'selector': 'span.vazio'}, {'selector': 'em.valor'}],
        },
    }
    html = _card('Van A', '/a', '<span class="vazio"></span><em class="valor">R$ 80.000</em>')

    assert _organizar(html, pattern)[0]['preco'] == 80000.0


def test_push_com_oferta_sem_preco():
    servico = NotificationService.__new__(NotificationService)
    enviados = []
    servico.send_notification = lambda title, body, data=None: enviados.append(body)

    servico.send_new_offers_notification([
        {'titulo': 'Van A', 'preco': None},
        {'titulo': 'Van B', 'preco': 129900.0},
        {'titulo': None},
    ], verificacao_id=1)

    assert len(enviados) == 1
    linhas = enviados[0].split('\n')
    assert linhas == [
        '• Van A - Preço não informado',
        '• Van B - R$ 129.900,00',
        '• N/A - Preço não informado',
    ]
