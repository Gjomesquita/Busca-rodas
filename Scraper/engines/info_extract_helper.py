import re
import random
import hashlib
import time
from typing import Dict, Any, Optional

class InfoExtractHelper:
       
    def _extract_info(self, container, pattern):
        try:
            carInfo = {
                'titulo': self._extract_with_fallback(container, pattern, 'title'),
                'link': self._extract_link(container, pattern),
                'preco': self._extract_price_with_fallback(container, pattern),
                'localizacao': self._extract_with_fallback(container, pattern, 'location'),
                'imagem': self._extract_image(container, pattern),
                'detalhes': self._extract_details(container, pattern),
                'data_leilao': self._extract_with_fallback(container, pattern, 'data_leilao'),
            }
            return carInfo
                
        except Exception as e:
            return None

    
    def _extract_link(self, container, pattern: Dict[str, Any]) -> str:
        """Extrai link"""
        selector = pattern["selectors"].get("link", "a[href]")
        element = container.select_one(selector) or container
        if element and element.has_attr('href'):
            href = element['href']
            base_url = pattern.get("base_url", "")
            if href.startswith('/'):
                return base_url + href
            elif href.startswith('http'):
                return href
            else:
                return base_url + '/' + href
        return "#"
    
    def _extract_details(self, container, pattern: Dict[str, Any]) -> Dict[str, Any]:
        """Extrai detalhes específicos de forma genérica"""
        details = {}
        
        # Tenta extrair container de detalhes
        try:
            if not pattern["selectors"].get("details", ""):
                return details
            details_container = container.select_one(pattern["selectors"].get("details", ""))
            if not details_container:
                return details
            
            # Estratégia 1: Extrai itens individuais de detalhe (OLX)
            detail_items = details_container.select(pattern["selectors"].get("detail_items", ""))
            for item in detail_items:
                text = item.get_text(strip=True)
                if text:
                    # Tenta identificar o tipo de detalhe baseado no conteúdo
                    detail_type = self._identify_detail_type(text, pattern)
                    if detail_type:
                        details[detail_type] = text
            
            # Estratégia 2: Extrai texto completo dos detalhes
            if not details:
                full_details = details_container.get_text(" | ", strip=True)
                if full_details:
                    details['geral'] = full_details
            
            return details
        except Exception as e:
            return None

    def _identify_detail_type(self, text: str, pattern: Dict[str, Any]) -> Optional[str]:
        """Identifica o tipo de detalhe baseado no conteúdo do texto"""
        text_lower = text.lower()
        
        # Verifica mapeamento específico do site
        detail_fields = pattern.get("detail_fields", {})
        for field_key, field_terms in detail_fields.items():
            if isinstance(field_terms, str):
                if field_terms.lower() in text_lower:
                    return field_key
            elif isinstance(field_terms, list):
                for term in field_terms:
                    if term.lower() in text_lower:
                        return field_key
        
        # Fallback: identificação genérica
        if any(term in text_lower for term in ['km', 'quilômetros', 'kilometros', 'rodados']):
            return 'km'
        elif any(term in text_lower for term in ['cor', 'color', 'pintura']):
            return 'cor'
        elif any(term in text_lower for term in ['motor', 'cc', 'cilindros', '1.0', '2.0']):
            return 'motor'
        elif any(term in text_lower for term in ['portas', 'porta', 'door']):
            return 'portas'
        elif any(term in text_lower for term in ['câmbio', 'cambio', 'automático', 'manual']):
            return 'cambio'
        elif any(term in text_lower for term in ['ano', 'modelo', 'fabricação']):
            return 'ano'
        
        return None

    def _extract_image(self, container, pattern: Dict[str, Any]) -> str:
        """Extrai imagem"""
        try:
            selector = pattern["selectors"].get("image", "img[src]")
            element = container.select_one(selector)
            imageLink = element['data-src'] if element and element.has_attr('data-src') else element['src'] if element and element.has_attr('src') else ""
            if (imageLink is None or imageLink == ""):
                # Fallback: <source srcset> dentro de <picture> (OLX usa <picture><source srcset=...>)
                source = container.select_one("picture source[srcset]")
                if source and source.has_attr('srcset'):
                    return source['srcset'].strip()
                if element is None:
                    return ""
                style = element['style']
                match = re.search(r"url\(['\"]([^'\"]+)['\"]\)", style)
                return match.group(1) if match else ""
            return imageLink
        except Exception as e:
            return None

    def _extract_with_fallback(self, container, pattern: Dict[str, Any], field: str) -> str:
        """Extrai texto com estratégia de fallback - Versão Melhorada"""
        selectors = pattern["selectors"].get(field, "").split(", ")
        for selector in selectors:
            if selector and selector.strip():
                try:
                    element = container.select_one(selector.strip())
                    if element:
                        text = element.get_text(strip=True)
                        if text and text != '':
                            return text
                except Exception as e:
                    continue
        
        # Fallback strategies específicas para o campo
        if field in pattern.get("fallback_strategies", {}):
            result = self._apply_fallback_strategies(container, pattern["fallback_strategies"][field])
            if result:
                return result
        
        return None

    def _extract_price_with_fallback(self, container, pattern: Dict[str, Any]) -> Optional[float]:
        """Preco numerico do card; None quando ausente ou sem digitos.

        Card sem preco (ou "Consulte") e valido: a oferta segue sem preco
        em vez de derrubar a extracao do card.
        """
        price_text = self._extract_with_fallback(container, pattern, 'price')
        if not price_text:
            return None

        # "R$ 129.900,50" -> "129900"
        price_string = re.sub(r'[^\d,.]', '', price_text).replace('.', '').split(',')[0]
        if not price_string:
            return None
        try:
            return float(price_string)
        except ValueError:
            return None

    def _apply_fallback_strategies(self, container, strategies) -> Optional[str]:
        """Primeiro texto nao vazio entre as estrategias `{"selector": ...}`."""
        for strategy in strategies or []:
            if not isinstance(strategy, dict) or not strategy.get("selector"):
                continue
            try:
                element = container.select_one(strategy["selector"])
            except Exception:
                continue
            if element:
                text = element.get_text(strip=True)
                if text:
                    return text
        return None