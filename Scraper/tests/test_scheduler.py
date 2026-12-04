"""Testes da Fase 2 — scheduler multi-monitoramento (docs/DESENHO_MONITORAMENTOS.md).

B-019 (jobs independentes / verificacao propria), B-027 (lock por Fonte),
B-022 (so Ativo executa), B-026 (falha registrada, sem push), B-018 (push
por monitoramento com titulo), B-017 (trigger dos presets + diario+hora).
Todos os testes usam fakes — sem rede, sem APScheduler real de fundo.
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from offer_store import OfferStore
from scheduler import FonteLocks, _trigger_de_frequencia, MonitoramentoScheduler


def _oferta(titulo='Fiesta 1.6', link=None, preco=45000.0, site='olx'):
    return {
        'titulo': titulo,
        'link': link or f'https://olx.com.br/x/{titulo.replace(" ", "-")}',
        'preco': preco,
        'site': site,
        'localizacao': 'Vila Velha, ES',
    }


def _param(modelo, marca='x'):
    return {'marca': marca, 'modelo': modelo, 'ano_min': 2000, 'ano_max': 2015,
            'preco_min': 1000, 'preco_max': 90000, 'localizacao': 'SP'}


class FakeScraper:
    """Scrape por fonte: 'olx' devolve oferta; 'falha' levanta."""

    def __init__(self, falhas=()):
        self.falhas = set(falhas)
        self.chamadas = []

    async def scrape_site(self, fonte, params):
        self.chamadas.append(fonte)
        if fonte in self.falhas:
            raise RuntimeError(f'anti-bot em {fonte}')
        return [_oferta('Fiesta 1.6', f'https://olx.com.br/x/{fonte}')]


class FakeNotificador:
    def __init__(self):
        self.enviados = []

    def send_new_offers_notification(self, offers, **kw):
        self.enviados.append({'offers': offers, **kw})


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


# ------------------------------------------------------------------
# B-017 — trigger dos presets
# ------------------------------------------------------------------

def test_trigger_presets():
    from apscheduler.triggers.cron import CronTrigger
    for preset in ('30m', '1h', '2h', '6h', '12h'):
        t = _trigger_de_frequencia(preset)
        assert isinstance(t, CronTrigger)
    # diario exige hora e valida
    t = _trigger_de_frequencia('diario', '09:30')
    assert isinstance(t, CronTrigger)
    with pytest.raises(ValueError):
        _trigger_de_frequencia('diario', None)
    with pytest.raises(ValueError):
        _trigger_de_frequencia('diario', '25:00')
    with pytest.raises(ValueError):
        _trigger_de_frequencia('7x')
    # cron avancado tem prioridade
    tc = _trigger_de_frequencia('30m', cron='15 3 * * *')
    assert isinstance(tc, CronTrigger)


# ------------------------------------------------------------------
# B-027 — lock por Fonte
# ------------------------------------------------------------------

def test_lock_por_fonte_serializa_e_isola():
    locks = FonteLocks()
    l1 = locks.get('olx')
    assert l1 is locks.get('olx')          # mesma fonte -> mesmo lock
    assert locks.get('webmotors') is not l1  # fonte diferente -> lock proprio

    ordem = []

    async def trava(fonte, nome):
        async with locks.get(fonte):
            await asyncio.sleep(0.01)
            ordem.append(f'{nome}-in')

    async def roda():
        # duas tarefas na mesma fonte: serializadas
        await asyncio.gather(trava('olx', 'a'), trava('olx', 'b'))
        # fontes distintas: paralelas (nao ha lock compartilhado)
        await asyncio.gather(trava('olx', 'c'), trava('webmotors', 'd'))

    asyncio.run(roda())
    assert ordem[0].endswith('-in') and ordem[1].endswith('-in')
    assert set(ordem[:2]) == {'a-in', 'b-in'}


# ------------------------------------------------------------------
# B-022 — agendar/respeitar estados
# ------------------------------------------------------------------

def test_agendar_so_ativo(store):
    s = MonitoramentoScheduler(store=store, scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    m2 = store.criar_monitoramento('M2', '1h', [_param('Gol')])
    store.alternar_estado_monitoramento(m2, 'pausado')

    assert s.agendar(store.obter_monitoramento(m1)) == f'monitoramento-{m1}'
    assert s.agendar(store.obter_monitoramento(m2)) is None    # pausado nao agenda


def test_restaurar_reconcilia_estados(store):
    s = MonitoramentoScheduler(store=store, scheduler=_scheduler_falso())
    a = store.criar_monitoramento('Ativo', '30m', [_param('Sprinter')])
    p = store.criar_monitoramento('Pausado', '1h', [_param('Gol')])
    store.alternar_estado_monitoramento(p, 'pausado')
    # seed (Ativo) + 'Ativo' = 2 jobs; o Pausado nao entra (reconciliado)
    assert s.restaurar() == 2


def _scheduler_falso():
    """AsyncIOScheduler real sem start() — agendar() funciona com add_job."""
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    sched = AsyncIOScheduler(timezone='America/Sao_Paulo')
    return sched


# ------------------------------------------------------------------
# B-019 — execucao grava verificacao propria e isola falhas
# ------------------------------------------------------------------

def _executar(scheduler, mid):
    """asyncio.run com APScheduler dentro exige o loop que o scheduler ve."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(scheduler.executar_monitoramento(mid))
    finally:
        asyncio.set_event_loop(None)
        loop.close()


def test_execucao_grava_verificacao_propria(store):
    fake = FakeScraper()
    s = MonitoramentoScheduler(store=store, scraper=fake, sites=['olx'],
                               notificador=FakeNotificador(),
                               scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    _executar(s, m1)

    verificacoes = store.listar_verificacoes(limit=10)
    assert len(verificacoes) == 1
    assert store.obter_monitoramento(m1)['ultima_execucao'] is not None
    assert store.listar_anuncios(monitoramento_id=m1)['total'] == 1


def test_falha_de_uma_fonte_nao_bloqueia_outra(store):
    fake = FakeScraper(falhas={'webmotors'})
    s = MonitoramentoScheduler(store=store, scraper=fake, sites=['olx', 'webmotors'],
                               notificador=FakeNotificador(),
                               scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    _executar(s, m1)

    # execucao parcial: a oferta da fonte ok foi persistida
    assert store.listar_anuncios(monitoramento_id=m1)['total'] == 1
    mon = store.obter_monitoramento(m1)
    assert mon['ultima_execucao'] is not None
    # ...e a fonte que falhou fica visivel (mais recente que a execucao ok)
    assert 'parcial' in mon['ultima_falha'] and 'webmotors' in mon['ultima_falha']
    assert mon['ultima_falha'].split(' ')[0] >= mon['ultima_execucao']


def test_falha_total_registra_ultima_falha_sem_verificacao(store):
    fake = FakeScraper(falhas={'olx'})
    s = MonitoramentoScheduler(store=store, scraper=fake, sites=['olx'],
                               notificador=FakeNotificador(),
                               scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    _executar(s, m1)

    mon = store.obter_monitoramento(m1)
    assert mon['ultima_falha'] is not None
    assert mon['ultima_execucao'] is None
    assert store.listar_verificacoes(limit=10) == []


# ------------------------------------------------------------------
# B-018 — push por monitoramento com titulo, respeitando notificar
# ------------------------------------------------------------------

def test_push_com_titulo_e_respeita_toggle(store):
    notif = FakeNotificador()
    s = MonitoramentoScheduler(store=store, scraper=FakeScraper(), sites=['olx'],
                               notificador=notif, scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    _executar(s, m1)   # 1a execucao do sistema: povoa (B-002), sem push
    _executar(s, m1)   # 2a: novidade de m1 (mesmo link revisto? nao — dedup por link
                       # e por anuncio; 2a execucao nao tem novidade nova)
    # push sai quando ha novidade: simular link novo na 2a execucao
    class FakeScraper2(FakeScraper):
        async def scrape_site(self, fonte, params):
            return [_oferta('Fiesta NOVO', f'https://olx.com.br/novo/{len(self.chamadas)}')]
    s2 = MonitoramentoScheduler(store=store, scraper=FakeScraper2(), sites=['olx'],
                                notificador=notif, scheduler=_scheduler_falso())
    _executar(s2, m1)
    assert len(notif.enviados) == 1
    assert notif.enviados[0]['titulo_monitoramento'] == 'M1'
    assert notif.enviados[0]['monitoramento_id'] == m1
    assert notif.enviados[0]['offers'][0]['titulo'] == 'Fiesta NOVO'

    # notificar=False -> sem push
    notif2 = FakeNotificador()
    s2 = MonitoramentoScheduler(store=store, scraper=FakeScraper(), sites=['olx'],
                                notificador=notif2, scheduler=_scheduler_falso())
    m2 = store.criar_monitoramento('M2', '30m', [_param('Gol')], notificar=False)
    _executar(s2, m2)
    assert notif2.enviados == []


def test_paused_nao_executa_no_disparo(store):
    """B-022 no disparo: pausado entre agendamento e tick nao roda."""
    fake = FakeScraper()
    s = MonitoramentoScheduler(store=store, scraper=fake, sites=['olx'],
                               notificador=FakeNotificador(),
                               scheduler=_scheduler_falso())
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    store.alternar_estado_monitoramento(m1, 'pausado')
    _executar(s, m1)
    assert fake.chamadas == []          # scraper nem foi chamado
    assert store.listar_verificacoes(limit=10) == []
