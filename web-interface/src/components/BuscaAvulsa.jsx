import React, { useMemo, useState } from 'react';
import ParametrosEditor, { PARAMETRO_VAZIO, limparParametros } from './ParametrosEditor';
import FilterBar from './FilterBar';
import ResultsGrid from './ResultsGrid';
import { buscaAvulsa } from '../services/monitoramentosService';
import { filterAndSortResults } from '../utils/formatters';

/**
 * Aba Buscar = Busca Avulsa (B-025): parâmetros digitados na hora, NÃO grava
 * nada — os resultados vivem só nesta sessão (estado local do componente).
 */
export default function BuscaAvulsa() {
  const [linhas, setLinhas] = useState([{ ...PARAMETRO_VAZIO }]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [results, setResults] = useState(null); // null = ainda nao buscou
  const [filters, setFilters] = useState({
    search: '', site: '', location: '', minPrice: '', maxPrice: '',
    sortBy: 'preco', sortOrder: 'asc'
  });

  const buscar = async () => {
    const parametros = limparParametros(linhas);
    if (parametros.length === 0) {
      setError('Informe ao menos um parâmetro com modelo.');
      return;
    }
    setLoading(true);
    setError('');
    setResults([]);
    try {
      const data = await buscaAvulsa(parametros);
      setResults(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e.message);
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  const filtrados = useMemo(
    () => filterAndSortResults(results || [], filters),
    [results, filters]
  );

  const filterOptions = {
    websiteOptions: new Map([
      ['', 'Todos os sites'],
      ...Array.from(new Set((results || []).map(r => r.site).filter(Boolean))).map(s => [s, s])
    ])
  };

  return (
    <>
      <div className="card">
        <div className="card-header">
          <h3 style={{ margin: 5 }}>Busca Avulsa</h3>
        </div>
        <div className="card-body">
          <p className="avulsa-hint">
            Busca na hora, sem salvar nada. Para acompanhar uma busca ao longo do
            tempo, crie um Monitoramento.
          </p>
          <ParametrosEditor linhas={linhas} onChange={setLinhas} />
          {error && <div className="error">{error}</div>}
          <div className="params-actions">
            <button className="btn primary" onClick={buscar} disabled={loading}>
              {loading ? 'Buscando...' : '🗘 Buscar Agora'}
            </button>
          </div>
        </div>
      </div>

      {results !== null && (
        <>
          <FilterBar filterOptions={filterOptions} filters={filters} onFilterChange={setFilters} />
          <div className="results-info">
            <p>
              {filtrados.length} resultado(s) encontrado(s) •
              Ordenado por: {filters.sortBy} {filters.sortOrder === 'asc' ? '↑' : '↓'}
            </p>
          </div>
          <ResultsGrid results={filtrados} loading={loading} />
        </>
      )}
    </>
  );
}
