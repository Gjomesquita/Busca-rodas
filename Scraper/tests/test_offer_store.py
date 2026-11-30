"""Testes do OfferStore: B-001..B-006, B-009..B-011 do desenho.

Design: docs/DESENHO_ABA_OFERTAS.md (secao 6). Cada teste observa
comportamento, nao implementacao (sem acoplamento a metodos privados).
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from offer_store import OfferStore, normalizar_link


def _oferta(titulo='Fiesta 1.6', link=None, preco=45000.0,
            site='olx', localizacao='Vila Velha, ES', **extra):
    """Link default deriva do titulo: cada titulo = anuncio unico no teste."""
    d = {
        'titulo': titulo,
        'link': link or f'https://olx.com.br/x/{str(titulo).replace(" ", "-")}',
        'preco': preco,
        'site': site,
        'localizacao': localizacao,
    }
    d.update(extra)
    return d


@pytest.fixture
def store(tmp_path):
    return OfferStore(str(tmp_path / 't.db'))


# ------------------------------------------------------------------
# B-002 — primeira verificacao povoa sem novidade
# ------------------------------------------------------------------

def test_primeira_verificacao_povoa_sem_novidade(store):
    res = store.registrar_verificacao([_oferta(i) for i in range(5)])
    assert res['primeira_execucao'] is True
    assert res['novidades'] == []
    assert res['verificacao_id'] >= 1
    total = store.listar_anuncios()['total']
    assert total == 5


# ------------------------------------------------------------------
# B-001 — segundas verificacoes marcam descobridora
# ------------------------------------------------------------------

def test_segunda_verificacao_marca_descobridora(store):
    store.registrar_verificacao([_oferta(f'carro{i}', f'https://x.com/{i}') for i in range(5)])
    res = store.registrar_verificacao([
        _oferta('carro0', 'https://x.com/0'),          # ja visto
        _oferta('novo-a', 'https://x.com/novo-a'),     # novo
        _oferta('novo-b', 'https://x.com/novo-b'),     # novo
    ])
    assert res['primeira_execucao'] is False
    assert len(res['novidades']) == 2
    assert {n['titulo'] for n in res['novidades']} == {'novo-a', 'novo-b'}


def test_preco_mudado_nao_cria_novidade(store):
    """Regra do grill: mudanca de preco = mesmo Anuncio, nova Oferta, sem novidade."""
    store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta', preco=45000)])
    res = store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta', preco=43000)])
    assert res['novidades'] == []  # nao e novidade
    total = store.listar_anuncios()['total']
    assert total == 1               # mesmo anuncio, 1 linha
    # preco atual reflete a oferta mais recente
    item = store.listar_anuncios()['items'][0]
    assert item['preco_atual'] == 43000


# ------------------------------------------------------------------
# Dedup por link normalizado
# ------------------------------------------------------------------

def test_dedup_link_ignora_query_tracking(store):
    store.registrar_verificacao([_oferta('Gol', 'https://olx.com.br/gol/123?utm_source=app')])
    res = store.registrar_verificacao([_oferta('Gol', 'https://olx.com.br/gol/123?utm_source=web&fbclid=abc')])
    assert res['novidades'] == []   # mesmo anuncio, tracking nao conta
    assert store.listar_anuncios()['total'] == 1


def test_normalizar_link_casos():
    assert normalizar_link(' https://a.com/x?utm_campaign=z&id=1 ') == 'https://a.com/x?id=1'
    assert normalizar_link('https://a.com/x?fbclid=zzz') == 'https://a.com/x'
    assert normalizar_link('') == ''
    assert normalizar_link('https://a.com/x') == 'https://a.com/x'


# ------------------------------------------------------------------
# B-003 — listagem paginada, filtros e ordenacao
# ------------------------------------------------------------------

@pytest.fixture
def store_120(tmp_path):
    s = OfferStore(str(tmp_path / 't.db'))
    ofertas = []
    for i in range(120):
        ofertas.append(_oferta(
            titulo=f'Carro modelo {i}',
            link=f'https://x.com/{i}',
            preco=10000 + i * 100,
            site='olx' if i % 2 == 0 else 'mercadolivre',
        ))
    s.registrar_verificacao(ofertas)   # primeira: povoa
    return s


def test_listagem_paginada_ordenada(store_120):
    res = store_120.listar_anuncios(page=2, size=50, sort='preco', direction='asc')
    assert res['total'] == 120
    assert res['pages'] == 3
    assert len(res['items']) == 50
    precos = [it['preco_atual'] for it in res['items']]
    assert precos == sorted(precos)
    # pagina 2 comeca onde a 1 terminou
    primeiro_p2 = res['items'][0]['preco_atual']
    res1 = store_120.listar_anuncios(page=1, size=50, sort='preco', direction='asc')
    assert primeiro_p2 > res1['items'][-1]['preco_atual']


def test_listagem_sort_invalido_erro(store_120):
    with pytest.raises(ValueError):
        store_120.listar_anuncios(sort='hack')
    with pytest.raises(ValueError):
        store_120.listar_anuncios(direction='lateral')


def test_filtro_favorito(store_120):
    anuncio = store_120.listar_anuncios()['items'][0]
    store_120.alternar_favorito(anuncio['id'], True)
    res = store_120.listar_anuncios(favorito=True)
    assert res['total'] == 1
    assert res['items'][0]['id'] == anuncio['id']


def test_filtro_site(store_120):
    res = store_120.listar_anuncios(site='olx')
    assert res['total'] == 60   # metade dos 120


def test_busca_texto_q(store_120):
    # LIKE containment: 'modelo 119' e titulo unico na fixture
    res = store_120.listar_anuncios(q='modelo 119')
    assert res['total'] == 1
    assert res['items'][0]['titulo'] == 'Carro modelo 119'


def test_busca_texto_q_containment(store_120):
    # busca textual por substring retorna multiplas (comportamento LIKE)
    res = store_120.listar_anuncios(q='modelo 7')
    assert res['total'] == 11   # 7, 70..79 (titulos 'Carro modelo {n}')
    assert all('modelo 7' in it['titulo'] for it in res['items'])


def test_default_sort_ultimo_visto_desc(store_120):
    res = store_120.listar_anuncios()   # default: ultimo_visto desc
    assert res['items'][0]['ultimo_visto'] >= res['items'][-1]['ultimo_visto']


# ------------------------------------------------------------------
# B-004 — favorito persiste
# ------------------------------------------------------------------

def test_toggle_favorito_persiste(store):
    store.registrar_verificacao([_oferta('Palio', 'https://x.com/palio')])
    anuncio = store.listar_anuncios()['items'][0]
    assert anuncio['favorito'] is False

    store.alternar_favorito(anuncio['id'], True)
    assert store.listar_anuncios()['items'][0]['favorito'] is True

    store.alternar_favorito(anuncio['id'], False)
    assert store.listar_anuncios()['items'][0]['favorito'] is False


def test_favorito_inexistente_404(store):
    with pytest.raises(LookupError):
        store.alternar_favorito(9999, True)


# ------------------------------------------------------------------
# B-005 — ofertas da verificacao (deep-link)
# ------------------------------------------------------------------

def test_ofertas_da_verificacao(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b')])
    res = store.registrar_verificacao([
        _oferta('a', 'https://x.com/a'),      # repetido, sem novidade
        _oferta('c', 'https://x.com/c'),      # novo
        _oferta('d', 'https://x.com/d'),      # novo
    ])
    vid = res['verificacao_id']
    nov = store.ofertas_da_verificacao(vid)
    assert {n['titulo'] for n in nov} == {'c', 'd'}
    assert all(n['anuncio_id'] for n in nov)


def test_ofertas_da_verificacao_inexistente_vazia(store):
    assert store.ofertas_da_verificacao(424242) == []


# ------------------------------------------------------------------
# B-009 — Vista idempotente
# ------------------------------------------------------------------

def test_marcar_vista_idempotente(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    res = store.registrar_verificacao([_oferta('b', 'https://x.com/b')])
    vid = res['verificacao_id']

    assert store.marcar_vista(vid, True) is True
    assert store.marcar_vista(vid, True) is True   # idempotente

    ver = store.listar_verificacoes()[0]
    assert ver['vista'] is True
    assert ver['id'] == vid
    # descobridora inalterada: novidades da verificacao continuam consultaveis
    assert len(store.ofertas_da_verificacao(vid)) == 1


def test_marcar_vista_inexistente(store):
    with pytest.raises(LookupError):
        store.marcar_vista(9999, True)


# ------------------------------------------------------------------
# B-010 — novidades nao vistas
# ------------------------------------------------------------------

def test_novidades_nao_vistas_exclui_vistas(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    r1 = store.registrar_verificacao([_oferta('n1', 'https://x.com/n1')])
    r2 = store.registrar_verificacao([_oferta('n2', 'https://x.com/n2')])

    store.marcar_vista(r1['verificacao_id'], True)

    res = store.novidades_nao_vistas()
    titulos = {it['titulo'] for it in res['items']}
    assert titulos == {'n2'}   # n1 foi vista
    assert res['items'][0]['verificacao_id'] == r2['verificacao_id']


# ------------------------------------------------------------------
# B-011 — marcar todas em lote
# ------------------------------------------------------------------

def test_marcar_todas_vistas(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    store.registrar_verificacao([_oferta('n1', 'https://x.com/n1')])
    store.registrar_verificacao([_oferta('n2', 'https://x.com/n2')])

    n = store.marcar_todas_vistas()
    assert n == 2   # 2 verificacoes com novidades nao vistas

    assert store.novidades_nao_vistas()['total'] == 0

    # idempotente: segunda rodada nao marca nada
    assert store.marcar_todas_vistas() == 0


def test_marcar_todas_vistas_nao_conta_sem_novidades(store):
    """Verificacao sem novidade nenhuma nao precisa ser 'vista'."""
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])   # 1a: povoa
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])   # repetida: 0 novidades
    assert store.marcar_todas_vistas() == 0


# ------------------------------------------------------------------
# Filtros de preco e localizacao (aba Ofertas)
# ------------------------------------------------------------------

def test_filtro_preco_min_max(store_120):
    res = store_120.listar_anuncios(preco_min=12000, preco_max=15000)
    # precos = 10000 + i*100 -> i em [20, 50] -> 31 anuncios
    assert res['total'] == 31
    assert all(12000 <= it['preco_atual'] <= 15000 for it in res['items'])


def test_filtro_preco_somente_min(store_120):
    res = store_120.listar_anuncios(preco_min=20000)
    # preco >= 20000 -> i >= 100 -> 20 anuncios
    assert res['total'] == 20
    assert all(it['preco_atual'] >= 20000 for it in res['items'])


def test_filtro_preco_somente_max(store_120):
    res = store_120.listar_anuncios(preco_max=10500)
    # preco <= 10500 -> i <= 5 -> 6 anuncios
    assert res['total'] == 6
    assert all(it['preco_atual'] <= 10500 for it in res['items'])


def test_filtro_preco_exclui_sem_preco(store):
    store.registrar_verificacao([
        _oferta('sem-preco', 'https://x.com/sp', preco=None),
        _oferta('com-preco', 'https://x.com/cp', preco=100.0),
    ])
    res = store.listar_anuncios(preco_min=50)
    assert res['total'] == 1
    assert res['items'][0]['titulo'] == 'com-preco'


def test_anuncio_sem_preco_aparece_sem_filtro(store):
    store.registrar_verificacao([_oferta('sem-preco', 'https://x.com/sp', preco=None)])
    assert store.listar_anuncios()['total'] == 1


def test_filtro_preco_invalido_erro(store_120):
    with pytest.raises(ValueError):
        store_120.listar_anuncios(preco_min='caro')
    with pytest.raises(ValueError):
        store_120.listar_anuncios(preco_max=-1)


def test_filtro_preco_min_maior_que_max_erro(store_120):
    with pytest.raises(ValueError):
        store_120.listar_anuncios(preco_min=100, preco_max=50)


def test_filtro_preco_string_numerica_aceita(store_120):
    # o frontend envia string ("45000") — API FastAPI converte, mas o
    # store tambem deve tolerar por robustez
    res = store_120.listar_anuncios(preco_min='15000', preco_max='16000')
    assert res['total'] == 11   # i em [50, 60]


def test_filtro_localizacao_parcial_case_insensitive(store_120):
    res = store_120.listar_anuncios(localizacao='vila velha')
    assert res['total'] == 120   # fixture usa 'Vila Velha, ES'
    res2 = store_120.listar_anuncios(localizacao='velha')
    assert res2['total'] == 120


def test_filtro_localizacao_sem_match(store_120):
    res = store_120.listar_anuncios(localizacao='Xique-Xique')
    assert res['total'] == 0


def test_filtro_localizacao_combina_com_site(store_120):
    res = store_120.listar_anuncios(localizacao='Vila', site='olx')
    assert res['total'] == 60   # metade dos 120 (sites alternados)


def test_listar_sites(store_120):
    assert store_120.listar_sites() == ['mercadolivre', 'olx']


# ------------------------------------------------------------------
# B-012/B-013/B-015 — exclusao do anuncio
# ------------------------------------------------------------------

def test_excluir_remove_da_listagem(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b')])
    anuncio = store.listar_anuncios()['items'][0]

    store.alternar_exclusao(anuncio['id'], True)

    ativos = store.listar_anuncios()
    assert ativos['total'] == 1
    assert ativos['items'][0]['id'] != anuncio['id']


def test_listar_somente_excluidos(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b')])
    alvo = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(alvo['id'], True)

    res = store.listar_anuncios(excluido=True)
    assert res['total'] == 1
    item = res['items'][0]
    assert item['id'] == alvo['id']
    assert item['excluido'] is True
    assert item['excluido_em'] is not None
    assert store.contar_excluidos() == 1


def test_reverter_exclusao_restaura(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    anuncio = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(anuncio['id'], True)
    assert store.listar_anuncios()['total'] == 0

    store.alternar_exclusao(anuncio['id'], False)

    res = store.listar_anuncios()
    assert res['total'] == 1
    assert res['items'][0]['excluido'] is False
    assert res['items'][0]['excluido_em'] is None


def test_exclusao_idempotente(store):
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    anuncio = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(anuncio['id'], True)
    store.alternar_exclusao(anuncio['id'], True)   # idempotente
    assert store.contar_excluidos() == 1


def test_exclusao_inexistente_404(store):
    with pytest.raises(LookupError):
        store.alternar_exclusao(9999, True)


def test_exclusao_nao_toca_historico(store):
    """Invariante: exclusao preserva ofertas/verificacoes (fotografia temporal)."""
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])   # 1a: povoa
    res = store.registrar_verificacao([_oferta('b', 'https://x.com/b')])  # b: descobridora
    anuncio = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(anuncio['id'], True)

    # oferta da verificacao continua consultavel; verificacoes intactas
    assert len(store.ofertas_da_verificacao(res['verificacao_id'])) == 1
    assert len(store.listar_verificacoes()) == 2


def test_sort_excluido_em(store):
    store.registrar_verificacao([
        _oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b'),
    ])
    items = {it['titulo']: it['id'] for it in store.listar_anuncios()['items']}
    store.alternar_exclusao(items['a'], True)
    store.alternar_exclusao(items['b'], True)

    res = store.listar_anuncios(excluido=True, sort='excluido_em', direction='desc')
    assert res['total'] == 2
    ems = [it['excluido_em'] for it in res['items']]
    assert ems == sorted(ems, reverse=True)


# ------------------------------------------------------------------
# B-014 — auto-reaparição de anuncio excluido
# ------------------------------------------------------------------

def test_anuncio_excluido_reaparece_visivel_e_notifica(store):
    store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta')])
    anuncio = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(anuncio['id'], True)
    assert store.listar_anuncios()['total'] == 0

    res = store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta', preco=41000)])

    assert len(res['reaparecidos']) == 1
    assert res['reaparecidos'][0]['anuncio_id'] == anuncio['id']
    # volta visivel, nao-excluido
    ativos = store.listar_anuncios()
    assert ativos['total'] == 1
    assert ativos['items'][0]['excluido'] is False
    assert ativos['items'][0]['excluido_em'] is None
    # oferta nova registrada (historico cresce)
    assert len(store.ofertas_da_verificacao(res['verificacao_id'])) == 0  # repetido nao e descobridora
    assert store.contar_excluidos() == 0


def test_reaparecido_nao_e_novidade(store):
    store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta')])
    anuncio = store.listar_anuncios()['items'][0]
    store.alternar_exclusao(anuncio['id'], True)
    res = store.registrar_verificacao([_oferta('Fiesta', 'https://x.com/fiesta')])
    assert res['novidades'] == []          # anuncio ja conhecido
    assert len(res['reaparecidos']) == 1


def test_anuncio_excluido_nao_reaparecido_continua_oculto(store):
    """Exclusao sobrevive a verificacoes em que o anuncio NAO aparece."""
    store.registrar_verificacao([_oferta('a', 'https://x.com/a'), _oferta('b', 'https://x.com/b')])
    por_titulo = {it['titulo']: it['id'] for it in store.listar_anuncios()['items']}
    store.alternar_exclusao(por_titulo['a'], True)

    store.registrar_verificacao([_oferta('b', 'https://x.com/b')])

    res = store.listar_anuncios()
    assert res['total'] == 1
    assert res['items'][0]['titulo'] == 'b'
    assert store.listar_anuncios(excluido=True)['total'] == 1


# ------------------------------------------------------------------
# Decisao 7a do desenho: favorito sobrevive a exclusao + reaparicao
# ------------------------------------------------------------------

def test_favorito_preservado_atraves_de_exclusao_e_reaparicao(store):
    """Exclusao nao toca favorito; reaparicao o mantem (decisao 7a, 2026-11-05)."""
    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    alvo = next(i for i in store.listar_anuncios()['items'] if i['link'] == 'https://x.com/a')
    store.alternar_favorito(alvo['id'], True)

    store.alternar_exclusao(alvo['id'], True)
    ativos = [i['id'] for i in store.listar_anuncios()['items']]
    assert alvo['id'] not in ativos

    store.registrar_verificacao([_oferta('a', 'https://x.com/a')])
    itens = {i['id']: i for i in store.listar_anuncios()['items']}
    assert alvo['id'] in itens
    assert itens[alvo['id']]['favorito'] is True
    assert itens[alvo['id']]['excluido'] is False
