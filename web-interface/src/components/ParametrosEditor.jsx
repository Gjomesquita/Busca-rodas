import React from 'react';

export const PARAMETRO_VAZIO = {
  marca: '', modelo: '', ano_min: '', ano_max: '', preco_min: '', preco_max: '', localizacao: ''
};

const numeroOuUndefined = (v) => (v === '' || v == null ? undefined : Number(v));

/** Normaliza as linhas do editor para o corpo da API (descarta linhas sem modelo). */
export function limparParametros(linhas) {
  return linhas
    .filter(p => String(p.modelo || '').trim())
    .map(p => ({
      marca: (p.marca || '').trim(),
      modelo: p.modelo.trim(),
      ano_min: numeroOuUndefined(p.ano_min),
      ano_max: numeroOuUndefined(p.ano_max),
      preco_min: numeroOuUndefined(p.preco_min),
      preco_max: numeroOuUndefined(p.preco_max),
      localizacao: (p.localizacao || '').trim()
    }));
}

/**
 * Editor controlado de parâmetros de busca (um bloco por linha) — compartilhado
 * pela Busca Avulsa (B-025) e pelo formulário de Monitoramento (B-016).
 */
export default function ParametrosEditor({ linhas, onChange }) {
  const atualizar = (idx, campo, valor) =>
    onChange(linhas.map((p, i) => (i === idx ? { ...p, [campo]: valor } : p)));
  const adicionar = () => onChange([...linhas, { ...PARAMETRO_VAZIO }]);
  const remover = (idx) => onChange(linhas.filter((_, i) => i !== idx));

  return (
    <div className="params-editor">
      <div className="table-wrapper">
        <table className="params-table">
          <thead>
            <tr>
              <th>Marca</th>
              <th>Modelo *</th>
              <th>Ano mín</th>
              <th>Ano máx</th>
              <th>Preço mín</th>
              <th>Preço máx</th>
              <th>Localização</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {linhas.map((p, idx) => (
              <tr key={idx}>
                <td><input value={p.marca || ''} onChange={e => atualizar(idx, 'marca', e.target.value)} /></td>
                <td><input value={p.modelo || ''} onChange={e => atualizar(idx, 'modelo', e.target.value)} /></td>
                <td><input type="number" value={p.ano_min ?? ''} onChange={e => atualizar(idx, 'ano_min', e.target.value)} /></td>
                <td><input type="number" value={p.ano_max ?? ''} onChange={e => atualizar(idx, 'ano_max', e.target.value)} /></td>
                <td><input type="number" value={p.preco_min ?? ''} onChange={e => atualizar(idx, 'preco_min', e.target.value)} /></td>
                <td><input type="number" value={p.preco_max ?? ''} onChange={e => atualizar(idx, 'preco_max', e.target.value)} /></td>
                <td><input value={p.localizacao || ''} onChange={e => atualizar(idx, 'localizacao', e.target.value)} /></td>
                <td>
                  <button type="button" className="btn danger" onClick={() => remover(idx)}>Remover</button>
                </td>
              </tr>
            ))}
            {linhas.length === 0 && (
              <tr><td colSpan="8" style={{ textAlign: 'center', color: '#777' }}>Nenhum parâmetro definido</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <button type="button" className="btn secondary" onClick={adicionar}>+ Parâmetro</button>
    </div>
  );
}
