import React, { useState, useEffect } from 'react';
import notificationService from '../services/notificationService';
import cronService from '../services/cronService';

const NotificationSettings = () => {
  const [notificationStatus, setNotificationStatus] = useState({
    subscribed: false,
    permission: 'default',
    supported: true
  });
  const [cronStatus, setCronStatus] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    loadStatus();
  }, []);

  const loadStatus = async () => {
    try {
      const [notifStatus, cronStatus] = await Promise.all([
        notificationService.getSubscriptionStatus(),
        cronService.updateStatus()
      ]);
      
      setNotificationStatus(notifStatus);
      setCronStatus(cronStatus);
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

  const handleStartCron = async (cronExpression) => {
    setLoading(true);
    setError('');
    setSuccess('');

    try {
      await cronService.startSchedule(cronExpression);
      setSuccess('Agendamento automático iniciado!');
      await loadStatus();
    } catch (error) {
      console.error('Start cron failed:', error);
      setError('Erro ao iniciar agendamento: ' + error.message);
    } finally {
      setLoading(false);
    }
  };

  const handleStopCron = async () => {
    setLoading(true);
    setError('');
    setSuccess('');

    try {
      await cronService.stopSchedule();
      setSuccess('Agendamento automático parado!');
      await loadStatus();
    } catch (error) {
      console.error('Stop cron failed:', error);
      setError('Erro ao parar agendamento: ' + error.message);
    } finally {
      setLoading(false);
    }
  };

  const formatDate = (date) => {
    if (!date) return 'Nunca';
    return new Date(date).toLocaleString('pt-BR');
  };

  const getNextRunTime = () => {
    if (!cronStatus || !cronStatus.jobs || cronStatus.jobs.length === 0) {
      return 'Nenhum agendamento ativo';
    }
    
    const job = cronStatus.jobs[0];
    return job.next_run ? formatDate(job.next_run) : 'Não disponível';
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

      {/* Cron Status */}
      <div style={{ marginBottom: '24px' }}>
        <h3>Agendamento Automático</h3>
        <div style={{ marginBottom: '16px' }}>
          <p><strong>Status:</strong> {cronStatus?.running ? '✅ Ativo' : '❌ Inativo'}</p>
          <p><strong>Executando:</strong> {cronStatus?.is_scraping ? '🔄 Sim' : '⏸️ Não'}</p>
          <p><strong>Última execução:</strong> {formatDate(cronStatus?.last_scrape)}</p>
          <p><strong>Próxima execução:</strong> {getNextRunTime()}</p>
        </div>

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '16px' }}>
          {!cronStatus?.running ? (
            <button
              onClick={() => handleStartCron('0 */2 * * *')}
              disabled={loading}
              className="btn primary"
            >
              Iniciar (A cada 2h)
            </button>
          ) : (
            <button
              onClick={handleStopCron}
              disabled={loading}
              className="btn secondary"
            >
              Parar Agendamento
            </button>
          )}
        </div>

        {/* Cron Presets */}
        {!cronStatus?.running && (
          <div>
            <h4>Opções de Agendamento:</h4>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '8px' }}>
              {cronService.constructor.getCronPresets().map((preset) => (
                <button
                  key={preset.value}
                  onClick={() => handleStartCron(preset.value)}
                  disabled={loading}
                  className="btn secondary"
                  style={{ fontSize: '12px', padding: '8px' }}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Statistics */}
      <div>
        <h3>Estatísticas</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '16px' }}>
          <div className="stat-card">
            <h4>Total de Ofertas</h4>
            <p style={{ fontSize: '24px', fontWeight: 'bold', color: '#2c5aa0' }}>
              {cronStatus?.last_count || 0}
            </p>
          </div>
          <div className="stat-card">
            <h4>Execuções</h4>
            <p style={{ fontSize: '24px', fontWeight: 'bold', color: '#2c5aa0' }}>
              {cronStatus?.jobs?.[0]?.name ? 'Ativo' : 'Inativo'}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default NotificationSettings;


