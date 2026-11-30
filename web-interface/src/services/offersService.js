// Service da aba Ofertas (design: docs/DESENHO_ABA_OFERTAS.md — B-003, B-004, B-006)
const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

export const SORT_OPTIONS = [
  { value: 'ultimo_visto', label: 'Última vez visto' },
  { value: 'primeira_vez', label: 'Primeira vez visto' },
  { value: 'preco', label: 'Preço' },
  { value: 'titulo', label: 'Título' },
  { value: 'site', label: 'Site' },
  { value: 'regiao', label: 'Região' },
  { value: 'uf', label: 'Estado' },
  { value: 'cidade', label: 'Cidade' },
];

/**
 * Listagem paginada de anúncios (B-003).
 * params: { page, size, sort, dir, favorito, site, uf, preco_min, preco_max, localizacao, q }
 */
export async function listarOfertas(params = {}) {
  const query = new URLSearchParams();
  if (params.page) query.set('page', params.page);
  if (params.size) query.set('size', params.size);
  if (params.sort) query.set('sort', params.sort);
  if (params.dir) query.set('dir', params.dir);
  if (params.favorito !== undefined && params.favorito !== null && params.favorito !== '') {
    query.set('favorito', params.favorito);
  }
  if (params.site) query.set('site', params.site);
  if (params.uf) query.set('uf', params.uf);
  if (params.preco_min !== undefined && params.preco_min !== null && params.preco_min !== '') {
    query.set('preco_min', params.preco_min);
  }
  if (params.preco_max !== undefined && params.preco_max !== null && params.preco_max !== '') {
    query.set('preco_max', params.preco_max);
  }
  if (params.localizacao) query.set('localizacao', params.localizacao);
  if (params.q) query.set('q', params.q);
  if (params.excluido !== undefined && params.excluido !== null && params.excluido !== '') {
    query.set('excluido', params.excluido);
  }

  const response = await fetch(`${API_BASE}/ofertas?${query.toString()}`);
  if (!response.ok) {
    throw new Error(`Falha ao listar ofertas (${response.status})`);
  }
  return await response.json();
}

/** Sites distintos com anúncios — popula o dropdown de filtro de site. */
export async function listarSites() {
  const response = await fetch(`${API_BASE}/ofertas/sites`);
  if (!response.ok) {
    throw new Error(`Falha ao listar sites (${response.status})`);
  }
  return await response.json();
}

/** Toggle de favorito sobre o anúncio (B-004). */
export async function alternarFavorito(anuncioId, favorito) {
  const response = await fetch(`${API_BASE}/ofertas/${anuncioId}/favorito`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ favorito })
  });
  if (!response.ok) {
    throw new Error(`Falha ao favoritar (${response.status})`);
  }
  return await response.json();
}

/** Exclusão do anúncio (B-012/B-015) — espelha alternarFavorito. */
export async function alternarExclusao(anuncioId, excluido) {
  const response = await fetch(`${API_BASE}/ofertas/${anuncioId}/exclusao`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ excluido })
  });
  if (!response.ok) {
    throw new Error(`Falha ao ${excluido ? 'excluir' : 'restaurar'} anúncio (${response.status})`);
  }
  return await response.json();
}

/** Contador de anúncios excluídos — banner discreto do frontend. */
export async function contarExcluidos() {
  const response = await fetch(`${API_BASE}/ofertas/excluidos`);
  if (!response.ok) {
    throw new Error(`Falha ao contar excluídos (${response.status})`);
  }
  return await response.json();
}

/** Ofertas descobridoras de uma verificação — deep-link (B-005). */
export async function novidadesDaVerificacao(verificacaoId) {
  const response = await fetch(`${API_BASE}/verificacoes/${verificacaoId}/novidades`);
  if (!response.ok) {
    throw new Error(`Falha ao buscar novidades da verificação (${response.status})`);
  }
  return await response.json();
}

/** Marca uma verificação como Vista (B-009) — fire-and-forget, idempotente. */
export function marcarVista(verificacaoId) {
  // Fire-and-forget: falha não deve atrapalhar a navegação (design B-006)
  fetch(`${API_BASE}/verificacoes/${verificacaoId}/vista`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ vista: true })
  }).catch(error => console.warn('Falha ao marcar verificação como vista:', error));
}

/** Marca todas as verificações não-vistas (B-011) — fire-and-forget. */
export function marcarTodasVistas() {
  fetch(`${API_BASE}/verificacoes/vista-todas`, { method: 'POST' })
    .catch(error => console.warn('Falha ao marcar todas como vistas:', error));
}

/** Novidades não vistas (B-010). */
export async function listarNovidadesNaoVistas(page = 1, size = 50) {
  const response = await fetch(`${API_BASE}/ofertas/novidades?page=${page}&size=${size}`);
  if (!response.ok) {
    throw new Error(`Falha ao listar novidades (${response.status})`);
  }
  return await response.json();
}
