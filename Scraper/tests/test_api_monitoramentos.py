"""Testes da Fase 3 dos Monitoramentos — API (desenho docs/DESENHO_MONITORAMENTOS.md §5).

Endpoints de Monitoramentos (CRUD/estado/ofertas/novidades/vista/favorito/
exclusao) + POST /scrape como Busca Avulsa sem gravar nada (B-025).

TestClient hermetico: store/scheduler/scraper/notificador injetados —
sem rede e sem tocar o banco real (o import de api.py aponta SQLITE_PATH
para um diretorio descartavel, so para satisfazer os singletons de modulo).
"""
import atexit
import os
import shutil
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# api.py instancia OfferStore()/get_monitoramento_scheduler() no import:
# aponta SQLITE_PATH para um canto descartavel ANTES do import.
_TMP_IMPORT = tempfile.mkdtemp(prefix='api-fase3-import-')
os.environ['SQLITE_PATH'] = os.path.join(_TMP_IMPORT, 'import.db')
atexit.register(shutil.rmtree, _TMP_IMPORT, True)

from apscheduler.schedulers.asyncio import AsyncIOScheduler  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import db  # noqa: E402
from offer_store import OfferStore  # noqa: E402
from scheduler import MonitoramentoScheduler, TZ,  \
    _trigger_de_frequencia  # noqa: E402


def _oferta(titulo='Fiesta 1.6', link=None, preco=45000.0, site='olx',
            localizacao='Vila Velha, ES', **extra):
    d = {
        'titulo': titulo,
        'link': link or f'https://olx.com.br/x/{str(titulo).replace(" ", "-")}',
        'preco': preco,
        'site': site,
        'localizacao': localizacao,
    }
    d.update(extra)
    return d


def _param(modelo, marca='x'):
    return {'marca': marca, 'modelo': modelo, 'ano_min': 2000, 'ano_max': 2015,
            'preco_min': 1000, 'preco_max': 90000, 'localizacao': 'SP'}


class FakeScraper:
    """Scraper sem rede: registra as chamadas e devolve ofertas fixas."""

    def __init__(self, ofertas=None):
        self.ofertas = ofertas if ofertas is not None else []
        self.chamadas = []

    async def scrape_site(self, fonte, params):
        self.chamadas.append((fonte, [dict(p) for p in params]))
        return [dict(o, site=fonte) for o in self.ofertas]


class FakeNotificador:
    def __init__(self):
        self.pushes = []

    def send_new_offers_notification(self, *args, **kwargs):
        self.pushes.append((args, kwargs))


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    """App com store/scheduler proprios (seed vazio) e scraper falso."""
    db_path = str(tmp_path / 'api.db')
    seed = tmp_path / 'seed.json'
    seed.write_text('[]', encoding='utf-8')
    db.init_db(db_path, seed_config_path=str(seed))
    store = OfferStore(db_path)
    # O seed do banco novo SEMPRE cria 1 monitoramento (Q10) — config vazia
    # so significa 0 parametros. Remove-o para os testes serem deterministas.
    for mon in store.listar_monitoramentos():
        store.deletar_monitoramento(mon['id'])
    scraper = FakeScraper(ofertas=[_oferta()])
    notificador = FakeNotificador()
    sched = MonitoramentoScheduler(
        store=store, scraper=scraper, sites=['olx'],
        notificador=notificador,
        scheduler=AsyncIOScheduler(timezone=TZ))
    monkeypatch.setattr(api, 'offer_store', store)
    monkeypatch.setattr(api, 'monitoramento_scheduler', sched)
    monkeypatch.setattr(api, 'AdaptiveScraper', lambda: scraper)
    with TestClient(api.app) as c:
        yield c, store, sched, scraper, notificador


# ------------------------------------------------------------------
# GET /monitoramentos — painel (B-016/B-024)
# ------------------------------------------------------------------

def test_lista_apos_seed_removido(cliente):
    c, *_ = cliente
    r = c.get('/monitoramentos')
    assert r.status_code == 200
    assert r.json() == {'monitoramentos': [], 'total': 0}


def test_seed_do_banco_novo_vai_pro_painel(cliente):
    """O monitoramento semeado (Q10) nasce Ativo e restaurado com proxima exec."""
    c, store, sched, *_ = cliente
    mon = store.criar_monitoramento('Do seed', '30m')
    sched.agendar(store.obter_monitoramento(mon))
    item = c.get('/monitoramentos').json()['monitoramentos'][0]
    assert item['id'] == mon
    assert item['estado'] == 'ativo'
    assert item['n_parametros'] == 0
    assert item['n_ofertas'] == 0 and item['n_novidades'] == 0
    assert item['proxima_execucao']


def test_painel_b024_composicao(cliente):
    c, store, *_ = cliente
    m1 = store.criar_monitoramento('M1', '30m', [_param('Sprinter')])
    # 1a execucao so povoa (B-002); a 2a traz a novidade
    store.registrar_verificacao([_oferta('Base', 'https://olx/x/0')],
                                origem='teste', monitoramento_id=m1)
    store.registrar_verificacao([_oferta('Nova', 'https://olx/x/1')],
                                origem='teste', monitoramento_id=m1)
    item = c.get('/monitoramentos').json()['monitoramentos'][0]
    assert item['id'] == m1
    assert item['n_ofertas'] == 2
    assert item['n_novidades'] == 1
    assert item['n_parametros'] == 1
    assert item['n_verificacoes'] == 2
    # criado direto pelo store (sem POST) — job so existe se agendado;
    # o campo compoe o painel de todo modo
    assert 'proxima_execucao' in item


# ------------------------------------------------------------------
# POST /monitoramentos — B-016
# ------------------------------------------------------------------

def test_criar_b016_nasce_ativo_e_agenda(cliente):
    c, store, sched, *_ = cliente
    r = c.post('/monitoramentos', json={
        'titulo': 'Vans', 'frequencia': '30m',
        'parametros': [_param('Sprinter'), _param('Daily')],
        'notificar': False,
    })
    assert r.status_code == 200, r.text
    dados = r.json()
    assert dados['estado'] == 'ativo'
    assert dados['n_parametros'] == 2
    assert dados['notificar'] is False
    assert dados['job_id'] == f"monitoramento-{dados['id']}"
    assert [j.id for j in sched.jobs()] == [dados['job_id']]


def test_criar_diario_com_hora_b017(cliente):
    c, store, sched, *_ = cliente
    r = c.post('/monitoramentos', json={
        'titulo': 'Diario', 'frequencia': 'diario', 'hora_diario': '07:30'})
    assert r.status_code == 200, r.text
    job = sched.scheduler.get_job(f"monitoramento-{r.json()['id']}")
    assert str(job.trigger) == str(_trigger_de_frequencia('diario', '07:30'))


def test_criar_validacoes_400(cliente):
    c, *_ = cliente
    assert c.post('/monitoramentos', json={'frequencia': '30m'}).status_code == 400
    assert c.post('/monitoramentos', json={'titulo': 'x',
                                           'frequencia': 'semana'}).status_code == 400
    assert c.post('/monitoramentos', json={'titulo': 'x',
                                           'frequencia': 'diario'}).status_code == 400
    assert c.post('/monitoramentos', json={'titulo': 'x', 'frequencia': '30m',
                                           'notificar': 'sim'}).status_code == 400
    assert c.post('/monitoramentos', json={'titulo': 'x', 'frequencia': '30m',
                                           'parametros': 'x'}).status_code == 400


# ------------------------------------------------------------------
# GET /monitoramentos/{id}
# ------------------------------------------------------------------

def test_obter_com_parametros(cliente):
    c, store, *_ = cliente
    mid = store.criar_monitoramento('Solo', '1h', [_param('Sprinter')])
    r = c.get(f'/monitoramentos/{mid}')
    assert r.status_code == 200
    dados = r.json()
    assert [p['modelo'] for p in dados['parametros']] == ['Sprinter']
    assert 'n_ofertas' in dados and 'proxima_execucao' in dados
    assert c.get('/monitoramentos/999').status_code == 404


# ------------------------------------------------------------------
# PATCH /monitoramentos/{id} — B-017
# ------------------------------------------------------------------

def test_patch_b017_edita_e_reagenda(cliente):
    c, store, sched, *_ = cliente
    mid = store.criar_monitoramento('Solo', '30m', [_param('Sprinter')])
    sched.agendar(store.obter_monitoramento(mid))

    r = c.patch(f'/monitoramentos/{mid}',
                json={'titulo': 'Solo 2', 'frequencia': '2h'})
    assert r.status_code == 200, r.text
    assert r.json()['titulo'] == 'Solo 2'
    job = sched.scheduler.get_job(f'monitoramento-{mid}')
    assert str(job.trigger) == str(_trigger_de_frequencia('2h'))

    r2 = c.patch(f'/monitoramentos/{mid}', json={'parametros': [_param('Daily')]})
    assert r2.status_code == 200
    assert r2.json()['n_parametros'] == 1

    assert c.patch('/monitoramentos/999', json={'titulo': 'x'}).status_code == 404
    assert c.patch(f'/monitoramentos/{mid}', json={}).status_code == 400
    assert c.patch(f'/monitoramentos/{mid}',
                   json={'titulo': 123}).status_code == 400


# ------------------------------------------------------------------
# POST /monitoramentos/{id}/estado — B-022
# ------------------------------------------------------------------

def test_estado_b022_pausa_e_retoma_job(cliente):
    c, store, sched, *_ = cliente
    mid = store.criar_monitoramento('Solo', '30m', [_param('Sprinter')])
    sched.agendar(store.obter_monitoramento(mid))

    r = c.post(f'/monitoramentos/{mid}/estado', json={'estado': 'pausado'})
    assert r.status_code == 200 and r.json()['estado'] == 'pausado'
    assert sched.jobs() == []  # pausado nao agenda

    assert c.post(f'/monitoramentos/{mid}/estado',
                  json={'estado': 'ativo'}).status_code == 200
    assert [j.id for j in sched.jobs()] == [f'monitoramento-{mid}']

    assert c.post(f'/monitoramentos/{mid}/estado',
                  json={'estado': 'xpto'}).status_code == 400
    assert c.post('/monitoramentos/999/estado',
                  json={'estado': 'ativo'}).status_code == 404


# ------------------------------------------------------------------
# DELETE /monitoramentos/{id} — B-023
# ------------------------------------------------------------------

def test_delete_b023_remove_registro_e_job(cliente):
    c, store, sched, *_ = cliente
    mid = store.criar_monitoramento('Solo', '30m', [_param('Sprinter')])
    sched.agendar(store.obter_monitoramento(mid))

    assert c.delete(f'/monitoramentos/{mid}').json()['status'] == 'deletado'
    assert c.get(f'/monitoramentos/{mid}').status_code == 404
    assert sched.jobs() == []
    assert c.delete(f'/monitoramentos/{mid}').status_code == 404


# ------------------------------------------------------------------
# GET /monitoramentos/{id}/ofertas — B-020
# ------------------------------------------------------------------

def test_ofertas_escopo_b020(cliente):
    c, store, *_ = cliente
    m1 = store.criar_monitoramento('M1', '30m')
    m2 = store.criar_monitoramento('M2', '30m')
    store.registrar_verificacao([_oferta('Fiesta', 'https://olx/x/1')],
                                origem='teste', monitoramento_id=m1)

    r = c.get(f'/monitoramentos/{m1}/ofertas')
    assert r.status_code == 200
    assert r.json()['total'] == 1
    assert c.get(f'/monitoramentos/{m2}/ofertas').json()['total'] == 0

    # filtros valem dentro do escopo
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'preco_min': 50000}).json()['total'] == 0
    # contrato identico ao da /ofertas global
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'sort': 'x'}).status_code == 400
    assert c.get('/monitoramentos/999/ofertas').status_code == 404


# ------------------------------------------------------------------
# GET novidades / POST vista-todas — B-010/B-011 no escopo
# ------------------------------------------------------------------

def test_novidades_e_vista_escopo(cliente):
    c, store, *_ = cliente
    m1 = store.criar_monitoramento('M1', '30m')
    m2 = store.criar_monitoramento('M2', '30m')
    store.registrar_verificacao([_oferta('Base', 'https://olx/x/0')],
                                origem='teste', monitoramento_id=m1)
    store.registrar_verificacao([_oferta('Nova M1', 'https://olx/x/1')],
                                origem='teste', monitoramento_id=m1)
    store.registrar_verificacao([_oferta('Nova M2', 'https://olx/x/2')],
                                origem='teste', monitoramento_id=m2)

    n1 = c.get(f'/monitoramentos/{m1}/novidades').json()
    assert n1['total'] == 1 and n1['items'][0]['titulo'] == 'Nova M1'
    assert c.get(f'/monitoramentos/{m2}/novidades').json()['total'] == 1

    # vista-todas NO ESCOPO: marca so as verificacoes do m1
    assert c.post(f'/monitoramentos/{m1}/vista-todas').json()['marcadas'] == 1
    assert c.get(f'/monitoramentos/{m1}/novidades').json()['total'] == 0
    assert c.get(f'/monitoramentos/{m2}/novidades').json()['total'] == 1

    assert c.get('/monitoramentos/999/novidades').status_code == 404
    assert c.post('/monitoramentos/999/vista-todas').status_code == 404


# ------------------------------------------------------------------
# POST favorito|exclusao — B-021 (Q8a: mesmo anuncio, listas independentes)
# ------------------------------------------------------------------

def test_favorito_exclusao_escopados_b021(cliente):
    c, store, *_ = cliente
    m1 = store.criar_monitoramento('M1', '30m')
    m2 = store.criar_monitoramento('M2', '30m')
    # 1a execucao povoa; mesmo link via m1 e m2 -> anuncio nas DUAS listas
    store.registrar_verificacao([_oferta('Fiesta', 'https://olx/x/1')],
                                origem='teste', monitoramento_id=m1)
    aid = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']
    store.registrar_verificacao([_oferta('Fiesta', 'https://olx/x/1')],
                                origem='teste', monitoramento_id=m2)

    # favorito escopado so vale na lista do dono
    assert c.post(f'/monitoramentos/{m1}/favorito',
                  json={'anuncio_id': aid, 'favorito': True}).status_code == 200
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'favorito': 'true'}).json()['total'] == 1
    assert c.get(f'/monitoramentos/{m2}/ofertas',
                 params={'favorito': 'true'}).json()['total'] == 0

    # exclusao escopada esconde so no dono; Restaurar escopado mostra
    assert c.post(f'/monitoramentos/{m1}/exclusao',
                  json={'anuncio_id': aid, 'excluido': True}).status_code == 200
    assert c.get(f'/monitoramentos/{m1}/ofertas').json()['total'] == 0
    assert c.get(f'/monitoramentos/{m2}/ofertas').json()['total'] == 1
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'excluido': 'true'}).json()['total'] == 1

    # validacoes
    assert c.post(f'/monitoramentos/{m1}/favorito',
                  json={'anuncio_id': aid}).status_code == 400
    assert c.post(f'/monitoramentos/{m1}/favorito',
                  json={'anuncio_id': aid, 'favorito': 'sim'}).status_code == 400
    assert c.post(f'/monitoramentos/{m1}/favorito',
                  json={'anuncio_id': 999, 'favorito': True}).status_code == 404
    assert c.post('/monitoramentos/999/favorito',
                  json={'anuncio_id': aid, 'favorito': True}).status_code == 404


# ------------------------------------------------------------------
# POST /scrape — Busca Avulsa (B-025): NAO grava nada
# ------------------------------------------------------------------

def test_scrape_b025_nao_grava_nada(cliente):
    c, store, sched, scraper, notificador = cliente
    scraper.ofertas = [_oferta('Avulsa', 'https://olx/x/avulsa', site='')]
    r = c.post('/scrape', json={'parametros': [_param('Sprinter')],
                                'fontes': ['olx']})
    assert r.status_code == 200, r.text
    dados = r.json()
    assert isinstance(dados, list) and len(dados) == 1
    assert dados[0]['titulo'] == 'Avulsa'
    # rodou com os parametros digitados na hora, so na fonte pedida
    assert scraper.chamadas == [('olx', [_param('Sprinter')])]
    # NAO grava: sem verificacao/oferta no banco, sem push
    assert store.listar_verificacoes() == []
    assert notificador.pushes == []
    assert sched.jobs() == []  # scheduler intocado


def test_scrape_sem_corpo_usa_parametros_salvos(cliente):
    c, store, _, scraper, _ = cliente
    r = c.post('/scrape')
    assert r.status_code == 200, r.text
    assert len(scraper.chamadas) >= 1
    assert all('modelo' in p for _, params in scraper.chamadas for p in params)
    # retrocompat NAO reinstaurou a gravacao (B-025)
    assert store.listar_verificacoes() == []


def test_scrape_validacoes(cliente):
    c, *_ = cliente
    assert c.post('/scrape', json={}).status_code == 200  # {} = fallback retrocompat
    assert c.post('/scrape', json={'fontes': ['olx']}).status_code == 400
    assert c.post('/scrape', json={'parametros': []}).status_code == 400
    assert c.post('/scrape',
                  json={'parametros': [{'modelo': ''}]}).status_code == 400
    assert c.post('/scrape',
                  json={'parametros': [{'modelo': 'x', 'preco_min': 'mil'}],
                        'fontes': ['olx']}).status_code == 400
    assert c.post('/scrape',
                  json={'parametros': [_param('Sprinter')],
                        'fontes': ['site-inexistente']}).status_code == 400


def test_scrape_concorrencia_409(cliente, monkeypatch):
    c, *_ = cliente
    monkeypatch.setattr(api, 'is_scraping', True)
    r = c.post('/scrape', json={'parametros': [_param('Sprinter')],
                                'fontes': ['olx']})
    assert r.status_code == 409


def test_push_deep_link_aponta_para_lista_do_monitoramento():
    """B-018 (Fase 4): url do push abre a lista do Monitoramento dono."""
    from notification_service import NotificationService

    svc = NotificationService.__new__(NotificationService)
    enviados = []
    svc.send_notification = lambda titulo, corpo, data: enviados.append((titulo, data))
    oferta = [{'titulo': 'Sprinter', 'preco': 50000.0}]

    svc.send_new_offers_notification(oferta, verificacao_id=7,
                                     titulo_monitoramento='Vans', monitoramento_id=3)
    svc.send_new_offers_notification(oferta, verificacao_id=8, tipo='reaparecido',
                                     titulo_monitoramento='Vans', monitoramento_id=3)

    assert enviados[0][1]['url'] == '/?tab=monitoramentos&monitoramento=3'
    assert enviados[1][1]['url'] == '/?tab=monitoramentos&monitoramento=3&excluidos=1'



def test_ofertas_filtro_uf_e_regiao_pela_api(cliente):
    c, store, *_ = cliente
    m1 = store.criar_monitoramento('M1', '30m')
    store.registrar_verificacao([
        dict(_oferta('Sprinter SP', 'https://olx/x/1'), uf='SP', cidade='Campinas'),
        dict(_oferta('Sprinter PR', 'https://olx/x/2'), uf='PR', cidade='Curitiba'),
    ], origem='teste', monitoramento_id=m1)

    r = c.get(f'/monitoramentos/{m1}/ofertas', params={'regiao': 'Sudeste'})
    assert r.status_code == 200
    assert [i['titulo'] for i in r.json()['items']] == ['Sprinter SP']
    assert r.json()['items'][0]['regiao'] == 'Sudeste'
    assert c.get(f'/monitoramentos/{m1}/ofertas', params={'uf': 'pr'}).json()['total'] == 1
    assert c.get('/ofertas', params={'regiao': 'Sul'}).json()['total'] == 1
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'sort': 'regiao', 'dir': 'asc'}).status_code == 200
    # valores invalidos: 400 com mensagem, nao lista vazia silenciosa
    r = c.get(f'/monitoramentos/{m1}/ofertas', params={'regiao': 'Sudoeste'})
    assert r.status_code == 400 and 'regiao invalida' in r.json()['detail']
    assert c.get(f'/monitoramentos/{m1}/ofertas', params={'uf': 'XX'}).status_code == 400
    # varios valores separados por virgula (filtro de checkboxes do front)
    assert c.get(f'/monitoramentos/{m1}/ofertas', params={'uf': 'SP,PR'}).json()['total'] == 2
    assert c.get(f'/monitoramentos/{m1}/ofertas',
                 params={'regiao': 'Sul,Sudeste'}).json()['total'] == 2
