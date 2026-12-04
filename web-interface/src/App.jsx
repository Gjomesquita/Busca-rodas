import React, { useState, useEffect, useRef } from 'react';
import BuscaAvulsa from './components/BuscaAvulsa';
import MonitoramentosPanel from './components/MonitoramentosPanel';
import NotificationSettings from './components/NotificationSettings';
import AvisoFontes from './components/AvisoFontes';
import useEstadoFontes from './hooks/useEstadoFontes';
import { tituloDaAba } from './utils/fontes';
import './App.css';

function App() {
  // Sessao expirada de uma fonte: faixa fixa + alerta no titulo da aba
  const fontes = useEstadoFontes();
  const tituloBase = useRef(document.title);
  useEffect(() => {
    document.title = tituloDaAba(tituloBase.current, fontes);
  }, [fontes]);

  // Abas (desenho de monitoramentos §6): Buscar (Busca Avulsa) e Monitoramentos
  const [activeTab, setActiveTab] = useState('search');
  const [monitoramentoId, setMonitoramentoId] = useState(null);
  const [excluidosDeepLink, setExcluidosDeepLink] = useState(false);

  useEffect(() => {
    // Deep-link do push (B-018): /?tab=monitoramentos&monitoramento=ID[&excluidos=1]
    // Push antigo (?tab=ofertas...) cai no painel, pois a aba Ofertas global saiu.
    const params = new URLSearchParams(window.location.search);
    const tab = params.get('tab');
    if (tab === 'monitoramentos' || tab === 'ofertas') {
      setActiveTab('monitoramentos');
      const id = Number(params.get('monitoramento'));
      if (Number.isInteger(id) && id > 0) {
        setMonitoramentoId(id);
        setExcluidosDeepLink(Boolean(params.get('excluidos')));
      }
    }
  }, []);

  const selecionarMonitoramento = (id) => {
    setMonitoramentoId(id);
    setExcluidosDeepLink(false);
    // Mantem a URL coerente (e limpa o deep-link ao voltar ao painel)
    const url = id ? `?tab=monitoramentos&monitoramento=${id}` : window.location.pathname;
    window.history.replaceState({}, '', url);
  };

  const irParaAba = (aba) => {
    setActiveTab(aba);
    if (aba === 'monitoramentos') selecionarMonitoramento(null);
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>🔍 Busca de Veículos</h1>
        <div className="header-tabs">
          <button
            className={`tab-button ${activeTab === 'search' ? 'active' : ''}`}
            onClick={() => irParaAba('search')}
          >
            🔍 Buscar
          </button>
          <button
            className={`tab-button ${activeTab === 'monitoramentos' ? 'active' : ''}`}
            onClick={() => irParaAba('monitoramentos')}
          >
            📡 Monitoramentos
          </button>
          <button
            className={`tab-button ${activeTab === 'notifications' ? 'active' : ''}`}
            onClick={() => irParaAba('notifications')}
          >
            🔔 Notificações
          </button>
        </div>
      </header>

      <AvisoFontes fontes={fontes} />

      <main className="app-main">
        {activeTab === 'search' && <BuscaAvulsa />}

        {activeTab === 'monitoramentos' && (
          <MonitoramentosPanel
            selecionadoId={monitoramentoId}
            onSelecionar={selecionarMonitoramento}
            excluidosInicial={excluidosDeepLink}
          />
        )}

        {activeTab === 'notifications' && (
          <section>
            <NotificationSettings />
          </section>
        )}
      </main>
    </div>
  );
}

export default App;
