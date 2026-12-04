// Service de Monitoramentos (design: docs/DESENHO_MONITORAMENTOS.md §5 — B-016..B-027)
const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

export const FREQUENCIAS = [
  { value: '30m', label: 'A cada 30 minutos' },
  { value: '1h', label: 'A cada 1 hora' },
  { value: '2h', label: 'A cada 2 horas' },
  { value: '6h', label: 'A cada 6 horas' },
  { value: '12h', label: 'A cada 12 horas' },
  { value: 'diario', label: 'Diário (hora escolhida)' },
];

/** Janela diurna, jitter e disparos de cada preset (base dos rótulos de frequência). */
export async function obterAgenda() {
  const response = await fetch(`${API_BASE}/agenda`);
  if (!response.ok) throw new Error(`Falha ao obter agenda (${response.status})`);
  return await response.json();
}

export const ESTADOS = {
  ativo: 'Ativo',
  pausado: 'Pausado',
  arquivado: 'Arquivado',
};

// Erros da API carregam `detail` (FastAPI) — repassa a mensagem ao usuario
async function pedir(url, opcoes, mensagemPadrao) {
  const response = await fetch(`${API_BASE}${url}`, opcoes);
  if (!response.ok) {
    let detalhe = '';
    try {
      const corpo = await response.json();
      detalhe = typeof corpo.detail === 'string' ? corpo.detail : '';
    } catch (_) { /* corpo nao-JSON */ }
    throw new Error(detalhe || `${mensagemPadrao} (${response.status})`);
  }
  return await response.json();
}

const json = (metodo, corpo) => ({
  method: metodo,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(corpo),
});

const query = (params) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') q.set(k, v);
  });
  return q.toString();
};

/** Painel (B-024): estado, próxima execução, badge e contagens. */
export async function listarMonitoramentos() {
  return pedir('/monitoramentos', undefined, 'Falha ao listar monitoramentos');
}

export async function obterMonitoramento(id) {
  return pedir(`/monitoramentos/${id}`, undefined, 'Falha ao obter monitoramento');
}

/** B-016: nasce Ativo e já agenda. */
export async function criarMonitoramento(dados) {
  return pedir('/monitoramentos', json('POST', dados), 'Falha ao criar monitoramento');
}

/** B-017: edita titulo/parametros/frequencia/notificar e re-agenda na hora. */
export async function editarMonitoramento(id, dados) {
  return pedir(`/monitoramentos/${id}`, json('PATCH', dados), 'Falha ao editar monitoramento');
}

/** B-022: ativo | pausado | arquivado. */
export async function alterarEstado(id, estado) {
  return pedir(`/monitoramentos/${id}/estado`, json('POST', { estado }), 'Falha ao alterar estado');
}

/** B-023: DESTRUTIVO (histórico junto) — chamar só após confirmação. */
export async function deletarMonitoramento(id) {
  return pedir(`/monitoramentos/${id}`, { method: 'DELETE' }, 'Falha ao deletar monitoramento');
}

/** B-020: lista do monitoramento — mesmos params da /ofertas, escopo do dono. */
export async function listarOfertasDoMonitoramento(id, params = {}) {
  return pedir(`/monitoramentos/${id}/ofertas?${query(params)}`, undefined, 'Falha ao listar ofertas');
}

/** Novidades não vistas do monitoramento (banner — B-010 no escopo). */
export async function novidadesDoMonitoramento(id, page = 1, size = 5) {
  return pedir(`/monitoramentos/${id}/novidades?${query({ page, size })}`, undefined,
    'Falha ao listar novidades');
}

/** B-011 no escopo — fire-and-forget (falha não atrapalha a navegação). */
export function marcarVistasDoMonitoramento(id) {
  fetch(`${API_BASE}/monitoramentos/${id}/vista-todas`, { method: 'POST' })
    .catch(error => console.warn('Falha ao marcar novidades como vistas:', error));
}

/** B-021: favorito com escopo (monitoramento, anúncio). */
export async function favoritoNoMonitoramento(id, anuncioId, favorito) {
  return pedir(`/monitoramentos/${id}/favorito`,
    json('POST', { anuncio_id: anuncioId, favorito }), 'Falha ao favoritar');
}

/** B-021: exclusão com escopo (monitoramento, anúncio). */
export async function exclusaoNoMonitoramento(id, anuncioId, excluido) {
  return pedir(`/monitoramentos/${id}/exclusao`,
    json('POST', { anuncio_id: anuncioId, excluido }),
    `Falha ao ${excluido ? 'excluir' : 'restaurar'} anúncio`);
}

/** B-025: Busca Avulsa — não grava nada; resultados vivem só na sessão. */
export async function buscaAvulsa(parametros) {
  return pedir('/scrape', json('POST', { parametros }), 'Falha na busca');
}
