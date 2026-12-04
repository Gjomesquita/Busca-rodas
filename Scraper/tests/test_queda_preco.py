"""Queda de preco por Monitoramento (B-029, D3/D8).

Design: docs/DESENHO_DEDUP_OFERTA.md (secao 7; lote 6).
- base = ultimo preco visto PELO Monitoramento (presenca.ultimo_preco);
- qualquer queda dispara; alta, entrada, 1a execucao, preco ausente e
  reaparicao nao disparam;
- push separado por execucao, respeitando `notificar`.
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from notification_service import NotificationService  # noqa: E402
from offer_store import OfferStore  # noqa: E402
from scheduler import MonitoramentoScheduler  # noqa: E402


def _oferta(nome, preco):
    return {'titulo': nome, 'link': f'https://x.com/{nome}', 'preco': preco, 'site': 'olx',
            'localizacao': 'Bauru, Centro', 'uf': 'SP'}


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


@pytest.fixture
def m1(store):
    mid = store.listar_monitoramentos()[0]['id']
    store.registrar_verificacao([_oferta('povoa', 1)], monitoramento_id=mid)   # 1a execucao
    return mid


def _quedas(res):
    return [(q['titulo'], q['preco_anterior'], q['preco']) for q in res['quedas_preco']]


# ------------------------------------------------------------------
# Deteccao na gravacao
# ------------------------------------------------------------------

def test_queda_notifica_o_monitoramento_que_viu(store, m1):
    store.registrar_verificacao([_oferta('a', 100000)], monitoramento_id=m1)
    res = store.registrar_verificacao([_oferta('a', 90000)], monitoramento_id=m1)
    assert _quedas(res) == [('a', 100000.0, 90000.0)]
    assert res['novidades'] == []
    q = res['quedas_preco'][0]
    assert q['link'] == 'https://x.com/a' and q['anuncio_id'] and q['localizacao'] == 'Bauru, Centro'


def test_queda_em_m2_na_propria_execucao(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m2)       # entrada em M2
    r1 = store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m1)
    r2 = store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m2)
    r3 = store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m2)
    assert _quedas(r1) == [('a', 100.0, 90.0)]
    assert _quedas(r2) == [('a', 100.0, 90.0)]    # M2 tem a sua (estado global ja era 90)
    assert _quedas(r3) == []                      # uma vez so por queda


def test_alta_nao_notifica(store, m1):
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    assert _quedas(store.registrar_verificacao([_oferta('a', 110)], monitoramento_id=m1)) == []
    assert _quedas(store.registrar_verificacao([_oferta('a', 105)], monitoramento_id=m1)) == \
        [('a', 110.0, 105.0)]                     # base passa a ser o preco mais alto visto


def test_entrada_e_primeira_execucao_nao_sao_queda(store):
    mid = store.listar_monitoramentos()[0]['id']
    r0 = store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=mid)  # 1a do sistema
    assert r0['quedas_preco'] == []
    m2 = store.criar_monitoramento('SUV novo', '1h')
    r1 = store.registrar_verificacao([_oferta('a', 80)], monitoramento_id=m2)    # entrada em M2
    assert r1['quedas_preco'] == []
    assert [n['titulo'] for n in r1['novidades']] == ['a']


def test_reaparecido_tem_precedencia_sobre_queda(store, m1):
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    anuncio = store.listar_anuncios(monitoramento_id=m1, q='x.com/a')['items'][0]['id']
    store.alternar_exclusao(anuncio, True, monitoramento_id=m1)

    res = store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m1)

    assert [r['titulo'] for r in res['reaparecidos']] == ['a']
    assert res['quedas_preco'] == []


def test_preco_ausente_nao_notifica_nem_zera_base(store, m1):
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    assert _quedas(store.registrar_verificacao([_oferta('a', None)], monitoramento_id=m1)) == []
    assert _quedas(store.registrar_verificacao([_oferta('a', 90)], monitoramento_id=m1)) == \
        [('a', 100.0, 90.0)]


def test_centavos_de_arredondamento_nao_sao_queda(store, m1):
    store.registrar_verificacao([_oferta('a', 45000)], monitoramento_id=m1)
    assert _quedas(store.registrar_verificacao([_oferta('a', 44999.996)], monitoramento_id=m1)) == []


def test_link_repetido_na_mesma_verificacao_uma_queda(store, m1):
    store.registrar_verificacao([_oferta('a', 100)], monitoramento_id=m1)
    res = store.registrar_verificacao([_oferta('a', 90), _oferta('a', 90)], monitoramento_id=m1)
    assert _quedas(res) == [('a', 100.0, 90.0)]


# ------------------------------------------------------------------
# Push (scheduler + servico)
# ------------------------------------------------------------------

class _FakeScraper:
    def __init__(self, ofertas):
        self.ofertas = ofertas

    async def scrape_site(self, fonte, params):
        return [dict(o) for o in self.ofertas]


class _FakeNotificador:
    def __init__(self):
        self.enviados = []

    def send_new_offers_notification(self, offers, **kw):
        self.enviados.append({'offers': offers, **kw})


def _executar(store, mid, ofertas, notificador):
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    s = MonitoramentoScheduler(store=store, scraper=_FakeScraper(ofertas), sites=['olx'],
                               notificador=notificador,
                               scheduler=AsyncIOScheduler(timezone='America/Sao_Paulo'))
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(s.executar_monitoramento(mid))
    finally:
        asyncio.set_event_loop(None)
        loop.close()


def test_push_de_queda_separado_por_monitoramento(store):
    mid = store.criar_monitoramento('Vans', '30m', [{'modelo': 'Sprinter'}])
    notif = _FakeNotificador()
    _executar(store, mid, [_oferta('a', 100), _oferta('b', 200)], notif)   # 1a: povoa
    _executar(store, mid, [_oferta('a', 90), _oferta('b', 200), _oferta('c', 50)], notif)

    tipos = {e.get('tipo', 'novidade'): e for e in notif.enviados}
    assert set(tipos) == {'novidade', 'queda_preco'}                       # dois pushes
    queda = tipos['queda_preco']
    assert [(o['titulo'], o['preco_anterior'], o['preco']) for o in queda['offers']] == \
        [('a', 100.0, 90.0)]
    assert (queda['monitoramento_id'], queda['titulo_monitoramento']) == (mid, 'Vans')
    assert [o['titulo'] for o in tipos['novidade']['offers']] == ['c']


def test_queda_respeita_toggle_notificar(store):
    mid = store.criar_monitoramento('Vans', '30m', [{'modelo': 'Sprinter'}], notificar=False)
    notif = _FakeNotificador()
    _executar(store, mid, [_oferta('a', 100)], notif)
    _executar(store, mid, [_oferta('a', 90)], notif)
    assert notif.enviados == []


def test_push_queda_copy_e_deep_link(monkeypatch):
    servico = NotificationService.__new__(NotificationService)   # sem ler subscriptions.json
    enviados = []
    monkeypatch.setattr(servico, 'send_notification',
                        lambda title, body, data=None: enviados.append((title, body, data)))
    quedas = [
        {'anuncio_id': 1, 'titulo': 'Sprinter 415', 'preco_anterior': 100000.0, 'preco': 90000.0},
        {'anuncio_id': 2, 'titulo': 'Daily 35S14', 'preco_anterior': 80000.0, 'preco': 79500.5},
    ]

    servico.send_new_offers_notification(quedas, tipo='queda_preco',
                                         titulo_monitoramento='Vans', monitoramento_id=7)

    [(titulo, corpo, data)] = enviados
    assert titulo == "📉 2 queda(s) de preço em 'Vans'!"
    assert corpo.split('\n') == ['• Sprinter 415 - R$ 100.000,00 → R$ 90.000,00',
                                 '• Daily 35S14 - R$ 80.000,00 → R$ 79.500,50']
    assert data['type'] == 'price_drop'
    assert data['url'] == '/?tab=monitoramentos&monitoramento=7'
    assert data['monitoramento_id'] == 7 and data['count'] == 2
