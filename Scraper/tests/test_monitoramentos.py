"""Testes da Fase 1 dos Monitoramentos (desenho docs/DESENHO_MONITORAMENTOS.md).

Schema v4 (monitoramento, monitoramento_parametro, marca_anuncio,
verificacao.monitoramento_id), arquivamento do banco pre-v4 (Q10), bridge
de registrar_verificacao, novidade por monitoramento (Q8a), marcacoes
escopadas (B-021) e listagem escopada (B-020).
"""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import db
from offer_store import OfferStore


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


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


@pytest.fixture
def m1(store):
    return store.criar_monitoramento('Vans e utilitários', '30m',
                                     [_param('Sprinter'), _param('Daily')])


# ------------------------------------------------------------------
# Schema v4 — tabelas e coluna nova
# ------------------------------------------------------------------

def test_schema_v4_cria_tabelas_e_coluna(tmp_path):
    path = str(tmp_path / 't.db')
    db.init_db(path)
    conn = sqlite3.connect(path)
    tabelas = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    cols = [r[1] for r in conn.execute('PRAGMA table_info(verificacao)')]
    notnull = {r[1]: r[3] for r in conn.execute('PRAGMA table_info(verificacao)')}
    versao = conn.execute('SELECT version FROM schema_info').fetchone()[0]
    conn.close()
    assert {'monitoramento', 'monitoramento_parametro', 'marca_anuncio'} <= tabelas
    assert 'monitoramento_id' in cols
    assert notnull['monitoramento_id'] == 1          # NOT NULL
    assert versao == db.SCHEMA_VERSION      # schema atual (>= 4) inclui os Monitoramentos


def test_verificacao_exige_monitoramento(tmp_path):
    path = str(tmp_path / 't.db')
    db.init_db(path)
    conn = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO verificacao (iniciada_em) VALUES ('2026-01-01')")
    conn.close()


# ------------------------------------------------------------------
# Seed do banco novo (Q10/Q5) — via parameters.json
# ------------------------------------------------------------------

def test_seed_banco_novo_le_parameters(tmp_path):
    path = str(tmp_path / 't.db')
    config = str(tmp_path / 'parameters.json')
    with open(config, 'w', encoding='utf-8') as f:
        json.dump([_param('Sprinter', 'mercedes-benz'), _param('Daily', 'iveco')], f)
    db.init_db(path, seed_config_path=config)

    store = OfferStore(path)
    ms = store.listar_monitoramentos()
    assert len(ms) == 1
    m = ms[0]
    assert m['titulo'] == 'Vans e utilitários para motorhome'
    assert m['estado'] == 'ativo'
    assert m['frequencia'] == '30m'
    assert m['notificar'] is True
    assert m['n_parametros'] == 2
    modelos = [p['modelo'] for p in store.listar_parametros(m['id'])]
    assert modelos == ['Sprinter', 'Daily']


def test_seed_tolerante_a_config_ausente(tmp_path):
    path = str(tmp_path / 't.db')
    db.init_db(path, seed_config_path=str(tmp_path / 'nao-existe.json'))
    store = OfferStore(path)
    ms = store.listar_monitoramentos()
    assert len(ms) == 1
    assert ms[0]['n_parametros'] == 0


def test_init_db_nao_re_semeia(tmp_path):
    path = str(tmp_path / 't.db')
    c1, c2 = str(tmp_path / 'c1.json'), str(tmp_path / 'c2.json')
    with open(c1, 'w', encoding='utf-8') as f:
        json.dump([_param('Sprinter')], f)
    with open(c2, 'w', encoding='utf-8') as f:
        json.dump([_param('Bola'), _param('Outra')], f)
    db.init_db(path, seed_config_path=c1)
    db.init_db(path, seed_config_path=c2)     # segunda volta: nao semeia de novo
    store = OfferStore(path)
    assert len(store.listar_monitoramentos()) == 1
    assert [p['modelo'] for p in store.listar_parametros(1)] == ['Sprinter']


# ------------------------------------------------------------------
# Migração pre-v4: arquivamento + banco zerado (Q10)
# ------------------------------------------------------------------

def _criar_db_v1(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE verificacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT, iniciada_em TEXT NOT NULL,
            origem TEXT NOT NULL DEFAULT 'manual', total_ofertas INTEGER NOT NULL DEFAULT 0,
            vista INTEGER NOT NULL DEFAULT 0, vista_em TEXT);
        CREATE TABLE anuncio (
            id INTEGER PRIMARY KEY AUTOINCREMENT, link TEXT NOT NULL UNIQUE,
            titulo TEXT NOT NULL, site TEXT NOT NULL, imagem TEXT,
            favorito INTEGER NOT NULL DEFAULT 0, favorito_em TEXT,
            primeira_vez TEXT NOT NULL, ultimo_visto TEXT NOT NULL);
        CREATE TABLE oferta (
            id INTEGER PRIMARY KEY AUTOINCREMENT, anuncio_id INTEGER NOT NULL,
            verificacao_id INTEGER NOT NULL, preco REAL, localizacao TEXT,
            uf TEXT, detalhes TEXT, data_leilao TEXT,
            descobridora INTEGER NOT NULL DEFAULT 0, capturada_em TEXT NOT NULL,
            UNIQUE (anuncio_id, verificacao_id));
        INSERT INTO anuncio (link, titulo, site, primeira_vez, ultimo_visto)
            VALUES ('https://x.com/a', 'A', 'olx', '2026-01-01', '2026-01-01');
        CREATE TABLE schema_info (version INTEGER NOT NULL, criado_em TEXT NOT NULL);
        INSERT INTO schema_info VALUES (1, '2026-01-01');
    """)
    conn.commit()
    conn.close()


def test_migracao_pre_v4_arquiva_e_nasce_zerado(tmp_path):
    path = str(tmp_path / 'old.db')
    _criar_db_v1(path)
    config = str(tmp_path / 'parameters.json')
    with open(config, 'w', encoding='utf-8') as f:
        json.dump([_param('Sprinter')], f)

    db.init_db(path, seed_config_path=config)

    # arquivo: copia unica com os dados originais preservados
    arquivo = str(tmp_path / 'old-v2.db')
    assert os.path.exists(arquivo)
    arq = sqlite3.connect(arquivo)
    links = [r[0] for r in arq.execute('SELECT link FROM anuncio')]
    arq.close()
    assert links == ['https://x.com/a']

    # banco novo: zerado, semeado e ja na versao atual
    conn = sqlite3.connect(path)
    n_anuncios = conn.execute('SELECT COUNT(*) FROM anuncio').fetchone()[0]
    n_monit = conn.execute('SELECT COUNT(*) FROM monitoramento').fetchone()[0]
    versao = conn.execute('SELECT version FROM schema_info').fetchone()[0]
    cols = [r[1] for r in conn.execute('PRAGMA table_info(verificacao)')]
    conn.close()
    assert n_anuncios == 0
    assert n_monit == 1
    assert versao == db.SCHEMA_VERSION
    assert 'monitoramento_id' in cols


def test_migracao_nao_duplica_arquivo(tmp_path):
    path = str(tmp_path / 'old.db')
    _criar_db_v1(path)
    config = str(tmp_path / 'parameters.json')
    with open(config, 'w', encoding='utf-8') as f:
        json.dump([], f)
    db.init_db(path, seed_config_path=config)
    db.init_db(path)   # segunda vez: nada e re-arquivado nem re-semeado
    arquivos = [f for f in os.listdir(str(tmp_path)) if '-v2' in f]
    assert arquivos == ['old-v2.db']
    store = OfferStore(path)
    assert len(store.listar_monitoramentos()) == 1


# ------------------------------------------------------------------
# B-019 — verificacao pertence a um monitoramento (+ bridge)
# ------------------------------------------------------------------

def test_verificacao_pertence_ao_monitoramento(store, m1):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    ver = store.listar_verificacoes()[0]
    assert ver['monitoramento_id'] == m1


def test_bridge_resolve_monitoramento_unico(store):
    res = store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    assert store.listar_verificacoes()[0]['monitoramento_id'] == 1   # seed
    assert res['verificacao_id'] >= 1


def test_bridge_rejeita_ambiguidade(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    with pytest.raises(ValueError):
        store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    with pytest.raises(LookupError):
        store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                    monitoramento_id=999)
    assert m2 == m1 + 1   # sanity: dois monitoramentos de fato


# ------------------------------------------------------------------
# Q8a — mesmo link e novidade em ambos (escopo duplo)
# ------------------------------------------------------------------

def test_escopo_duplo_novidade_em_ambos(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)      # povoa
    res1 = store.registrar_verificacao([_oferta('b', 'https://x.com/b')],
                                       monitoramento_id=m1)
    res2 = store.registrar_verificacao([_oferta('b', 'https://x.com/b')],
                                       monitoramento_id=m2)
    assert len(res1['novidades']) == 1                    # novo em M1
    assert len(res2['novidades']) == 1                    # novo em M2 tambem (Q8a)


# ------------------------------------------------------------------
# B-020 — listagem escopada (projecao das verificacoes do dono)
# ------------------------------------------------------------------

def test_listagem_escopada_projecao(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    res1 = store.listar_anuncios(monitoramento_id=m1)
    assert res1['total'] == 1
    assert store.listar_anuncios(monitoramento_id=m2)['total'] == 0
    # listagem global continua vendo (anuncio e global por link)
    assert store.listar_anuncios()['total'] == 1


def test_listagem_escopada_inexistente(store):
    with pytest.raises(LookupError):
        store.listar_anuncios(monitoramento_id=999)


# ------------------------------------------------------------------
# B-021 — marcacoes escopadas independentes
# ------------------------------------------------------------------

def test_escopo_duplo_marcacoes_independentes(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    anuncio = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']

    assert store.alternar_favorito(anuncio, True, monitoramento_id=m1) is True
    assert store.alternar_exclusao(anuncio, True, monitoramento_id=m2) is True

    # favorito so no M1
    assert store.listar_anuncios(monitoramento_id=m1, favorito=True)['total'] == 1
    assert store.listar_anuncios(monitoramento_id=m2, favorito=True)['total'] == 0
    # exclusao so no M2
    assert store.listar_anuncios(monitoramento_id=m1)['total'] == 1
    assert store.listar_anuncios(monitoramento_id=m2)['total'] == 0
    # restaurar escopado segue a projecao B-020: so anuncios capturados por
    # verificacoes do monitoramento pertencem a lista — m2 nunca capturou o
    # anuncio (sem oferta), entao a marca escopada de exclusao nao aparece
    # no Restaurar de m2 (marca orfa nao cria pertenca)
    assert store.listar_anuncios(monitoramento_id=m2, excluido=True)['total'] == 0
    assert store.listar_anuncios(monitoramento_id=m1, excluido=True)['total'] == 0
    # colunas globais intocadas (transicao: quem exclui ainda e a API global)
    assert store.contar_excluidos() == 0


def test_flags_do_item_seguem_marcacao_escopada(store, m1):
    """Regressao: o item devolvido traz o favorito/excluido DO ESCOPO.

    Antes, o filtro usava a marcacao escopada mas o item vinha com a coluna
    global — a estrela aparecia apagada na lista do proprio monitoramento.
    """
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m2)
    anuncio = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']

    store.alternar_favorito(anuncio, True, monitoramento_id=m1)
    store.alternar_exclusao(anuncio, True, monitoramento_id=m2)

    item_m1 = store.listar_anuncios(monitoramento_id=m1, favorito=True)['items'][0]
    assert item_m1['favorito'] is True
    assert item_m1['excluido'] is False

    item_m2 = store.listar_anuncios(monitoramento_id=m2, excluido=True)['items'][0]
    assert item_m2['favorito'] is False
    assert item_m2['excluido'] is True
    assert item_m2['excluido_em'] is not None

    # listagem global segue nas colunas globais (intocadas)
    item_global = store.listar_anuncios()['items'][0]
    assert item_global['favorito'] is False
    assert item_global['excluido'] is False


def test_ordenacao_por_favorito_usa_marcacao_escopada(store, m1):
    store.registrar_verificacao(
        [_oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b')],
        monitoramento_id=m1)
    por_titulo = {i['titulo']: i['id']
                  for i in store.listar_anuncios(monitoramento_id=m1)['items']}
    store.alternar_favorito(por_titulo['a'], True, monitoramento_id=m1)

    itens = store.listar_anuncios(monitoramento_id=m1, sort='favorito',
                                  direction='desc')['items']
    assert [i['titulo'] for i in itens] == ['a', 'b']


def test_marcacao_escopada_valida_referencias(store, m1):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    anuncio = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']
    with pytest.raises(LookupError):
        store.alternar_favorito(anuncio, True, monitoramento_id=999)
    with pytest.raises(LookupError):
        store.alternar_exclusao(424242, True, monitoramento_id=m1)


# ------------------------------------------------------------------
# B-014 escopado — reaparição des-exclui no monitoramento dono
# ------------------------------------------------------------------

def test_reaparição_des_exclui_somente_no_escopo(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    anuncio = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']
    store.alternar_exclusao(anuncio, True, monitoramento_id=m1)
    store.alternar_exclusao(anuncio, True, monitoramento_id=m2)

    res = store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                      monitoramento_id=m2)

    assert len(res['reaparecidos']) == 1                  # notifica (B-018 usara)
    # des-excluido APENAS no monitoramento da verificacao
    assert store.listar_anuncios(monitoramento_id=m2)['total'] == 1
    assert store.listar_anuncios(monitoramento_id=m1)['total'] == 0
    assert store.listar_anuncios(monitoramento_id=m1, excluido=True)['total'] == 1


def test_reaparição_global_limpa_escopo_do_dono(store, m1):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    anuncio = store.listar_anuncios(monitoramento_id=m1)['items'][0]['id']
    store.alternar_exclusao(anuncio, True)                  # global (legado)
    store.alternar_exclusao(anuncio, True, monitoramento_id=m1)

    res = store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                      monitoramento_id=m1)
    assert len(res['reaparecidos']) == 1                    # reportado uma vez
    assert store.contar_excluidos() == 0                    # global des-excluido
    assert store.listar_anuncios(monitoramento_id=m1)['total'] == 1
    assert store.listar_anuncios()['total'] == 1


# ------------------------------------------------------------------
# B-016 — criar monitoramento
# ------------------------------------------------------------------

def test_b016_criar_nasce_ativo_com_parametros(store):
    mid = store.criar_monitoramento(
        '  Vans e utilitários  ', 'diario',
        [_param('Sprinter'), _param('Daily')],
        notificar=False, hora_diario='07:30')
    m = store.obter_monitoramento(mid)
    assert m['titulo'] == 'Vans e utilitários'              # strip
    assert m['estado'] == 'ativo'
    assert m['frequencia'] == 'diario'
    assert m['hora_diario'] == '07:30'
    assert m['notificar'] is False
    assert m['n_parametros'] == 2
    p = store.listar_parametros(mid)[0]
    assert p == {'id': p['id'], 'monitoramento_id': mid,
                 'marca': 'x', 'modelo': 'Sprinter', 'ano_min': 2000,
                 'ano_max': 2015, 'preco_min': 1000, 'preco_max': 90000,
                 'localizacao': 'SP'}


def test_b016_validacoes(store):
    with pytest.raises(ValueError):
        store.criar_monitoramento('   ', '30m')
    with pytest.raises(ValueError):
        store.criar_monitoramento('X', 'toda hora')
    with pytest.raises(ValueError):
        store.criar_monitoramento('X', 'diario')            # sem hora
    with pytest.raises(ValueError):
        store.criar_monitoramento('X', 'diario', hora_diario='25:00')
    with pytest.raises(ValueError):
        store.criar_monitoramento('X', 'diario', hora_diario='7:30')
    with pytest.raises(ValueError):
        store.criar_monitoramento('X', '30m', [{'marca': 'x'}])   # sem modelo


# ------------------------------------------------------------------
# B-017 — editar monitoramento
# ------------------------------------------------------------------

def test_b017_atualizar_campos_e_parametros(store, m1):
    m = store.atualizar_monitoramento(m1, titulo='Novo pacote', frequencia='2h',
                                      notificar=False)
    assert m['titulo'] == 'Novo pacote'
    assert m['frequencia'] == '2h'
    assert m['notificar'] is False
    assert m['hora_diario'] is None                          # preset nao usa hora

    m = store.atualizar_monitoramento(m1, frequencia='diario', hora_diario='06:00')
    assert m['hora_diario'] == '06:00'
    m = store.atualizar_monitoramento(m1, frequencia='30m')  # limpa a hora
    assert m['hora_diario'] is None

    m = store.atualizar_monitoramento(m1, parametros=[_param('Bola')])
    assert m['n_parametros'] == 1
    assert [p['modelo'] for p in store.listar_parametros(m1)] == ['Bola']


def test_b017_validacoes(store, m1):
    with pytest.raises(ValueError):
        store.atualizar_monitoramento(m1)                    # nada para atualizar
    with pytest.raises(ValueError):
        store.atualizar_monitoramento(m1, frequencia='diario')   # sem hora
    with pytest.raises(ValueError):
        store.atualizar_monitoramento(m1, hora_diario='10:00')   # preset nao usa hora
    with pytest.raises(LookupError):            # recurso inexistente -> 404 na API
        store.atualizar_monitoramento(999, titulo='X')


# ------------------------------------------------------------------
# B-022 / B-023 — estados e delete destrutivo
# ------------------------------------------------------------------

def test_b022_estados(store, m1):
    assert store.alternar_estado_monitoramento(m1, 'pausado') == 'pausado'
    assert store.obter_monitoramento(m1)['estado'] == 'pausado'
    assert store.alternar_estado_monitoramento(m1, 'arquivado') == 'arquivado'
    assert store.obter_monitoramento(m1)['estado'] == 'arquivado'
    assert store.alternar_estado_monitoramento(m1, 'ativo') == 'ativo'
    with pytest.raises(ValueError):
        store.alternar_estado_monitoramento(m1, 'desligado')
    with pytest.raises(LookupError):
        store.alternar_estado_monitoramento(999, 'ativo')


def test_b023_deletar_e_destrutivo_mantem_anuncio_global(store, m1):
    m2 = store.criar_monitoramento('SUV novo', '1h')
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')],
                                monitoramento_id=m1)
    anuncio = store.listar_anuncios()['items'][0]['id']
    store.alternar_favorito(anuncio, True, monitoramento_id=m1)

    store.deletar_monitoramento(m1)

    with pytest.raises(LookupError):
        store.obter_monitoramento(m1)
    assert store.listar_parametros(m1) == []
    assert store.listar_verificacoes() == []          # verificacoes de M1 somem
    assert store.ofertas_da_verificacao(1) == []      # ofertas somem junto
    # m2 segue intacto
    assert store.obter_monitoramento(m2)['titulo'] == 'SUV novo'
    # anuncio global sobrevive (Q8a: identidade por link)
    assert store.listar_anuncios()['total'] == 1
    with pytest.raises(LookupError):
        store.deletar_monitoramento(m1)               # ja nao existe
