"""Regressoes da revisao do PR de deduplicacao (push de novidades e backup).

- push de novidades: preco None derrubava o push inteiro da execucao
  (TypeError em `price > 0`, docs/DESENHO_DEDUP_OFERTA.md, risco 6);
- VACUUM INTO: caminho com aspas simples quebrava o boot.
"""
import os
import sqlite3
import sys

import pytest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, RAIZ)

import db  # noqa: E402
from notification_service import NotificationService  # noqa: E402


def _servico_sem_envio(monkeypatch):
    svc = object.__new__(NotificationService)
    enviados = []
    monkeypatch.setattr(svc, 'send_notification',
                        lambda title, body, data: enviados.append((title, body, data)),
                        raising=False)
    return svc, enviados


def test_novidade_sem_preco_nao_derruba_o_push(monkeypatch):
    svc, enviados = _servico_sem_envio(monkeypatch)
    ofertas = [
        {'titulo': 'Sem preco', 'preco': None, 'link': 'https://x.com/1'},
        {'titulo': 'Com preco', 'preco': 52000.0, 'link': 'https://x.com/2'},
    ]
    svc.send_new_offers_notification(ofertas, titulo_monitoramento='Van', monitoramento_id=7)
    assert len(enviados) == 1
    _, corpo, _ = enviados[0]
    assert '• Sem preco - Preço não informado' in corpo
    assert '• Com preco - R$ 52.000,00' in corpo


def test_vacuum_into_aceita_caminho_com_aspas(tmp_path):
    pasta = tmp_path / "d'ir com aspas"
    pasta.mkdir()
    origem = str(pasta / 'origem.db')
    conn = sqlite3.connect(origem)
    conn.execute('CREATE TABLE t (x INTEGER)')
    conn.execute('INSERT INTO t VALUES (42)')
    conn.commit()
    conn.close()

    destino = str(pasta / 'copia.db')
    db._vacuum_into(origem, destino)

    copia = sqlite3.connect(destino)
    try:
        assert copia.execute('SELECT x FROM t').fetchone()[0] == 42
    finally:
        copia.close()
