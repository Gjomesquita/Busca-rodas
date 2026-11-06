import React, { useState, useMemo } from 'react';
import FilterBar from './components/FilterBar';
import ResultsGrid from './components/ResultsGrid';
import ParametersForm from './components/ParametersForm';
import NotificationSettings from './components/NotificationSettings';
import OffersTable from './components/OffersTable';
import { filterAndSortResults } from './utils/formatters';
import './App.css';

const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

function App() {
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [activeTab, setActiveTab] = useState('search');
  const [verificacaoDeepLink, setVerificacaoDeepLink] = useState(null);
  const [excluidosDeepLink, setExcluidosDeepLink] = useState(false);
  const [filters, setFilters] = useState({
    search: '',
    site: '',
    location: '',
    minPrice: '',
    maxPrice: '',
    sortBy: 'preco',
    sortOrder: 'asc'
  });

  const searchOffers = async () => {
    setLoading(true);
    setResults([]);
    try {
      await fetch(`${API_BASE}/scrape`, { method: 'POST' });

      await loadAndSetResults();
    } catch (error) {
      console.error('Erro ao carregar resultados:', error);
    } finally {
      setLoading(false);
    }
  };

  const loadAndSetResults = async () => {
    try {
      const response = await fetch(`${API_BASE}/results`);
      if (response.ok) {
        const data = await response.json();
        setResults(Array.isArray(data) ? data : []);
      }
    } catch (error) {
      console.error('Erro ao carregar resultados iniciais:', error);
    }
  };

  React.useEffect(() => {
    loadAndSetResults();

    // Deep-link da notificacao (B-006): /?tab=ofertas&verificacao=X
    const params = new URLSearchParams(window.location.search);
    const verificacao = params.get('verificacao');
    const excluidos = params.get('excluidos');
    if (params.get('tab') === 'ofertas' && verificacao) {
      setActiveTab('ofertas');
      setVerificacaoDeepLink(Number(verificacao));
    } else if (params.get('tab') === 'ofertas' && excluidos) {
      // Push de reaparicao (B-014/QA#1): abre o modo Excluidos
      setActiveTab('ofertas');
      setExcluidosDeepLink(true);
    }
  }, []);

  const filteredResults = useMemo(() => {
    return filterAndSortResults(results, filters);
  }, [results, filters]);

  const websiteOptions = Array.from(
    new Set(results.map(result => result.site).filter(Boolean))
  );
  const filterOptions = {
    websiteOptions: new Map([
      ["", "Todos os sites"],
      ...websiteOptions.map(site => [site, site])
    ])
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>🔍 Busca de Veículos</h1>
        <div className="header-tabs">
          <button 
            className={`tab-button ${activeTab === 'search' ? 'active' : ''}`}
            onClick={() => setActiveTab('search')}
          >
            🔍 Buscar
          </button>
          <button 
            className={`tab-button ${activeTab === 'settings' ? 'active' : ''}`}
            onClick={() => setActiveTab('settings')}
          >
            ⚙️ Configurações
          </button>
          <button 
            className={`tab-button ${activeTab === 'notifications' ? 'active' : ''}`}
            onClick={() => setActiveTab('notifications')}
          >
            🔔 Notificações
          </button>
          <button 
            className={`tab-button ${activeTab === 'ofertas' ? 'active' : ''}`}
            onClick={() => { setActiveTab('ofertas'); setVerificacaoDeepLink(null); setExcluidosDeepLink(false); }}
          >
            📋 Ofertas
          </button>
        </div>
        {activeTab === 'search' && (
          loading ? (
            <span className="loading-spinner">Carregando...</span>
          ) : (
            <button
              onClick={searchOffers}
              className="load-button"
              disabled={loading}
            >
              🗘 Buscar Agora
            </button>
          )
        )}
      </header>

      <main className="app-main">
        {activeTab === 'search' && (
          <>
            <section>
              <ParametersForm onSaved={() => { /* Parameters saved */ }} />
            </section>

            <FilterBar filterOptions={filterOptions} filters={filters} onFilterChange={setFilters} />
            
            <div className="results-info">
              <p>
                {filteredResults.length} resultado(s) encontrado(s) • 
                Ordenado por: {filters.sortBy} {filters.sortOrder === 'asc' ? '↑' : '↓'}
              </p>
            </div>
            
            <ResultsGrid results={filteredResults} loading={loading} />
          </>
        )}

        {activeTab === 'ofertas' && (
          <section>
            <OffersTable
              verificacaoId={verificacaoDeepLink}
              excluidosInicial={excluidosDeepLink}
              onLimparFiltro={() => {
                setVerificacaoDeepLink(null);
                window.history.replaceState({}, '', window.location.pathname);
              }}
            />
          </section>
        )}

        {activeTab === 'settings' && (
          <section>
            <ParametersForm onSaved={() => { /* Parameters saved */ }} />
          </section>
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