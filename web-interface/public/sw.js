// Service Worker for Push Notifications
const CACHE_NAME = 'buscador-veiculos-v1';
const API_BASE = 'http://localhost:8000';

// Install event
self.addEventListener('install', (event) => {
  console.log('Service Worker installing...');
  self.skipWaiting();
});

// Activate event
self.addEventListener('activate', (event) => {
  console.log('Service Worker activating...');
  event.waitUntil(self.clients.claim());
});

// Push event
self.addEventListener('push', (event) => {
  console.log('Push event received:', event);
  
  if (event.data) {
    const data = event.data.json();
    console.log('Push data:', data);
    
    // Avisos de sessao expirada trazem tag propria (nao sao cobertos por uma
    // notificacao de ofertas) e `renotify` no lembrete: mesma tag, mas toca de
    // novo. Sem tag no payload, tudo igual a antes ('new-offers').
    const extra = data.data || {};
    const options = {
      body: data.body,
      icon: data.icon || '/car-icon.svg',
      badge: data.badge || '/car-icon.svg',
      data: data.data,
      actions: [
        {
          action: 'view',
          title: extra.action_title || 'Ver Ofertas',
          icon: '/car-icon.svg'
        },
        {
          action: 'close',
          title: 'Fechar',
          icon: '/car-icon.svg'
        }
      ],
      requireInteraction: true,
      tag: extra.tag || 'new-offers',
      renotify: Boolean(extra.renotify)
    };
    
    event.waitUntil(
      self.registration.showNotification(data.title, options)
    );
  }
});

// Notification click event
self.addEventListener('notificationclick', (event) => {
  console.log('Notification clicked:', event);
  
  event.notification.close();
  
  if (event.action === 'view' || !event.action) {
    // Deep-link da notificacao (B-006): data.url aponta para
    // /?tab=ofertas&verificacao=X quando o push traz verificacao_id
    const targetUrl = (event.notification.data && event.notification.data.url) || '/';
    event.waitUntil(
      clients.matchAll({ type: 'window' }).then((clientList) => {
        // If app is already open, focus it
        for (const client of clientList) {
          if (client.url.includes('localhost:5173') && 'focus' in client) {
            // App aberto: navega para o deep-link dentro dele
            if ('navigate' in client) {
              return client.navigate(targetUrl).then(() => client.focus());
            }
            return client.focus();
          }
        }
        // Otherwise open new window
        if (clients.openWindow) {
          return clients.openWindow(targetUrl);
        }
      })
    );
  }
});

// Background sync for offline functionality
self.addEventListener('sync', (event) => {
  console.log('Background sync:', event.tag);
  
  if (event.tag === 'notification-subscription') {
    event.waitUntil(syncNotificationSubscription());
  }
});

async function syncNotificationSubscription() {
  try {
    // Get subscription from IndexedDB
    const subscription = await getStoredSubscription();
    if (subscription) {
      await fetch(`${API_BASE}/notifications/subscribe`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(subscription)
      });
    }
  } catch (error) {
    console.error('Sync failed:', error);
  }
}

function getStoredSubscription() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('buscador-veiculos', 1);
    
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result;
      const transaction = db.transaction(['subscriptions'], 'readonly');
      const store = transaction.objectStore('subscriptions');
      const getRequest = store.get('subscription');
      
      getRequest.onsuccess = () => resolve(getRequest.result);
      getRequest.onerror = () => reject(getRequest.error);
    };
    
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains('subscriptions')) {
        db.createObjectStore('subscriptions');
      }
    };
  });
}

