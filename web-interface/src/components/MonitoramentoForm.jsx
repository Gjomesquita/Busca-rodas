import React, { useState } from 'react';
import ParametrosEditor, { PARAMETRO_VAZIO, limparParametros } from './ParametrosEditor';
import { FREQUENCIAS } from '../services/monitoramentosService';

/**
 * Criar (B-016) / editar (B-017) um Monitoramento: título, pacote de
 * parâmetros, frequência (preset do pacote inteiro) e notificação on/off.
 * `inicial` = monitoramento com `parametros` (edição) ou null (criação).
 */
export default function MonitoramentoForm({ inicial, onSalvar, onCancelar }) {
  const [titulo, setTitulo] = useState(inicial?.titulo || '');
  const [frequencia, setFrequencia] = useState(inicial?.frequencia || '30m');
  const [horaDiario, setHoraDiario] = useState(inicial?.hora_diario || '08:00');
  const [notificar, setNotificar] = useState(inicial ? Boolean(inicial.notificar) : true);
  const [linhas, setLinhas] = useState(
    inicial?.parametros?.length ? inicial.parametros : [{ ...PARAMETRO_VAZIO }]
  );
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState('');

  const submeter = async (e) => {
    e.preventDefault();
    const parametros = limparParametros(linhas);
    if (!titulo.trim()) return setErro('Informe um título.');
    if (parametros.length === 0) return setErro('Informe ao menos um parâmetro com modelo.');
    setSalvando(true);
    setErro('');
    try {
      await onSalvar({
        titulo: titulo.trim(),
        frequencia,
        hora_diario: frequencia === 'diario' ? horaDiario : null,
        notificar,
        parametros
      });
    } catch (err) {
      setErro(err.message);
      setSalvando(false);
    }
  };

  return (
    <form className="card monitoramento-form" onSubmit={submeter}>
      <div className="card-header">
        <h3 style={{ margin: 5 }}>{inicial ? 'Editar Monitoramento' : 'Novo Monitoramento'}</h3>
      </div>
      <div className="card-body">
        <div className="monitoramento-form-campos">
          <label>
            Título
            <input
              value={titulo}
              onChange={e => setTitulo(e.target.value)}
              placeholder="Ex.: Vans e utilitários para motorhome"
            />
          </label>
          <label>
            Frequência
            <select value={frequencia} onChange={e => setFrequencia(e.target.value)}>
              {FREQUENCIAS.map(f => <option key={f.value} value={f.value}>{f.label}</option>)}
            </select>
          </label>
          {frequencia === 'diario' && (
            <label>
              Hora
              <input type="time" value={horaDiario} onChange={e => setHoraDiario(e.target.value)} />
            </label>
          )}
          <label className="monitoramento-form-check">
            <input type="checkbox" checked={notificar} onChange={e => setNotificar(e.target.checked)} />
            🔔 Notificar novidades
          </label>
        </div>

        <h4>Parâmetros de busca</h4>
        <ParametrosEditor linhas={linhas} onChange={setLinhas} />

        {erro && <div className="error">{erro}</div>}
        <div className="params-actions">
          <button type="submit" className="btn primary" disabled={salvando}>
            {salvando ? 'Salvando...' : inicial ? 'Salvar alterações' : 'Criar Monitoramento'}
          </button>
          <button type="button" className="btn secondary" onClick={onCancelar} disabled={salvando}>
            Cancelar
          </button>
        </div>
      </div>
    </form>
  );
}
