import json
import os
import hashlib
from typing import List, Dict, Any, Set
from datetime import datetime

class DifferenceDetector:
    def __init__(self):
        self.results_dir = os.path.join(os.path.dirname(__file__), 'results')
        self.history_file = os.path.join(self.results_dir, 'scrape_history.json')
        self.history = self._load_history()
    
    def _load_history(self) -> Dict[str, Any]:
        """Load scraping history"""
        try:
            if os.path.exists(self.history_file):
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            print(f"Error loading history: {e}")
        return {
            "last_scrape": None,
            "last_hash": None,
            "last_count": 0,
            "scrape_timestamps": []
        }
    
    def _save_history(self):
        """Save scraping history"""
        try:
            os.makedirs(self.results_dir, exist_ok=True)
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error saving history: {e}")
    
    def _create_offer_hash(self, offer: Dict[str, Any]) -> str:
        """Create a unique hash for an offer based on key fields"""
        # `or ''`: a chave pode existir com valor None (ex.: localizacao
        # vazia apos a limpeza da coleta) e o join exige strings
        key_fields = [
            offer.get('titulo') or '',
            offer.get('link') or '',
            offer.get('site') or '',
            str(offer.get('preco', 0)),
            offer.get('localizacao') or ''
        ]
        hash_string = '|'.join(key_fields)
        return hashlib.md5(hash_string.encode('utf-8')).hexdigest()
    
    def _get_offer_hashes(self, offers: List[Dict[str, Any]]) -> Set[str]:
        """Get set of hashes for all offers"""
        return {self._create_offer_hash(offer) for offer in offers}
    
    def detect_new_offers(self, current_offers: List[Dict[str, Any]], update_history: bool = True) -> List[Dict[str, Any]]:
        """Detect new offers by comparing with previous scrape"""
        current_hashes = self._get_offer_hashes(current_offers)
        
        # If this is the first scrape, no new offers
        if not self.history.get('last_hash'):
            if update_history:
                self._update_history(current_offers)
            return []
        
        # Get previous hashes
        previous_hashes = set(self.history.get('last_hash', []))
        
        # Find new offers
        new_hashes = current_hashes - previous_hashes
        new_offers = []
        
        for offer in current_offers:
            offer_hash = self._create_offer_hash(offer)
            if offer_hash in new_hashes:
                new_offers.append(offer)
        
        # Update history
        if update_history:
            self._update_history(current_offers)
        
        return new_offers
    
    def _update_history(self, offers: List[Dict[str, Any]]):
        """Update scraping history"""
        current_hashes = list(self._get_offer_hashes(offers))
        
        self.history.update({
            "last_scrape": datetime.now().isoformat(),
            "last_hash": current_hashes,
            "last_count": len(offers),
            "scrape_timestamps": self.history.get("scrape_timestamps", []) + [datetime.now().isoformat()]
        })
        
        # Keep only last 100 timestamps
        if len(self.history["scrape_timestamps"]) > 100:
            self.history["scrape_timestamps"] = self.history["scrape_timestamps"][-100:]
        
        self._save_history()
    
    def get_scrape_stats(self) -> Dict[str, Any]:
        """Get scraping statistics"""
        return {
            "last_scrape": self.history.get("last_scrape"),
            "last_count": self.history.get("last_count", 0),
            "total_scrapes": len(self.history.get("scrape_timestamps", [])),
            "scrape_timestamps": self.history.get("scrape_timestamps", [])[-10:]  # Last 10 scrapes
        }
    
    def get_offer_statistics(self, offers: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get statistics about current offers"""
        if not offers:
            return {
                "total_offers": 0,
                "sites": {},
                "price_range": {"min": 0, "max": 0, "avg": 0},
                "locations": {}
            }
        
        # Count by site
        sites = {}
        locations = {}
        prices = []
        
        for offer in offers:
            site = offer.get('site', 'Unknown')
            location = offer.get('localizacao', 'Unknown')
            price = offer.get('preco', 0)
            
            sites[site] = sites.get(site, 0) + 1
            locations[location] = locations.get(location, 0) + 1
            
            if price > 0:
                prices.append(price)
        
        # Price statistics
        price_stats = {"min": 0, "max": 0, "avg": 0}
        if prices:
            price_stats = {
                "min": min(prices),
                "max": max(prices),
                "avg": sum(prices) / len(prices)
            }
        
        return {
            "total_offers": len(offers),
            "sites": sites,
            "price_range": price_stats,
            "locations": dict(sorted(locations.items(), key=lambda x: x[1], reverse=True)[:10])  # Top 10 locations
        }

