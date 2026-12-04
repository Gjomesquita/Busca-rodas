import React, { useCallback, useEffect, useState } from 'react';
import MonitoramentoForm from './MonitoramentoForm';
import OffersTable from './OffersTable';
import useAgenda from '../hooks/useAgenda';
import { rotuloFrequencia } from '../utils/agenda';
import { falhaAtiva } from '../utils/monitoramentos';
import {
  listarMonitoramentos,
  obterMonitoramento,
  criarMonitoramento,
  editarMonitoramento,
  alterarEstado,
  deletarMonitoramento,
  FREQUENCIAS,
  ESTADOS
} from '../services/monitoramentosService';

const formatarData = (iso) => {
  if (!iso || iso === 'None') return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('pt-BR') + ' ' +
    d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
};

// Presets de intervalo ganham a janela vigente (GET /agenda); diário mostra a hora escolhida.
const rotuloDaFrequencia = (mon, agenda) => {
  const f = FREQUENCIAS.find(x => x.value === mon.frequencia);
  if (!f) return mon.frequencia;
  if (mon.frequencia === 'diario') {
    const base = f.label.replace(' (hora escolhida)', '');
    return mon.hora_diario ? `${base} às ${mon.hora_diario}` : base;
  }
  return rotuloFrequencia(f, agenda);
};

/** B-024: card do painel — título, estado, frequência, próxima execução, badge 🆕, contagem. */
function CardMonitoramento({ mon, onAbrir, onEditar, onEstado, onDeletar }) {
  const agenda = useAgenda();
  const ativo = mon.estado === 'ativo';
  const arquivado = mon.estado === 'arquivado';
  // B-026: a falha fica no banco depois da recuperação; o card só mostra a que ainda vale
  const falha = falhaAtiva(mon);
  return (
    <div className={`monitoramento-card estado-${mon.estado}`}>
      <div className="monitoramento-card-topo">
        <button className="monitoramento-titulo" onClick={() => onAbrir(mon.id)} title="Abrir lista de ofertas">
          {mon.titulo}
        </button>
        {mon.n_novidades > 0 && (
          <span className="monitoramento-badge" title="Novidades não vistas">🆕 {mon.n_novidades}</span>
        )}
        <span className={`monitoramento-estado estado-${mon.estado}`}>{ESTADOS[mon.estado] || mon.estado}</span>
      </div>

      <div className="monitoramento-meta">
        <span>⏱ {rotuloDaFrequencia(mon, agenda)}</span>
        <span>{mon.notificar ? '🔔 Notifica' : '🔕 Sem notificação'}</span>
        <span>📋 {mon.n_ofertas} oferta(s)</span>
        {ativo && <span>Próxima: {formatarData(mon.proxima_execucao)}</span>}
        <span>Última: {formatarData(mon.ultima_execucao)}</span>
      </div>

      {falha && (
        <div className="monitoramento-falha" title="B-026: falha registrada na última execução">
          ⚠️ Última execução falhou: {falha}
        </div>
      )}

      <div className="monitoramento-acoes">
        <button className="btn secondary" onClick={() => onAbrir(mon.id)}>Abrir</button>
        {!arquivado && <button className="btn secondary" onClick={() => onEditar(mon.id)}>Editar</button>}
        {ativo && <button className="btn secondary" onClick={() => onEstado(mon, 'pausado')}>⏸ Pausar</button>}
        {mon.estado === 'pausado' && (
          <button className="btn secondary" onClick={() => onEstado(mon, 'ativo')}>▶ Retomar</button>
        )}
        {arquivado ? (
          <button className="btn secondary" onClick={() => onEstado(mon, 'ativo')}>↩ Reativar</button>
        ) : (
          <button className="btn secondary" onClick={() => onEstado(mon, 'arquivado')}>📦 Arquivar</button>
        )}
        <button className="btn danger" onClick={() => onDeletar(mon)}>🗑 Deletar</button>
      </div>
    </div>
  );
}

/**
 * Aba Monitoramentos: painel (cards) e visão interna (lista do dono — B-020).
 * `selecionadoId` vem do App (deep-link do push) e é controlado via onSelecionar.
 */
export default function MonitoramentosPanel({ selecionadoId, onSelecionar, excluidosInicial }) {
  const [itens, setItens] = useState([]);
  const [loading, setLoading] = useState(true);
  const [erro, setErro] = useState('');
  const [formulario, setFormulario] = useState(null); // null | {inicial}
  const [selecionado, setSelecionado] = useState(null);

  const carregar = useCallback(async () => {
    try {
      const data = await listarMonitoramentos();
      setItens(data.monitoramentos || []);
      setErro('');
    } catch (e) {
      setErro(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // Painel recarrega ao voltar da visão interna (badge/contagens mudam)
  useEffect(() => {
    if (!selecionadoId) carregar();
  }, [selecionadoId, carregar]);

  // Titulo do monitoramento aberto (cabecalho da visao interna)
  useEffect(() => {
    if (!selecionadoId) { setSelecionado(null); return; }
    obterMonitoramento(selecionadoId)
      .then(setSelecionado)
      .catch(e => { setErro(e.message); setSelecionado(null); });
  }, [selecionadoId]);

  const executar = async (acao) => {
    try {
      setErro('');
      await acao();
      await carregar();
    } catch (e) {
      setErro(e.message);
    }
  };

  const abrirEdicao = async (id) => {
    try {
      setFormulario({ inicial: await obterMonitoramento(id) });
    } catch (e) {
      setErro(e.message);
    }
  };

  const salvar = async (dados) => {
    if (formulario.inicial) {
      await editarMonitoramento(formulario.inicial.id, dados);
    } else {
      await criarMonitoramento(dados);
    }
    setFormulario(null);
    await carregar();
  };

  const deletar = (mon) => {
    // B-023: destrutivo — historico, ofertas e marcacoes somem junto
    const ok = window.confirm(
      `Deletar "${mon.titulo}"?\n\nO histórico, as ofertas e as marcações (favoritos/exclusões) ` +
      'deste Monitoramento serão apagados e não podem ser recuperados.\n\n' +
      'Para só parar de executar mantendo a lista, use Arquivar.'
    );
    if (ok) executar(() => deletarMonitoramento(mon.id));
  };

  // ---- Visao interna (B-020) ----
  if (selecionadoId) {
    return (
      <section className="monitoramento-detalhe">
        <div className="monitoramento-detalhe-topo">
          <button className="btn secondary" onClick={() => onSelecionar(null)}>‹ Monitoramentos</button>
          <h2>{selecionado ? selecionado.titulo : `Monitoramento #${selecionadoId}`}</h2>
          {selecionado && (
            <span className={`monitoramento-estado estado-${selecionado.estado}`}>
              {ESTADOS[selecionado.estado] || selecionado.estado}
            </span>
          )}
        </div>
        {erro && <div className="error">{erro}</div>}
        <OffersTable
          key={selecionadoId}
          monitoramentoId={selecionadoId}
          referencia={selecionado?.referencia}
          excluidosInicial={excluidosInicial}
        />
      </section>
    );
  }

  // ---- Painel ----
  const ativos = itens.filter(m => m.estado !== 'arquivado');
  const arquivados = itens.filter(m => m.estado === 'arquivado');
  const cartao = (mon) => (
    <CardMonitoramento
      key={mon.id}
      mon={mon}
      onAbrir={onSelecionar}
      onEditar={abrirEdicao}
      onEstado={(m, estado) => executar(() => alterarEstado(m.id, estado))}
      onDeletar={deletar}
    />
  );

  return (
    <section className="monitoramentos-painel">
      <div className="monitoramentos-topo">
        <h2>📡 Monitoramentos</h2>
        {!formulario && (
          <button className="btn primary" onClick={() => setFormulario({ inicial: null })}>
            + Novo Monitoramento
          </button>
        )}
      </div>

      {erro && <div className="error">{erro}</div>}

      {formulario && (
        <MonitoramentoForm
          inicial={formulario.inicial}
          onSalvar={salvar}
          onCancelar={() => setFormulario(null)}
        />
      )}

      {loading ? (
        <div className="offers-loading">Carregando monitoramentos...</div>
      ) : (
        <>
          {ativos.length === 0 && !formulario && (
            <div className="offers-empty">
              Nenhum Monitoramento ainda. Crie o primeiro para acompanhar ofertas automaticamente.
            </div>
          )}
          <div className="monitoramentos-lista">{ativos.map(cartao)}</div>

          {arquivados.length > 0 && (
            <>
              <h3 className="monitoramentos-arquivados-titulo">📦 Arquivados</h3>
              <div className="monitoramentos-lista">{arquivados.map(cartao)}</div>
            </>
          )}
        </>
      )}
    </section>
  );
}
