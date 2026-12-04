"""Testes da agenda humanizada: jitter + janela diurna globais nos presets.

Sem rede e sem scheduler real de fundo: so triggers do APScheduler, com
datetimes fixos (nada depende do relogio real).
"""
import logging
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from apscheduler.triggers.combining import OrTrigger
from apscheduler.triggers.cron import CronTrigger

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import scheduler as sch  # noqa: E402
from scheduler import TZ, _trigger_de_frequencia  # noqa: E402

SP = ZoneInfo(TZ)


@pytest.fixture(autouse=True)
def _env_limpo(monkeypatch):
    monkeypatch.delenv('SCRAPER_JITTER_SEGUNDOS', raising=False)
    monkeypatch.delenv('SCRAPER_JANELA_DIURNA', raising=False)


def _dt(h, m=0, dia=10):
    return datetime(2026, 3, dia, h, m, tzinfo=SP)


def _disparos(trigger, a_partir_de, n):
    """n proximos disparos (jitter desligado nos testes que usam isto)."""
    out, ref = [], a_partir_de
    for _ in range(n):
        t = trigger.get_next_fire_time(None, ref)
        out.append(t)
        ref = t + timedelta(seconds=1)
    return out


def _horarios(trigger, n, a_partir_de=None):
    return [(t.day, t.hour, t.minute)
            for t in _disparos(trigger, a_partir_de or _dt(0), n)]


@pytest.fixture
def sem_jitter(monkeypatch):
    monkeypatch.setenv('SCRAPER_JITTER_SEGUNDOS', '0')


# ------------------------------------------------------------------
# Semantica dos presets ancorada na janela 07:00-23:00 (padrao)
# ------------------------------------------------------------------

def test_30m_na_janela(sem_jitter):
    t = _trigger_de_frequencia('30m')
    horas = [(h, m) for _, h, m in _horarios(t, 32)[:32]]
    dia1 = [x for x in _horarios(t, 32) if x[0] == 10]
    assert len(dia1) == 32
    assert dia1[0] == (10, 7, 0)
    assert dia1[-1] == (10, 22, 30)          # ultimo antes do fim (23:00)
    assert all(m in (0, 30) for _, _, m in dia1)
    assert horas[0] == (7, 0)


def test_30m_apos_fim_vai_para_o_dia_seguinte(sem_jitter):
    t = _trigger_de_frequencia('30m')
    prox = t.get_next_fire_time(None, _dt(22, 45))
    assert (prox.day, prox.hour, prox.minute) == (11, 7, 0)
    # antes do inicio -> 07:00 do mesmo dia
    prox = t.get_next_fire_time(None, _dt(3, 10))
    assert (prox.day, prox.hour, prox.minute) == (10, 7, 0)


def test_1h_na_janela(sem_jitter):
    h = [x for x in _horarios(_trigger_de_frequencia('1h'), 17) if x[0] == 10]
    assert [x[1] for x in h] == list(range(7, 23))
    assert all(x[2] == 0 for x in h)
    prox = _trigger_de_frequencia('1h').get_next_fire_time(
        None, _dt(22, 0, 10) + timedelta(seconds=1))
    assert (prox.day, prox.hour) == (11, 7)


def test_2h_na_janela(sem_jitter):
    h = [x[1] for x in _horarios(_trigger_de_frequencia('2h'), 8) if x[0] == 10]
    assert h == [7, 9, 11, 13, 15, 17, 19, 21]
    prox = _trigger_de_frequencia('2h').get_next_fire_time(None, _dt(21, 0, 10)
                                                            + timedelta(seconds=1))
    assert (prox.day, prox.hour) == (11, 7)


def test_6h_na_janela(sem_jitter):
    h = [x[1] for x in _horarios(_trigger_de_frequencia('6h'), 3) if x[0] == 10]
    assert h == [7, 13, 19]


def test_12h_na_janela(sem_jitter):
    h = [x[1] for x in _horarios(_trigger_de_frequencia('12h'), 2) if x[0] == 10]
    assert h == [7, 19]


def test_janela_customizada_com_minuto(monkeypatch, sem_jitter):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', '08:15-12:00')
    t = _trigger_de_frequencia('1h')
    assert _horarios(t, 4) == [(10, 8, 15), (10, 9, 15), (10, 10, 15),
                               (10, 11, 15)]
    assert t.get_next_fire_time(None, _dt(11, 16)).day == 11


def test_janela_semiaberta_fim_nao_dispara(monkeypatch, sem_jitter):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', '07:00-09:00')
    # fim exato (09:00) nao dispara; inicio (07:00) dispara
    assert _horarios(_trigger_de_frequencia('1h'), 3) == [
        (10, 7, 0), (10, 8, 0), (11, 7, 0)]


def test_30m_janela_desalinhada_usa_or_trigger(monkeypatch, sem_jitter):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', '07:45-09:00')
    t = _trigger_de_frequencia('30m')
    assert isinstance(t, OrTrigger)
    assert _horarios(t, 4) == [(10, 7, 45), (10, 8, 15), (10, 8, 45),
                               (11, 7, 45)]


# ------------------------------------------------------------------
# Jitter
# ------------------------------------------------------------------

def test_jitter_presente_nos_presets_por_padrao():
    for preset in ('30m', '1h', '2h', '6h', '12h'):
        t = _trigger_de_frequencia(preset)
        assert t.jitter == 300, preset


def test_jitter_aplicado_ao_disparo():
    t = _trigger_de_frequencia('1h')
    base = _dt(8, 0)
    for _ in range(20):
        prox = t.get_next_fire_time(None, _dt(7, 30))
        assert base <= prox <= base + timedelta(seconds=300)


def test_jitter_ausente_em_diario_e_cron():
    assert _trigger_de_frequencia('diario', '09:30').jitter is None
    assert _trigger_de_frequencia('30m', cron='15 3 * * *').jitter is None


def test_diario_e_cron_ignoram_janela(monkeypatch):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', '07:00-23:00')
    d = _trigger_de_frequencia('diario', '03:30')
    assert d.get_next_fire_time(None, _dt(0)) == _dt(3, 30)
    c = _trigger_de_frequencia('30m', cron='15 3 * * *')
    assert c.get_next_fire_time(None, _dt(0)) == _dt(3, 15)


def test_jitter_env(monkeypatch):
    monkeypatch.setenv('SCRAPER_JITTER_SEGUNDOS', '42')
    assert sch._jitter_segundos() == 42
    assert _trigger_de_frequencia('1h').jitter == 42
    monkeypatch.setenv('SCRAPER_JITTER_SEGUNDOS', '0')
    assert sch._jitter_segundos() == 0
    assert _trigger_de_frequencia('1h').jitter is None
    assert _trigger_de_frequencia('30m').jitter is None


@pytest.mark.parametrize('valor', ['abc', '-5', '1.5'])
def test_jitter_invalido_usa_padrao_com_aviso(monkeypatch, caplog, valor):
    monkeypatch.setenv('SCRAPER_JITTER_SEGUNDOS', valor)
    with caplog.at_level(logging.WARNING, logger='scheduler'):
        assert sch._jitter_segundos() == 300
    assert 'SCRAPER_JITTER_SEGUNDOS' in caplog.text


# ------------------------------------------------------------------
# Parsing da janela
# ------------------------------------------------------------------

def test_janela_padrao():
    assert sch._janela_diurna() == (7 * 60, 23 * 60)


def test_janela_custom(monkeypatch):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', ' 08:30-20:00 ')
    assert sch._janela_diurna() == (8 * 60 + 30, 20 * 60)


@pytest.mark.parametrize('valor', ['off', 'OFF', '', '   '])
def test_janela_desligada(monkeypatch, caplog, valor):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', valor)
    with caplog.at_level(logging.WARNING, logger='scheduler'):
        assert sch._janela_diurna() is None
    assert caplog.text == ''           # desligar de proposito nao avisa


@pytest.mark.parametrize('valor', ['xx', '7-23', '07:00', '25:00-26:00',
                                   '07:00-07:00', '23:00-07:00', '07:60-23:00'])
def test_janela_invalida_desliga_com_aviso(monkeypatch, caplog, valor):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', valor)
    with caplog.at_level(logging.WARNING, logger='scheduler'):
        assert sch._janela_diurna() is None
    assert 'SCRAPER_JANELA_DIURNA' in caplog.text
    # app nao cai: trigger sai no comportamento antigo
    assert isinstance(_trigger_de_frequencia('1h'), CronTrigger)


# ------------------------------------------------------------------
# Janela desligada = comportamento antigo (relogio de parede, 24h)
# ------------------------------------------------------------------

def test_janela_off_comportamento_antigo(monkeypatch, sem_jitter):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', 'off')
    assert _horarios(_trigger_de_frequencia('30m'), 3, _dt(22, 45)) == [
        (10, 23, 0), (10, 23, 30), (11, 0, 0)]
    assert [x[1] for x in _horarios(_trigger_de_frequencia('6h'), 4)] == [
        0, 6, 12, 18]
    assert [x[1] for x in _horarios(_trigger_de_frequencia('2h'), 3)] == [0, 2, 4]
    assert [x[1] for x in _horarios(_trigger_de_frequencia('12h'), 2)] == [0, 12]
    assert _horarios(_trigger_de_frequencia('1h'), 2, _dt(23, 30)) == [
        (11, 0, 0), (11, 1, 0)]


def test_janela_off_mantem_jitter(monkeypatch):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', 'off')
    assert _trigger_de_frequencia('2h').jitter == 300


# ------------------------------------------------------------------
# agenda_info(): fonte dos rotulos de frequencia do front
# ------------------------------------------------------------------

def test_agenda_info_padrao():
    info = sch.agenda_info()
    assert info['janela'] == {'ativa': True, 'inicio': '07:00', 'fim': '23:00'}
    assert info['jitter_segundos'] == 300
    assert info['presets']['6h']['horarios'] == ['07:00', '13:00', '19:00']
    assert info['presets']['12h']['horarios'] == ['07:00', '19:00']
    assert info['presets']['2h']['horarios'][0] == '07:00'
    assert info['presets']['2h']['horarios'][-1] == '21:00'
    assert info['presets']['30m']['horarios'][-1] == '22:30'
    assert info['presets']['1h']['passo_minutos'] == 60


def test_agenda_info_acompanha_a_configuracao(monkeypatch):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', '08:30-20:00')
    monkeypatch.setenv('SCRAPER_JITTER_SEGUNDOS', '120')
    info = sch.agenda_info()
    assert info['janela'] == {'ativa': True, 'inicio': '08:30', 'fim': '20:00'}
    assert info['jitter_segundos'] == 120
    assert info['presets']['6h']['horarios'] == ['08:30', '14:30']
    assert info['presets']['30m']['horarios'][-1] == '19:30'


def test_agenda_info_janela_desligada(monkeypatch):
    monkeypatch.setenv('SCRAPER_JANELA_DIURNA', 'off')
    info = sch.agenda_info()
    assert info['janela'] == {'ativa': False, 'inicio': None, 'fim': None}
    assert all(p['horarios'] is None for p in info['presets'].values())


def test_endpoint_agenda_expoe_agenda_info():
    import tempfile
    os.environ.setdefault('SQLITE_PATH', os.path.join(tempfile.mkdtemp(), 'x.db'))
    from fastapi.testclient import TestClient
    import api
    r = TestClient(api.app).get('/agenda')
    assert r.status_code == 200
    assert r.json() == sch.agenda_info()
