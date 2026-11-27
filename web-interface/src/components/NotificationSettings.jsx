import React, { useState, useEffect } from 'react';
import notificationService from '../services/notificationService';

const NotificationSettings = () => {
  const [notificationStatus, setNotificationStatus] = useState({
    subscribed: false,
    permission: 'default',
    supported: true
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    loadStatus();
  }, []);

  const loadStatus = async () => {
    try {
      setNotificationStatus(await notificationService.getSubscriptionStatus());
    } catch (error) {
      console.error('Failed to load status:', error);
      setError('Erro ao carregar status');
    }
  };

  const handleSubscribe = async () => {
    setLoading(true);
    setError('');
    setSuccess('');

    try {
      await notificationService.subscribe();
      setSuccess('Notificações ativadas com sucesso!');
      await loadStatus();
    } catch (error) {
      console.error('Subscription failed:', error);
      setError('Erro ao ativar notificações: ' + error.message);
    } finally {
      setLoading(false);
    }
  };

  const handleUnsubscribe = async () => {
    setLoading(true);
    setError('');
    setSuccess('');

    try {
      await notificationService.unsubscribe();
      setSuccess('Notificações desativadas com sucesso!');
      await loadStatus();
    } catch (error) {
      console.error('Unsubscribe failed:', error);
      setError('Erro ao desativar notificações: ' + error.message);
    } finally {
      setLoading(false);
    }
  };

  const handleTestNotification = async () => {
    try {
      await notificationService.sendTestNotification();
      setSuccess('Notificação de teste enviada!');
    } catch (error) {
      setError('Erro ao enviar notificação de teste: ' + error.message);
    }
  };

  return (
    <div className="card">
      <div className="card-header">
        <h2>🔔 Configurações de Notificação</h2>
      </div>

      {error && (
        <div className="error" style={{ marginBottom: '16px' }}>
          {error}
        </div>
      )}

      {success && (
        <div className="success" style={{ marginBottom: '16px', color: 'green' }}>
          {success}
        </div>
      )}

      {/* Notification Status */}
      <div style={{ marginBottom: '24px' }}>
        <h3>Status das Notificações</h3>
        <div style={{ marginBottom: '16px' }}>
          <p><strong>Suporte:</strong> {notificationStatus.supported ? '✅ Suportado' : '❌ Não suportado'}</p>
          <p><strong>Permissão:</strong> {
            notificationStatus.permission === 'granted' ? '✅ Concedida' :
            notificationStatus.permission === 'denied' ? '❌ Negada' :
            '⚠️ Não solicitada'
          }</p>
          <p><strong>Inscrição:</strong> {notificationStatus.subscribed ? '✅ Ativa' : '❌ Inativa'}</p>
        </div>

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          {!notificationStatus.subscribed ? (
            <button
              onClick={handleSubscribe}
              disabled={loading || !notificationStatus.supported}
              className="btn primary"
            >
              Ativar Notificações
            </button>
          ) : (
            <>
              <button
                onClick={handleUnsubscribe}
                disabled={loading}
                className="btn secondary"
              >
                Desativar Notificações
              </button>
              <button
                onClick={handleTestNotification}
                disabled={loading}
                className="btn secondary"
              >
                Testar Notificação
              </button>
            </>
          )}
        </div>
      </div>

      <p style={{ color: '#666', fontSize: '14px' }}>
        A frequência e o envio de notificações são configurados em cada Monitoramento
        (aba 📡 Monitoramentos). Aqui você ativa o recebimento neste dispositivo.
      </p>
    </div>
  );
};

export default NotificationSettings;


