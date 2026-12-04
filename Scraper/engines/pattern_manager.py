import itertools
import json
import os
import re
import string
from typing import Any, Dict, List


def _normalizar_numero(valor: Any) -> Any:
    """10000.0 -> 10000. Precos vem do SQLite como REAL; na URL o '.0'
    vira ruido ('_PriceRange_10000.0-80000.0', 'ps=10000.0')."""
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    return valor


def _slug(valor: Any) -> str:
    """'Mercedes Benz' -> 'mercedes-benz' (caminho de URL do ML)."""
    return re.sub(r'\s+', '-', str(valor or '').strip().lower())


def _campos_do_template(template: str) -> List[str]:
    return [campo for _, campo, _, _ in string.Formatter().parse(template) if campo]


class PatternManager:
    def __init__(self, patterns_file: str = 'config/site_patterns.json'):
        self.patterns = self._load_patterns(patterns_file)

    def _load_patterns(self, file_path: str) -> Dict[str, Any]:
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', file_path)
            config_path = os.path.normpath(config_path)
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return {"sites": {}}

    def get_site_pattern(self, site_name: str) -> Dict[str, Any]:
        return self.patterns["sites"].get(site_name, {})

    def get_all_sites(self) -> list:
        return list(self.patterns["sites"].keys())

    def build_search_url(self, site_name: str, params: Dict[str, Any]) -> str:
        """Primeira URL do bloco de busca (compatibilidade)."""
        urls = self.build_search_urls(site_name, params)
        return urls[0] if urls else ""

    def build_search_urls(self, site_name: str, params: Dict[str, Any]) -> List[str]:
        """URLs de busca de um bloco de parametros.

        `url_variants` ({slot: [valores]}) gera uma URL por combinacao — o ML
        cadastra a mesma van ora em carros-caminhonetes, ora em caminhoes, e
        uma categoria so perde anuncios (Daily: 1 vs 8 somando as duas).
        """
        pattern = self.get_site_pattern(site_name)
        if not pattern:
            return []

        query_params = self._montar_query_params(pattern, params)

        variants = pattern.get("url_variants") or {}
        slots = list(variants.keys())
        combinacoes = itertools.product(*(variants[s] for s in slots)) if slots else [()]

        urls = []
        for valores in combinacoes:
            slot_params = dict(query_params, **dict(zip(slots, valores)))
            url = self._formatar_url(pattern, slot_params)
            if url not in urls:
                urls.append(url)
        return urls

    def _montar_query_params(self, pattern: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
        query_params = {}

        if params.get("marca"):
            query_params["marca"] = params["marca"]

        if params.get("modelo"):
            query_params["modelo"] = params["modelo"]

        optional_params = ["ano_min", "ano_max", "preco_min", "preco_max", "localizacao"]
        for param in optional_params:
            if params.get(param):
                query_params[param] = _normalizar_numero(params[param])

        # Slots opcionais referenciados pelo template: preenche so quando o
        # padrao usa o placeholder (evita KeyError sem mudar os outros sites).
        # OLX 2026-11: o path {marca}/{modelo} so resolve o modelo em
        # minusculas e aceita ps=0/vazio como no-op; com q={modelo} a OLX caia
        # em busca generica de palavra-chave e IGNORAVA preco/ano silenciosamente.
        template_slots = (
            pattern.get("search_url", "") + "?" +
            pattern.get("variables_template", "") + "?" + pattern.get("query_template", "")
        )
        if "{modelo_path}" in template_slots:
            query_params["modelo_path"] = str(params.get("modelo") or "").lower()
        if "{modelo_slug}" in template_slots:
            query_params["modelo_slug"] = _slug(params.get("modelo"))
        if "{preco_min}" in template_slots and "preco_min" not in query_params:
            query_params["preco_min"] = 0

        # Segmentos opcionais (`optional_segments`): {nome: {template, defaults, slug}}.
        # O segmento so entra na URL se ALGUM campo do template veio nos
        # parametros; campos ausentes usam `defaults`. Sem nenhum -> "".
        # Ex.: ML '_YearRange_{ano_min}-{ano_max}' some quando o bloco nao tem ano.
        for nome, segmento in (pattern.get("optional_segments") or {}).items():
            template = segmento.get("template", "")
            campos = _campos_do_template(template)
            if not any(params.get(c) not in (None, "") for c in campos):
                query_params[nome] = ""
                continue
            valores = {}
            for campo in campos:
                valor = params.get(campo)
                if valor in (None, ""):
                    valor = (segmento.get("defaults") or {}).get(campo, "")
                valor = _normalizar_numero(valor)
                if segmento.get("slug") and isinstance(valor, str):
                    valor = _slug(valor)
                valores[campo] = valor
            query_params[nome] = template.format(**valores)

        return query_params

    def _formatar_url(self, pattern: Dict[str, Any], query_params: Dict[str, Any]) -> str:
        # Constrói a query string
        variables = pattern.get("variables_template", "").format(**query_params)
        query = pattern.get("query_template", "").format(**query_params)

        # Preenche a URL base
        url_template = pattern.get("search_url", "")
        url = url_template.format(variables=variables, query=query, **query_params)
        return url[:-1] if url.endswith("?") else url
