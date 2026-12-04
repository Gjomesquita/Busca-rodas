"""Regressoes da revisao do PR de deduplicacao (push de novidades e backup).

- push de novidades: preco None derrubava o push inteiro da execucao
  (TypeError em `price > 0`, docs/DESENHO_DEDUP_OFERTA.md, risco 6);
- VACUUM INTO: caminho com aspas simples quebrava o boot;
- backup pre-v5: reaproveitado, nao acumula a cada boot que falha;
- payload do push: so os campos usados, titulo truncado.
"""
import json
import os
import sqlite3
import sys

import pytest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, RAIZ)

import migracao_v5  # noqa: E402
import sqlite_util  # noqa: E402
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
    sqlite_util.vacuum_into(origem, destino)

    copia = sqlite3.connect(destino)
    try:
        assert copia.execute('SELECT x FROM t').fetchone()[0] == 42
    finally:
        copia.close()


def test_backup_pre_v5_reusa_o_existente(tmp_path):
    origem = str(tmp_path / 'ofertas.db')
    conn = sqlite3.connect(origem)
    conn.execute('CREATE TABLE t (x INTEGER)')
    conn.execute('INSERT INTO t VALUES (1)')
    conn.commit()
    conn.close()

    primeiro = migracao_v5.backup_pre_v5(origem)
    conn = sqlite3.connect(origem)
    conn.execute('INSERT INTO t VALUES (2)')
    conn.commit()
    conn.close()
    segundo = migracao_v5.backup_pre_v5(origem)

    assert segundo == primeiro
    assert [f for f in os.listdir(str(tmp_path)) if 'pre-v5' in f] == ['ofertas-pre-v5.db']
    copia = sqlite3.connect(primeiro)
    try:
        assert copia.execute('SELECT COUNT(*) FROM t').fetchone()[0] == 1   # nao sobrescreveu
    finally:
        copia.close()


def test_payload_do_push_so_leva_o_necessario(monkeypatch):
    svc, enviados = _servico_sem_envio(monkeypatch)
    ofertas = [{'anuncio_id': i, 'titulo': 'T' * 300, 'preco': 1000.0 + i, 'site': 'olx',
                'link': 'https://x.com/' + 'a' * 500, 'localizacao': 'L' * 200}
               for i in range(8)]
    svc.send_new_offers_notification(ofertas, titulo_monitoramento='Van', monitoramento_id=7)
    data = enviados[0][2]
    assert len(data['offers']) == 5
    assert set(data['offers'][0]) == {'anuncio_id', 'titulo', 'preco'}
    assert len(data['offers'][0]['titulo']) <= 120
    assert len(json.dumps(data)) < 2048


def test_payload_da_queda_mantem_preco_anterior(monkeypatch):
    svc, enviados = _servico_sem_envio(monkeypatch)
    quedas = [{'anuncio_id': 1, 'titulo': 'Van', 'preco': 90.0, 'preco_anterior': 100.0,
               'link': 'https://x.com/1', 'site': 'olx', 'localizacao': 'Bauru'}]
    svc.send_new_offers_notification(quedas, tipo='queda_preco', titulo_monitoramento='Van',
                                     monitoramento_id=7)
    assert enviados[0][2]['offers'] == [
        {'anuncio_id': 1, 'titulo': 'Van', 'preco': 90.0, 'preco_anterior': 100.0}]
