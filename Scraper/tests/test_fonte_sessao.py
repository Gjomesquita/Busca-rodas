"""Aviso e pausa de Fonte com sessao expirada (docs/ESTUDO_MERCADO_LIVRE.md).

Episodio de bloqueio: aviso unico, pausa das tentativas, um lembrete depois
de N horas, retomada ao salvar sessao nova — e o estado que o app consulta.
Sem rede; relogio e disco injetados.
"""
import asyncio
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from engines import adaptive_scraper as motor
from engines.adaptive_scraper import FonteBloqueadaError, FontePausadaError
from fonte_estado import EstadoFontes, situacao_fonte
from notification_service import NotificationService
from tests.test_mercadolivre import (DESAFIO, _pagina, _pagina_stream, _polycard,  # noqa: F401
                                     _scrape, _sprinter, fake_http)

H = 3600.0


# ------------------------------------------------------------------
# EstadoFontes
# ------------------------------------------------------------------

@pytest.fixture
def estados(tmp_path):
    relogio = {'t': 10_000.0}
    e = EstadoFontes(str(tmp_path / 'e.json'), relogio=lambda: relogio['t'])
    e.relogio = relogio
    return e


def test_episodio_abre_uma_vez_e_persiste(estados, tmp_path):
    assert estados.registrar_bloqueio('ml', 'desafio') is True
    assert estados.registrar_bloqueio('ml', 'desafio de novo') is False   # mesmo episodio
    assert estados.bloqueada('ml')
    # persistido: outra instancia (reinicio) enxerga o episodio
    assert EstadoFontes(str(tmp_path / 'e.json')).bloqueada('ml')
    estados.limpar('ml')
    assert not estados.bloqueada('ml')
    assert estados.registrar_bloqueio('ml', 'outro') is True              # episodio novo


def test_lembrete_uma_vez_por_intervalo(estados):
    assert estados.deve_lembrar('ml', 6) is False                         # sem episodio
    estados.registrar_bloqueio('ml', 'x')
    estados.relogio['t'] += 5 * H
    assert estados.deve_lembrar('ml', 6) is False                         # cedo
    estados.relogio['t'] += 1.1 * H
    assert estados.deve_lembrar('ml', 6) is True                          # 6 h depois
    assert estados.deve_lembrar('ml', 6) is False                         # ja lembrou
    estados.relogio['t'] += 6.1 * H
    assert estados.deve_lembrar('ml', 6) is True                          # proximo intervalo


def test_renovada_so_com_sessao_salva_depois_do_bloqueio(estados):
    estados.registrar_bloqueio('ml', 'x')                                  # desde_ts = 10_000
    assert estados.renovada('ml', 9_000.0) is False
    assert estados.renovada('ml', None) is False
    assert estados.renovada('ml', 10_500.0) is True
    assert estados.renovada('outra', 10_500.0) is False


# ------------------------------------------------------------------
# Motor: lembrete, retomada, novo episodio
# ------------------------------------------------------------------

def _bloquear(fake_http):
    fake_http.rotas['carros-caminhonetes'] = (DESAFIO, None)
    with pytest.raises(FonteBloqueadaError):
        _scrape([_sprinter()])


def test_pausada_reenvia_um_lembrete_depois_de_6h(fake_http):
    _bloquear(fake_http)
    assert [a[0] for a in fake_http.alertas] == ['expirada']

    fake_http.relogio['t'] += 3 * H
    with pytest.raises(FontePausadaError):
        _scrape([_sprinter()])
    assert [a[0] for a in fake_http.alertas] == ['expirada']              # cedo demais

    fake_http.relogio['t'] += 3.5 * H
    with pytest.raises(FontePausadaError):
        _scrape([_sprinter()])
    with pytest.raises(FontePausadaError):
        _scrape([_sprinter()])
    tipos = [a[0] for a in fake_http.alertas]
    assert tipos == ['expirada', 'lembrete']                               # um so
    assert fake_http.alertas[1][2] == pytest.approx(6.5, abs=0.01)        # horas sem renovar


def test_sessao_renovada_retoma_e_coleta(fake_http):
    _bloquear(fake_http)
    # login manual no PC: sessao salva DEPOIS do bloqueio (t=5000)
    fake_http.sessao['salva_ts'] = 6_000.0
    fake_http.rotas['carros-caminhonetes'] = (_pagina_stream(
        _polycard('MLB1', 'Mercedes-Benz Sprinter Van 2010', 62000, 'Santos - São Paulo')), None)

    ofertas = _scrape([_sprinter()])

    assert [o['titulo'] for o in ofertas] == ['Mercedes-Benz Sprinter Van 2010']
    assert not fake_http.estados.bloqueada('mercadolivre')
    assert [a[0] for a in fake_http.alertas] == ['expirada']              # sem aviso novo


def test_sessao_renovada_mas_ainda_barrada_abre_novo_episodio_e_avisa(fake_http):
    _bloquear(fake_http)
    fake_http.sessao['salva_ts'] = 6_000.0                                 # renovou, mas o ML barra
    with pytest.raises(FonteBloqueadaError):
        _scrape([_sprinter()])
    assert [a[0] for a in fake_http.alertas] == ['expirada', 'expirada']
    assert fake_http.estados.bloqueada('mercadolivre')


def test_fonte_sem_session_no_padrao_nunca_pausa(fake_http, monkeypatch):
    """OLX & cia nao tem `session`: bloqueio la nao abre episodio nem pausa."""
    pm = motor.PatternManager()
    olx = pm.get_site_pattern('olx')
    assert 'session' not in olx
    assert fake_http.estados.bloqueada('olx') is False


# ------------------------------------------------------------------
# situacao_fonte (o que o app consulta)
# ------------------------------------------------------------------

PATTERN = {'label': 'Mercado Livre', 'renew_hint': 'python ml_sessao.py login'}


def _sessao(ts=1_000.0, cookies=25, existe=True):
    return {'existe': existe, 'cookies': cookies, 'salvo_em_ts': ts}


def test_situacao_ativa_ausente_expirada_renovada(estados):
    agora = 1_000.0 + 3 * 86400
    ativa = situacao_fonte('ml', PATTERN, _sessao(), estados, agora)
    assert ativa['estado'] == 'ativa' and ativa['pausada'] is False
    assert ativa['sessao_idade_dias'] == 3.0 and ativa['rotulo'] == 'Mercado Livre'
    assert ativa['como_renovar'] == 'python ml_sessao.py login'

    ausente = situacao_fonte('ml', PATTERN, _sessao(existe=False), estados, agora)
    assert ausente['estado'] == 'ausente' and ausente['pausada'] is True
    assert situacao_fonte('ml', PATTERN, _sessao(cookies=0), estados, agora)['estado'] == 'ausente'

    estados.registrar_bloqueio('ml', 'desafio')                            # desde_ts = 10_000
    expirada = situacao_fonte('ml', PATTERN, _sessao(ts=1_000.0), estados, agora)
    assert expirada['estado'] == 'expirada' and expirada['pausada'] is True
    assert expirada['motivo'] == 'desafio' and expirada['bloqueada_desde_ts'] == 10_000.0

    renovada = situacao_fonte('ml', PATTERN, _sessao(ts=20_000.0), estados, agora)
    assert renovada['estado'] == 'renovada' and renovada['pausada'] is False


def test_endpoint_fontes_estado(tmp_path, monkeypatch):
    os.environ.setdefault('SQLITE_PATH', os.path.join(tempfile.mkdtemp(), 'x.db'))
    from fastapi.testclient import TestClient
    import api
    import fonte_estado
    monkeypatch.setitem(api._STATUS_SESSAO, 'ml', lambda: _sessao(ts=1_000.0))
    monkeypatch.setattr(fonte_estado, 'ESTADOS_FONTES',
                        EstadoFontes(str(tmp_path / 'e.json')))
    monkeypatch.setattr(api, 'situacao_fonte',
                        lambda n, p, s: situacao_fonte(n, p, s, fonte_estado.ESTADOS_FONTES))
    corpo = TestClient(api.app).get('/fontes/estado').json()
    assert [f['fonte'] for f in corpo['fontes']] == ['mercadolivre']      # so quem tem session
    assert corpo['fontes'][0]['estado'] == 'ativa'


# ------------------------------------------------------------------
# Push do sistema
# ------------------------------------------------------------------

@pytest.fixture
def push(monkeypatch):
    enviados = []
    svc = NotificationService.__new__(NotificationService)
    svc.subscriptions = []
    monkeypatch.setattr(svc, 'send_notification',
                        lambda title, body, data=None: enviados.append((title, body, data)) or {})
    svc.enviados = enviados
    return svc


def test_push_expirada_tem_tag_propria_e_url(push):
    push.send_fonte_alert('expirada', 'Mercado Livre', 'desafio')
    title, body, data = push.enviados[0]
    assert title == '⚠️ Sessão do Mercado Livre expirou'
    assert 'python ml_sessao.py login' in body
    assert data['tag'] == 'sessao-mercado-livre'                          # nao colide com 'new-offers'
    assert data['renotify'] is False and data['type'] == 'fonte_sessao'


def test_push_lembrete_renotifica_na_mesma_tag(push):
    push.send_fonte_alert('lembrete', 'Mercado Livre', None, 6.4)
    title, _, data = push.enviados[0]
    assert 'ainda pausado' in title and 'há 6 h' in title
    assert data['tag'] == 'sessao-mercado-livre' and data['renotify'] is True
