// Notification Service for Web UI
const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

// Endpoint GCM legado (descontinuado) — endpoints fcm.googleapis.com/fcm/send/
// ainda são os padrão do Chrome e são válidos
const LEGACY_GCM_ENDPOINT = 'android.googleapis.com/gcm/send/';

// Chave pública VAPID correspondente à VAPID_PRIVATE_KEY do backend (Scraper/.env)
const VAPID_PUBLIC_KEY = 'BPxNtTzrY4-CGSZ1ovtiT4-YLbL4YOpebgWT1kxTG2CXTxtx9YB15iYfQVZPvnGHy4rkkV51xE15BB7hWlZFKcc';

class NotificationService {
  constructor() {
    this.isSupported = 'Notification' in window && 'serviceWorker' in navigator;
    this.permission = Notification.permission;
    this.subscription = null;
  }

  async requestPermission() {
    if (!this.isSupported) {
      throw new Error('Notifications not supported');
    }

    if (this.permission === 'granted') {
      return true;
    }

    this.permission = await Notification.requestPermission();
    return this.permission === 'granted';
  }

  async subscribe() {
    if (!this.isSupported) {
      throw new Error('Push notifications not supported');
    }

    if (this.permission !== 'granted') {
      const granted = await this.requestPermission();
      if (!granted) {
        throw new Error('Notification permission denied');
      }
    }

    try {
      // Register service worker
      const registration = await navigator.serviceWorker.register('/sw.js');
      console.log('Service Worker registered:', registration);

      // Reutiliza a inscrição existente, a menos que esteja obsoleta
      let subscription = await registration.pushManager.getSubscription();

      if (subscription && this.isSubscriptionStale(subscription)) {
        // Inscrição com endpoint FCM legado ou com chave VAPID antiga:
        // descarta e cria uma nova para sincronizar com o backend
        const oldEndpoint = subscription.endpoint;
        console.warn('Inscrição obsoleta detectada, refazendo:', oldEndpoint);
        try {
          await subscription.unsubscribe();
        } catch (error) {
          console.warn('Falha ao cancelar inscrição antiga:', error);
        }
        // Remove a inscrição antiga do backend (best effort)
        await this.removeSubscriptionFromServer(oldEndpoint).catch(() => {});
        subscription = null;
      }

      if (!subscription) {
        subscription = await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: this.urlBase64ToUint8Array(VAPID_PUBLIC_KEY)
        });
      }

      console.log('Push subscription:', subscription);

      // Sempre sincroniza a inscrição atual do browser com o servidor
      // (o backend deduplica por endpoint)
      await this.sendSubscriptionToServer(subscription);

      this.subscription = subscription;
      await this.storeSubscription(subscription);
      
      return subscription;
    } catch (error) {
      console.error('Subscription failed:', error);
      throw error;
    }
  }

  async unsubscribe() {
    if (!this.subscription) {
      return;
    }

    try {
      // Unsubscribe from push manager
      await this.subscription.unsubscribe();

      // Remove from server
      const endpoint = this.subscription.endpoint;
      await this.removeSubscriptionFromServer(endpoint);

      // Remove from storage
      await this.removeStoredSubscription();
      
      this.subscription = null;
    } catch (error) {
      console.error('Unsubscribe failed:', error);
      throw error;
    }
  }

  async getSubscriptionStatus() {
    try {
      const registration = await navigator.serviceWorker.ready;
      let subscription = await registration.pushManager.getSubscription();
      
      // Inscrição com endpoint FCM legado ou chave VAPID antiga precisa ser refeita
      const needsResubscribe = !!subscription && this.isSubscriptionStale(subscription);

      // Garante que a inscrição atual do browser esteja registrada no backend
      if (subscription && !needsResubscribe) {
        await this.sendSubscriptionToServer(subscription).catch((error) => {
          console.warn('Falha ao sincronizar inscrição com o backend:', error);
        });
      }
      
      this.subscription = subscription;
      return {
        subscribed: !!subscription && !needsResubscribe,
        permission: this.permission,
        supported: this.isSupported,
        needsResubscribe
      };
    } catch (error) {
      console.error('Failed to get subscription status:', error);
      return {
        subscribed: false,
        permission: this.permission,
        supported: this.isSupported,
        needsResubscribe: false
      };
    }
  }

  /**
   * Detecta inscrições obsoletas: endpoint FCM legado (em descontinuação)
   * ou inscrição criada com uma chave VAPID diferente da atual.
   */
  isSubscriptionStale(subscription) {
    if (subscription.endpoint && subscription.endpoint.includes(LEGACY_GCM_ENDPOINT)) {
      return true;
    }

    const options = subscription.options || {};
    if (!options.applicationServerKey) {
      return false;
    }

    const current = this.urlBase64ToUint8Array(VAPID_PUBLIC_KEY);
    const existing = new Uint8Array(options.applicationServerKey);
    if (existing.length !== current.length) {
      return true;
    }
    for (let i = 0; i < current.length; ++i) {
      if (existing[i] !== current[i]) {
        return true;
      }
    }
    return false;
  }

  async sendSubscriptionToServer(subscription) {
    const response = await fetch(`${API_BASE}/notifications/subscribe`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(subscription.toJSON ? subscription.toJSON() : subscription)
    });

    if (!response.ok) {
      throw new Error('Failed to subscribe to notifications');
    }
  }

  async removeSubscriptionFromServer(endpoint) {
    const response = await fetch(`${API_BASE}/notifications/unsubscribe?endpoint=${encodeURIComponent(endpoint)}`, {
      method: 'DELETE'
    });

    if (!response.ok) {
      throw new Error('Failed to unsubscribe from notifications');
    }
  }

  async storeSubscription(subscription) {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open('buscador-veiculos', 1);
      
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const transaction = db.transaction(['subscriptions'], 'readwrite');
        const store = transaction.objectStore('subscriptions');
        // PushSubscription não é structured-cloneable → grava o POJO (toJSON)
        const putRequest = store.put(subscription.toJSON(), 'subscription');

        putRequest.onsuccess = () => resolve();
        putRequest.onerror = () => reject(putRequest.error);
      };
      
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains('subscriptions')) {
          db.createObjectStore('subscriptions');
        }
      };
    });
  }

  async removeStoredSubscription() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open('buscador-veiculos', 1);
      
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const transaction = db.transaction(['subscriptions'], 'readwrite');
        const store = transaction.objectStore('subscriptions');
        const deleteRequest = store.delete('subscription');
        
        deleteRequest.onsuccess = () => resolve();
        deleteRequest.onerror = () => reject(deleteRequest.error);
      };
      
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains('subscriptions')) {
          db.createObjectStore('subscriptions');
        }
      };
    });
  }

  urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding)
      .replace(/-/g, '+')
      .replace(/_/g, '/');

    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);

    for (let i = 0; i < rawData.length; ++i) {
      outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
  }

  // Test notification
  async sendTestNotification() {
    // Preferência: teste REAL via Web Push (backend envia para todas as inscrições)
    if (this.subscription && !this.isSubscriptionStale(this.subscription)) {
      const response = await fetch(`${API_BASE}/notifications/test`, {
        method: 'POST'
      });

      if (!response.ok) {
        throw new Error('Falha ao enviar notificação de teste via servidor');
      }

      return await response.json();
    }

    // Fallback local: exibe a notificação diretamente no browser.
    // O construtor `new Notification()` já exibe a notificação por si só
    // (não existe método show() na API).
    if (this.permission !== 'granted') {
      throw new Error('Notification permission not granted');
    }

    const notification = new Notification('Teste de Notificação', {
      body: 'Esta é uma notificação de teste do Buscador de Veículos',
      icon: '/car-icon.svg',
      badge: '/car-icon.svg'
    });

    console.log('Notificação local enviada:', notification);
    setTimeout(() => notification.close(), 5000);

    return { local: true };
  }
}

export default new NotificationService();
