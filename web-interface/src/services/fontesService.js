const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

/** Fontes com sessão logada: estado (ativa/ausente/expirada/renovada) e como renovar. */
export async function obterEstadoFontes() {
  const response = await fetch(`${API_BASE}/fontes/estado`);
  if (!response.ok) throw new Error(`Falha ao obter estado das fontes (${response.status})`);
  const corpo = await response.json();
  return corpo.fontes || [];
}
