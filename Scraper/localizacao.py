"""Localizacao dos anuncios: texto limpo, cidade, bairro e UF.

Somente stdlib — usado pelos engines (coleta) e pelo offer_store (gravacao).

Problemas que este modulo resolve:
- OLX: o seletor antigo pegava o bloco localizacao + data e o texto saia
  colado ("Bauru, CentroHoje, 12:18"). A data e a do ultimo "bump" do
  anuncio (muda a cada 1-3 dias), entao e descartada.
- OLX: o card nao traz UF; ela vem do payload interno da pagina (Next.js,
  `self.__next_f.push`), que tem `locationDetails` por anuncio
  (municipio, bairro, UF), casado pelo listId do link.
- Mercado Livre: estado por extenso ("Carapicuiba - Sao Paulo") -> UF.

Nenhuma funcao daqui levanta excecao para o chamador: dado ruim vira None.
"""

import json
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

UFS = frozenset({
    'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG',
    'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO',
})

# Chave: nome sem acento, minusculo, espacos colapsados
_ESTADOS = {
    'acre': 'AC', 'alagoas': 'AL', 'amapa': 'AP', 'amazonas': 'AM', 'bahia': 'BA',
    'ceara': 'CE', 'distrito federal': 'DF', 'espirito santo': 'ES', 'goias': 'GO',
    'maranhao': 'MA', 'mato grosso': 'MT', 'mato grosso do sul': 'MS',
    'minas gerais': 'MG', 'para': 'PA', 'paraiba': 'PB', 'parana': 'PR',
    'pernambuco': 'PE', 'piaui': 'PI', 'rio de janeiro': 'RJ',
    'rio grande do norte': 'RN', 'rio grande do sul': 'RS', 'rondonia': 'RO',
    'roraima': 'RR', 'santa catarina': 'SC', 'sao paulo': 'SP', 'sergipe': 'SE',
    'tocantins': 'TO',
}

# Regioes do Brasil (IBGE). Derivadas da UF: nao sao gravadas no banco.
REGIOES = {
    'Norte': ('AC', 'AM', 'AP', 'PA', 'RO', 'RR', 'TO'),
    'Nordeste': ('AL', 'BA', 'CE', 'MA', 'PB', 'PE', 'PI', 'RN', 'SE'),
    'Centro-Oeste': ('DF', 'GO', 'MS', 'MT'),
    'Sudeste': ('ES', 'MG', 'RJ', 'SP'),
    'Sul': ('PR', 'RS', 'SC'),
}
_UF_PARA_REGIAO = {uf: regiao for regiao, ufs in REGIOES.items() for uf in ufs}

_MESES = 'jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez'

# Data relativa da OLX colada no FIM do texto, sem separador antes:
# "Hoje, 12:18", "Ontem, 09:02", "12 de nov, 12:18", "3 de jan. de 2025, 07:05"
_RX_DATA_RELATIVA = re.compile(
    r'\s*(?P<data>(?:Hoje|Ontem|\d{1,2} de (?:' + _MESES + r')\.?(?: de \d{4})?)'
    r',\s*\d{1,2}:\d{2})\s*$',
    re.IGNORECASE,
)

# Separadores de "Cidade <sep> UF/Estado" (genérico: ML e afins)
_RX_CIDADE_UF_SIGLA = re.compile(r'^(?P<cidade>.+?)\s*(?:/|\()\s*(?P<uf>[A-Z]{2})\)?$')

# listId da OLX: numero no fim do caminho do link (".../titulo-do-anuncio-1556502345")
_RX_LIST_ID = re.compile(r'-(\d{6,})(?:[/?#]|$)')

# Blocos do payload RSC do Next.js: self.__next_f.push([1,"<string JS>"])
_RX_RSC_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')
_RX_ADS = re.compile(r'"ads":\[')


def limpar_texto(texto: Any) -> Optional[str]:
    """strip + espacos internos colapsados; vazio/nao-string -> None."""
    if not isinstance(texto, str):
        return None
    texto = ' '.join(texto.split())
    return texto or None


def _chave_nome(texto: str) -> str:
    sem_acento = ''.join(
        c for c in unicodedata.normalize('NFKD', texto) if not unicodedata.combining(c)
    )
    return ' '.join(sem_acento.lower().split())


def separar_data_relativa(texto: Any) -> Tuple[Optional[str], Optional[str]]:
    """Separa a data relativa da OLX do fim do texto: (localizacao, data)."""
    texto = limpar_texto(texto)
    if texto is None:
        return None, None
    m = _RX_DATA_RELATIVA.search(texto)
    if not m:
        return texto, None
    resto = texto[:m.start()].rstrip(' ,')
    return (resto or None), m.group('data')


def normalizar_localizacao(texto: Any) -> Optional[str]:
    """Localizacao limpa (sem data relativa colada). Idempotente."""
    return separar_data_relativa(texto)[0]


def normalizar_uf(uf: Any) -> Optional[str]:
    """Sigla valida em maiusculas ('sp' -> 'SP'); qualquer outra coisa -> None."""
    uf = limpar_texto(uf)
    if uf is None:
        return None
    uf = uf.upper()
    return uf if uf in UFS else None


def uf_de_estado(texto: Any) -> Optional[str]:
    """'Sao Paulo' / 'são paulo' / 'SP' -> 'SP'; desconhecido -> None."""
    texto = limpar_texto(texto)
    if texto is None:
        return None
    if texto.upper() in UFS and len(texto) == 2:
        return texto.upper()
    return _ESTADOS.get(_chave_nome(texto))


def regiao_da_uf(uf: Any) -> Optional[str]:
    """'SP' -> 'Sudeste'; UF vazia ou invalida -> None."""
    return _UF_PARA_REGIAO.get(normalizar_uf(uf) or '')


def normalizar_regiao(texto: Any) -> Optional[str]:
    """Nome canonico da regiao: 'sudeste' / 'Centro Oeste' / 'centro-oeste'
    -> 'Sudeste' / 'Centro-Oeste'. Desconhecida -> None."""
    texto = limpar_texto(texto)
    if texto is None:
        return None
    chave = _chave_nome(texto).replace('-', ' ')
    for nome in REGIOES:
        if _chave_nome(nome).replace('-', ' ') == chave:
            return nome
    return None


def dividir_cidade_bairro(texto: Any) -> Tuple[Optional[str], Optional[str]]:
    """'Cidade, Bairro' (formato da OLX) -> (cidade, bairro)."""
    texto = limpar_texto(texto)
    if texto is None:
        return None, None
    cidade, _, bairro = texto.partition(',')
    return limpar_texto(cidade), limpar_texto(bairro)


def parse_cidade_estado(texto: Any) -> Dict[str, Optional[str]]:
    """'Bairro - Cidade - Estado', 'Cidade - Estado', 'Cidade/UF', 'Cidade (UF)'.

    Sem estado reconhecivel devolve tudo None (o chamador mantem o texto
    em `localizacao`, sem chutar cidade nem UF).
    """
    vazio = {'cidade': None, 'bairro': None, 'uf': None}
    texto = limpar_texto(texto)
    if texto is None:
        return vazio
    partes = [p for p in (limpar_texto(x) for x in texto.split(' - ')) if p]
    if len(partes) >= 2:
        uf = uf_de_estado(partes[-1])
        if uf:
            bairro = ' - '.join(partes[:-2]) or None
            return {'cidade': partes[-2], 'bairro': bairro, 'uf': uf}
    m = _RX_CIDADE_UF_SIGLA.match(texto)
    if m and m.group('uf') in UFS:
        return {'cidade': limpar_texto(m.group('cidade')), 'bairro': None,
                'uf': m.group('uf')}
    return vazio


def list_id_do_link(link: Any) -> Optional[str]:
    """listId do anuncio da OLX a partir do link (numero no fim do caminho)."""
    if not isinstance(link, str):
        return None
    m = _RX_LIST_ID.search(link)
    return m.group(1) if m else None


def locais_olx(html: Any) -> Dict[str, Dict[str, Optional[str]]]:
    """listId -> {cidade, bairro, uf} a partir do payload interno da pagina.

    Le os blocos `self.__next_f.push([1,"..."])`, junta o texto e decodifica
    cada array `"ads":[...]`. Formato interno do Next.js: se mudar, devolve
    {} e a coleta segue sem UF (cidade/bairro saem do texto do card).
    """
    if not isinstance(html, str) or '__next_f' not in html:
        return {}
    pedacos = []
    for bruto in _RX_RSC_CHUNK.findall(html):
        try:
            pedacos.append(json.loads('"' + bruto + '"'))
        except ValueError:
            continue
    texto = ''.join(pedacos)
    decoder = json.JSONDecoder()
    locais: Dict[str, Dict[str, Optional[str]]] = {}
    for m in _RX_ADS.finditer(texto):
        try:
            ads, _ = decoder.raw_decode(texto, m.end() - 1)
        except ValueError:
            continue
        if not isinstance(ads, list):
            continue
        for ad in ads:
            if not isinstance(ad, dict):
                continue
            detalhes = ad.get('locationDetails')
            if not isinstance(detalhes, dict):
                continue
            list_id = ad.get('listId')
            list_id = str(list_id) if list_id is not None else list_id_do_link(ad.get('url'))
            if not list_id:
                continue
            locais[list_id] = {
                'cidade': limpar_texto(detalhes.get('municipality')),
                'bairro': limpar_texto(detalhes.get('neighbourhood')),
                'uf': normalizar_uf(detalhes.get('uf')),
            }
    return locais


def _enriquecer_uma(oferta: Dict[str, Any], formato: Optional[str],
                    locais: Dict[str, Dict[str, Optional[str]]]) -> None:
    localizacao = normalizar_localizacao(oferta.get('localizacao'))
    cidade = bairro = None
    uf = normalizar_uf(oferta.get('uf'))

    if formato == 'olx':
        local = locais.get(list_id_do_link(oferta.get('link')) or '')
        if local:
            cidade, bairro = local['cidade'], local['bairro']
            uf = local['uf'] or uf
            if localizacao is None:
                localizacao = ', '.join(p for p in (cidade, bairro) if p) or None
        else:
            # payload ausente/mudou: cidade e bairro do texto; UF fica vazia
            cidade, bairro = dividir_cidade_bairro(localizacao)
    elif formato == 'cidade_estado':
        partes = parse_cidade_estado(localizacao)
        cidade, bairro = partes['cidade'], partes['bairro']
        uf = partes['uf'] or uf

    oferta['localizacao'] = localizacao
    oferta['cidade'] = cidade
    oferta['bairro'] = bairro
    oferta['uf'] = uf


def enriquecer_localizacao(ofertas: List[Dict[str, Any]], html: Any = None,
                           formato: Optional[str] = None) -> List[Dict[str, Any]]:
    """Preenche localizacao (limpa), cidade, bairro e uf de cada oferta.

    `formato` vem do `location_format` do site em site_patterns.json:
    'olx' | 'cidade_estado' | None (so limpa o texto). Altera as ofertas
    no lugar e devolve a mesma lista. Nunca derruba a coleta.
    """
    try:
        locais = locais_olx(html) if formato == 'olx' else {}
    except Exception:
        locais = {}
    for oferta in ofertas:
        if not isinstance(oferta, dict):
            continue
        try:
            _enriquecer_uma(oferta, formato, locais)
        except Exception:
            oferta['localizacao'] = limpar_texto(oferta.get('localizacao'))
            oferta.setdefault('cidade', None)
            oferta.setdefault('bairro', None)
            oferta['uf'] = None
    return ofertas
