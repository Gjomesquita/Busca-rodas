"""Anuncios do Mercado Livre a partir do JSON embutido na pagina.

Com a conta logada, a listagem de veiculos nao traz mais os cards como HTML
(`.ui-search-result__wrapper`): o servidor entrega um stream React e cada
anuncio vem como objeto `{"id":"POLYCARD","polycard":{...}}` dentro de
`_n.ctx.s["nr"].q("<json como string JS>")`. Aqui decodificamos essas
strings e lemos os polycards direto — sem depender de classes CSS.

Devolve o mesmo formato de `InfoExtractHelper._extract_info`.
"""
import json
from typing import Any, Dict, List, Optional

_MARCA_STREAM = '_n.ctx.s["nr"].q('
_MARCA_CARD = '{"id":"POLYCARD"'
_IMG_URL = 'https://http2.mlstatic.com/D_NQ_NP_{id}-F.webp'

_decoder = json.JSONDecoder()


def _strings_do_stream(html: str) -> List[str]:
    """Decodifica cada `q("...")` (literal de string JS == string JSON)."""
    strings, i = [], 0
    while True:
        i = html.find(_MARCA_STREAM, i)
        if i < 0:
            return strings
        i += len(_MARCA_STREAM)
        try:
            valor, fim = _decoder.raw_decode(html, i)
        except ValueError:
            continue
        if isinstance(valor, str):
            strings.append(valor)
        i = fim


def _componentes(polycard: Dict[str, Any]) -> Dict[str, Any]:
    return {c.get('type'): c.get(c.get('type'), {})
            for c in polycard.get('components', []) if isinstance(c, dict)}


def _texto(componente: Dict[str, Any], chave: str) -> Optional[str]:
    valor = (componente or {}).get(chave)
    return valor if isinstance(valor, str) and valor.strip() else None


def _para_oferta(polycard: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    meta = polycard.get('metadata') or {}
    comp = _componentes(polycard)

    titulo = _texto(comp.get('title'), 'text')
    url = meta.get('url') or ''
    if not titulo or not url:
        return None
    link = url if url.startswith('http') else 'https://' + url.lstrip('/')

    valor = ((comp.get('price') or {}).get('current_price') or {}).get('value')
    preco = float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None

    atributos = (comp.get('attributes_list') or {}).get('texts') or []
    detalhes: Dict[str, str] = {}
    for texto in atributos:
        texto = str(texto).strip()
        if texto.lower().endswith('km'):
            detalhes['km'] = texto
        elif texto.isdigit() and len(texto) == 4:
            detalhes['ano'] = texto
    if not detalhes and atributos:
        detalhes['geral'] = ' | '.join(str(t) for t in atributos)

    fotos = ((polycard.get('pictures') or {}).get('pictures')) or []
    imagem = _IMG_URL.format(id=fotos[0]['id']) if fotos and fotos[0].get('id') else ''

    return {
        'titulo': titulo,
        'link': link,
        'preco': preco,
        'localizacao': _texto(comp.get('location'), 'text'),
        'imagem': imagem,
        'detalhes': detalhes,
        'data_leilao': None,
    }


def extrair_polycards(html: str) -> List[Dict[str, Any]]:
    """Ofertas do JSON embutido; [] se a pagina nao tem o stream (ou mudou)."""
    ofertas: List[Dict[str, Any]] = []
    vistos = set()
    for texto in _strings_do_stream(html):
        i = 0
        while True:
            i = texto.find(_MARCA_CARD, i)
            if i < 0:
                break
            try:
                obj, fim = _decoder.raw_decode(texto, i)
            except ValueError:
                i += len(_MARCA_CARD)
                continue
            i = fim
            polycard = obj.get('polycard')
            if not isinstance(polycard, dict) or obj.get('state') not in (None, 'VISIBLE'):
                continue
            oferta = _para_oferta(polycard)
            if oferta and oferta['link'] not in vistos:
                vistos.add(oferta['link'])
                ofertas.append(oferta)
    return ofertas
