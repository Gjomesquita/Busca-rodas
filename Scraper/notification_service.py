import json
import os
from typing import List, Dict, Any, Optional
from pywebpush import webpush, WebPushException
import logging

logger = logging.getLogger(__name__)

class NotificationService:
    def __init__(self):
        self.subscriptions_file = os.path.join(os.path.dirname(__file__), 'subscriptions.json')
        self.subscriptions = self._load_subscriptions()
    
    def _load_subscriptions(self) -> List[Dict[str, Any]]:
        """Load push notification subscriptions from file"""
        try:
            if os.path.exists(self.subscriptions_file):
                with open(self.subscriptions_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Error loading subscriptions: {e}")
        return []
    
    def _save_subscriptions(self):
        """Save push notification subscriptions to file"""
        try:
            with open(self.subscriptions_file, 'w', encoding='utf-8') as f:
                json.dump(self.subscriptions, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Error saving subscriptions: {e}")
    
    def add_subscription(self, subscription: Dict[str, Any]) -> bool:
        """Add a new push notification subscription"""
        try:
            # Check if subscription already exists
            endpoint = subscription.get('endpoint', '')
            for sub in self.subscriptions:
                if sub.get('endpoint') == endpoint:
                    return True  # Already exists
            
            self.subscriptions.append(subscription)
            self._save_subscriptions()
            logger.info(f"Added new subscription: {endpoint}")
            return True
        except Exception as e:
            logger.error(f"Error adding subscription: {e}")
            return False
    
    def remove_subscription(self, endpoint: str) -> bool:
        """Remove a push notification subscription"""
        try:
            self.subscriptions = [sub for sub in self.subscriptions if sub.get('endpoint') != endpoint]
            self._save_subscriptions()
            logger.info(f"Removed subscription: {endpoint}")
            return True
        except Exception as e:
            logger.error(f"Error removing subscription: {e}")
            return False
    
    def send_notification(self, title: str, body: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
        """Send push notification to all subscribed users. Returns a summary of the send."""
        summary = {"total": len(self.subscriptions), "sent": 0, "failed": 0, "removed": 0}
        if not self.subscriptions:
            logger.info("No subscriptions to send notifications to")
            return summary
        
        payload = {
            "title": title,
            "body": body,
            "icon": "/car-icon.svg",
            "badge": "/car-icon.svg",
            "data": data or {}
        }
        
        failed_subscriptions = []
        
        for subscription in self.subscriptions:
            try:
                webpush(
                    subscription_info=subscription,
                    data=json.dumps(payload),
                    vapid_private_key=os.getenv('VAPID_PRIVATE_KEY', ''),
                    vapid_claims={
                        "sub": "mailto:admin@buscador-veiculos.com"
                    }
                )
                summary["sent"] += 1
                logger.info(f"Notification sent to {subscription.get('endpoint', 'unknown')}")
            except WebPushException as e:
                summary["failed"] += 1
                logger.error(f"Failed to send notification: {e}")
                # NOTE: e.response is falsy for HTTP >= 400 (requests.Response.__bool__),
                # so compare with `is not None` instead of truthiness
                if e.response is not None and e.response.status_code in [410, 404]:
                    # Subscription is no longer valid
                    failed_subscriptions.append(subscription)
            except Exception as e:
                summary["failed"] += 1
                logger.error(f"Unexpected error sending notification: {e}")
        
        # Remove failed subscriptions
        for failed_sub in failed_subscriptions:
            if self.remove_subscription(failed_sub.get('endpoint', '')):
                summary["removed"] += 1
        
        return summary
    
    @staticmethod
    def _formatar_preco(preco: Any) -> str:
        """'R$ 129.900,00'; oferta sem preco (None/0/invalido) nao derruba o push."""
        try:
            valor = float(preco)
        except (TypeError, ValueError):
            return "Preço não informado"
        if valor <= 0:
            return "Preço não informado"
        return f"R$ {valor:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')


    def send_fonte_alert(self, tipo: str, rotulo: str, motivo: Optional[str] = None,
                         horas: Optional[float] = None) -> Dict[str, int]:
        """Push de sessao expirada de uma Fonte (ex.: Mercado Livre).

        tipo='expirada': aviso unico do episodio; tipo='lembrete': reforco
        depois de `horas` sem renovar. Mesma `tag` nos dois — o lembrete
        substitui o aviso (renotify) em vez de empilhar — e distinta da tag
        de ofertas, para nunca ser coberta por uma notificacao de novidades.
        O service worker mantem o aviso na tela ate o usuario dispensar.
        """
        if tipo == 'lembrete':
            quando = f" há {int(horas)} h" if horas and horas >= 1 else ""
            title = f"⚠️ {rotulo} ainda pausado — sessão expirada{quando}"
        else:
            title = f"⚠️ Sessão do {rotulo} expirou"
        body = (f"As buscas no {rotulo} estão pausadas até você renovar a sessão. "
                "No PC, rode: python ml_sessao.py login")
        data = {
            "type": "fonte_sessao",
            "tag": f"sessao-{rotulo.lower().replace(' ', '-')}",
            "renotify": tipo == 'lembrete',
            "action_title": "Ver aviso",
            "url": "/",
        }
        if motivo:
            data["motivo"] = motivo[:200]
        return self.send_notification(title, body, data)

    def send_new_offers_notification(self, new_offers: List[Dict[str, Any]], verificacao_id: Optional[int] = None,
                                     tipo: str = 'novidade',
                                     titulo_monitoramento: Optional[str] = None,
                                     monitoramento_id: Optional[int] = None):
        """Send notification about new vehicle offers.

        verificacao_id vai no payload para o deep-link da aba Ofertas
        (?tab=ofertas&verificacao=X) — design B-006.

        tipo='reaparecido' (B-014): copy e deep-link proprios — abre o modo
        Excluidos da aba Ofertas, onde o anuncio que voltou esta visivel
        (o deep-link por verificacao listaria so descobridora=1, que o
        reaparecido nao e).
        """
        if not new_offers:
            return

        count = len(new_offers)
        if tipo == 'reaparecido':
            title = f"🔁 {count} anúncio(s) excluído(s) voltou(aram)!"
        elif titulo_monitoramento:
            # B-018: push daquele Monitoramento — copy com o titulo dele
            title = f"🚗 {count} novidade(s) em '{titulo_monitoramento}'!"
        else:
            title = f"🚗 {count} nova(s) oferta(s) encontrada(s)!"
        
        # Create body with sample offers
        sample_offers = new_offers[:3]  # Show first 3 offers
        body_lines = []
        for offer in sample_offers:
            price_str = self._formatar_preco(offer.get('preco'))
            body_lines.append(f"• {offer.get('titulo') or 'N/A'} - {price_str}")
        
        body = "\n".join(body_lines)
        if count > 3:
            body += f"\n... e mais {count - 3} oferta(s)"
        
        data = {
            "type": "new_offers" if tipo != "reaparecido" else "reappeared",
            "count": count,
            "offers": new_offers[:5]  # Include first 5 offers in data
        }
        if monitoramento_id is not None:
            # B-018 (Fase 4): deep-link abre a lista do PROPRIO Monitoramento.
            # Reaparecido abre direto no modo Excluidos dele (QA #1) — unico
            # lugar onde o anuncio que voltou fica visivel.
            data["url"] = f"/?tab=monitoramentos&monitoramento={monitoramento_id}"
            if tipo == 'reaparecido':
                data["url"] += "&excluidos=1"
            if verificacao_id is not None:
                data["verificacao_id"] = verificacao_id
        elif tipo == 'reaparecido':
            # QA #1: deep-link abre o modo Excluidos (unico lugar onde o
            # reaparecido fica visivel — listar_anuncios(excluido=True))
            data["url"] = "/?tab=ofertas&excluidos=1"
        elif verificacao_id is not None:
            # Deep-link: front abre a aba Ofertas filtrada e marca como Vista
            data["verificacao_id"] = verificacao_id
            data["url"] = f"/?tab=ofertas&verificacao={verificacao_id}"
        if monitoramento_id is not None:
            # B-018: payload identifica o Monitoramento dono
            data["monitoramento_id"] = monitoramento_id
            if titulo_monitoramento:
                data["monitoramento_titulo"] = titulo_monitoramento
        
        self.send_notification(title, body, data)

