import React, { useEffect, useState } from 'react';

const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

const emptyParam = { marca: '', modelo: '', ano_min: '', ano_max: '', preco_min: '', preco_max: '', localizacao: '' };

const ParametersForm = ({ onSaved }) => {
  const [params, setParams] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(`${API_BASE}/parameters`, { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (Array.isArray(data)) {
          setParams(data);
        } else if (data && Array.isArray(data.parameters)) {
          setParams(data.parameters);
        } else {
          setParams([]);
        }
      } catch (e) {
        console.error('get_parameters error', e);
        setError('Erro ao carregar parâmetros');
        setParams([]);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const updateField = (idx, field, value) => {
    setParams(prev => prev.map((p, i) => i === idx ? { ...p, [field]: value } : p));
  };

  const addRow = () => setParams(prev => [...prev, { ...emptyParam }]);
  const removeRow = (idx) => setParams(prev => prev.filter((_, i) => i !== idx));

  const save = async () => {
    setSaving(true);
    setError('');
    try {
      const cleaned = params.map(p => ({
        marca: p.marca || '',
        modelo: p.modelo || '',
        ano_min: p.ano_min === '' || p.ano_min == null ? undefined : Number(p.ano_min),
        ano_max: p.ano_max === '' || p.ano_max == null ? undefined : Number(p.ano_max),
        preco_min: p.preco_min === '' || p.preco_min == null ? 0 : Number(p.preco_min),
        preco_max: p.preco_max === '' || p.preco_max == null ? undefined : Number(p.preco_max),
        localizacao: p.localizacao || ''
      }));
      const res = await fetch(`${API_BASE}/parameters`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cleaned),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      onSaved && onSaved();
    } catch (e) {
      console.error('put_parameters error', e);
      setError('Erro ao salvar parâmetros');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="card">Carregando parâmetros...</div>;

  return (
    <div className="card">
      <div className="card-header">
        <input
            type="checkbox"
            checked={expanded}
            onChange={e => setExpanded(e.target.checked)}
        />
        <h3 style={{ margin: 5 }}>Parâmetros de Busca</h3>
      </div>

      {expanded ? (
        <div className="card-body">
          <div className="params-actions">
            <button onClick={addRow} className="btn secondary">Adicionar</button>
            <button onClick={save} className="btn primary" disabled={saving}>{saving ? 'Salvando...' : 'Salvar'}</button>
          </div>
          {error && <div className="error">{error}</div>}
          <div className="table-wrapper">
            <table className="params-table">
              <thead>
                <tr>
                  <th>Marca</th>
                  <th>Modelo</th>
                  <th>Ano mín</th>
                  <th>Ano máx</th>
                  <th>Preço mín</th>
                  <th>Preço máx</th>
                  <th>Localização</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {params.map((p, idx) => (
                  <tr key={idx}>
                    <td><input value={p.marca || ''} onChange={e => updateField(idx, 'marca', e.target.value)} /></td>
                    <td><input value={p.modelo || ''} onChange={e => updateField(idx, 'modelo', e.target.value)} /></td>
                    <td><input type="number" value={p.ano_min ?? ''} onChange={e => updateField(idx, 'ano_min', e.target.value)} /></td>
                    <td><input type="number" value={p.ano_max ?? ''} onChange={e => updateField(idx, 'ano_max', e.target.value)} /></td>
                    <td><input type="number" value={p.preco_min ?? ''} onChange={e => updateField(idx, 'preco_min', e.target.value)} /></td>
                    <td><input type="number" value={p.preco_max ?? ''} onChange={e => updateField(idx, 'preco_max', e.target.value)} /></td>
                    <td><input value={p.localizacao || ''} onChange={e => updateField(idx, 'localizacao', e.target.value)} /></td>
                    <td><button className="btn danger" onClick={() => removeRow(idx)}>Remover</button></td>
                  </tr>
                ))}
                {params.length === 0 && (
                  <tr><td colSpan="8" style={{ textAlign: 'center', color: '#777' }}>Nenhum parâmetro definido</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (<div></div>)}
    </div>
  );
};

export default ParametersForm;
