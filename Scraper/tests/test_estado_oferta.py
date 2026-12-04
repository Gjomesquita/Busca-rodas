"""Testes da normalizacao/comparacao do estado da oferta.

Design: docs/DESENHO_DEDUP_OFERTA.md (secao 5.1 e risco 2b).
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from estado_oferta import (  # noqa: E402
    chave_estado,
    estado_da_oferta,
    mesclar_observacao,
    mesmo_estado,
    normalizar_detalhes,
    normalizar_preco,
)


def _estado(**campos):
    base = {'preco': 45000, 'localizacao': 'Bauru, Centro', 'uf': 'SP',
            'detalhes': {'km': '100.000 km', 'motor': '2.2'}, 'data_leilao': None,
            'cidade': 'Bauru', 'bairro': 'Centro'}
    base.update(campos)
    return estado_da_oferta(base)


@pytest.mark.parametrize('entrada, esperado', [
    (45000, 45000.0), ('45000.0', 45000.0), (45000.004, 45000.0), (45000.006, 45000.01),
    (' 1500 ', 1500.0), ('', None), (None, None), ('abc', None), (True, None),
    (float('nan'), None), (float('inf'), None), (0, 0.0),
])
def test_normalizar_preco(entrada, esperado):
    assert normalizar_preco(entrada) == esperado


def test_chave_detalhes_ordem_de_chaves():
    a = normalizar_detalhes({'km': '1 km', 'motor': '2.0'})
    b = normalizar_detalhes('{"motor": "2.0", "km": "1 km"}')
    assert a == b == '{"km":"1 km","motor":"2.0"}'


@pytest.mark.parametrize('vazio', [None, '', '  ', {}, [], '{}', '[]'])
def test_chave_detalhes_vazios_viram_none(vazio):
    assert normalizar_detalhes(vazio) is None


def test_chave_json_invalido_nao_quebra():
    assert normalizar_detalhes('  km: 100  ') == 'km: 100'


def test_chave_none_vs_vazio():
    assert chave_estado(_estado(localizacao='', data_leilao='  ')) == \
        chave_estado(_estado(localizacao=None, data_leilao=None))


def test_chave_preco_float_e_string():
    assert mesmo_estado(_estado(preco=45000), _estado(preco='45000.0'))
    assert mesmo_estado(_estado(preco=45000), _estado(preco=45000.004))
    assert not mesmo_estado(_estado(preco=45000), _estado(preco=44000))


def test_chave_espacos_e_uf_maiuscula():
    assert mesmo_estado(_estado(), _estado(localizacao='  Bauru,   Centro ', uf='sp'))


def test_localizacao_com_data_relativa_e_a_mesma():
    assert mesmo_estado(_estado(), _estado(localizacao='Bauru, CentroHoje, 12:18'))


def test_mudanca_real_de_detalhes_e_mudanca():
    assert not mesmo_estado(_estado(), _estado(detalhes={'km': '100.001 km', 'motor': '2.2'}))


def test_cidade_e_bairro_fora_da_chave():
    assert mesmo_estado(_estado(), _estado(cidade='Outra', bairro='Outro'))


def test_uf_ausente_nao_e_mudanca():
    """Risco 2b: payload da OLX faltou -> UF vazia nao muda o estado."""
    assert mesmo_estado(_estado(uf='SP'), _estado(uf=None, cidade=None, bairro=None))


def test_uf_diferente_e_mudanca():
    assert not mesmo_estado(_estado(uf='SP'), _estado(uf='RJ'))


def test_uf_aparecendo_e_mudanca():
    assert not mesmo_estado(_estado(uf=None), _estado(uf='SP'))


def test_uf_ausente_em_localizacao_nova_nao_herda_uf_antiga():
    # Mudanca de cidade sem UF: a UF SP era da cidade antiga, nao da nova.
    atual = _estado(uf='SP', localizacao='Bauru, Centro', cidade='Bauru', bairro='Centro')
    novo = _estado(uf=None, localizacao='Curitiba, Batel', cidade='Curitiba', bairro='Batel')
    assert not mesmo_estado(atual, novo)
    assert mesclar_observacao(atual, novo)['uf'] is None


def test_uf_ausente_no_mesmo_lugar_herda_uf_cidade_e_bairro():
    atual = _estado(uf='SP', localizacao='Bauru, Centro', cidade='Bauru', bairro='Centro')
    novo = _estado(uf=None, localizacao='Bauru, Centro', cidade=None, bairro=None)
    mesclado = mesclar_observacao(atual, novo)
    assert (mesclado['uf'], mesclado['cidade'], mesclado['bairro']) == ('SP', 'Bauru', 'Centro')
    assert mesmo_estado(atual, novo)
