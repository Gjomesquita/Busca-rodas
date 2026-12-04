// Aviso de sessão expirada das Fontes (GET /fontes/estado). Funções puras:
// o texto do banner e o título da aba saem daqui, testáveis sem navegador.

const dataHora = (ts) => (ts
  ? new Date(ts * 1000).toLocaleString('pt-BR', {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
  })
  : null);

/** Fontes que o usuário precisa agir: expirada ou nunca configurada (pausadas). */
export const fontesPausadas = (fontes) => (fontes || []).filter((f) => f.pausada);

/**
 * Conteúdo do banner de uma fonte, ou null se não há o que mostrar.
 * nivel: 'erro' (pausada, exige ação) | 'info' (renovada, a próxima coleta valida).
 */
export function mensagemAviso(fonte, formatarData = dataHora) {
  const nome = fonte.rotulo || fonte.fonte;
  // Ação de renovar: botão (protocolo registrado no PC) + comando manual de reserva
  const renovar = {
    comando: fonte.como_renovar || null,
    acaoUrl: fonte.renovar_url || null,
    ajuda: fonte.renovar_ajuda || null,
  };
  if (fonte.estado === 'expirada') {
    const desde = formatarData(fonte.bloqueada_desde_ts);
    return {
      nivel: 'erro',
      titulo: `Sessão do ${nome} expirada`,
      texto: `As buscas no ${nome} estão pausadas${desde ? ` desde ${desde}` : ''}. `
        + 'Entre na conta de novo para retomá-las.',
      ...renovar,
    };
  }
  if (fonte.estado === 'ausente') {
    return {
      nivel: 'erro',
      titulo: `Sessão do ${nome} não configurada`,
      texto: `As buscas no ${nome} ficam pausadas até você entrar na conta.`,
      ...renovar,
    };
  }
  if (fonte.estado === 'renovada') {
    return {
      nivel: 'info',
      titulo: `Sessão do ${nome} renovada`,
      texto: 'A próxima coleta confirma se a nova sessão foi aceita.',
      comando: null,
      acaoUrl: null,
      ajuda: null,
    };
  }
  return null;
}

/** Título da aba: chama atenção mesmo com a aba em segundo plano. */
export function tituloDaAba(base, fontes) {
  const expirada = (fontes || []).find((f) => f.estado === 'expirada' || f.estado === 'ausente');
  return expirada ? `(!) Sessão ${expirada.rotulo || expirada.fonte} · ${base}` : base;
}
