// Frases de frequência montadas a partir de GET /agenda.
// O backend é a fonte dos horários (janela diurna, jitter e disparos de cada
// preset vêm da configuração SCRAPER_JANELA_DIURNA / SCRAPER_JITTER_SEGUNDOS):
// mudar a janela atualiza as frases sem tocar em código — nada fixo aqui.

const juntar = (itens) => (itens.length <= 1
  ? itens.join('')
  : `${itens.slice(0, -1).join(', ')} e ${itens[itens.length - 1]}`);

/**
 * Disparos diários de um preset. Poucos horários são listados ("às 07:00,
 * 13:00 e 19:00"); muitos viram intervalo ("das 07:00 às 22:30").
 * Sem janela (horarios nulo) não há o que acrescentar → null.
 */
export function descreverHorarios(presetAgenda) {
  const h = presetAgenda?.horarios;
  if (!Array.isArray(h) || h.length === 0) return null;
  if (h.length <= 4) return `às ${juntar(h)}`;
  return `das ${h[0]} às ${h[h.length - 1]}`;
}

/** "A cada 30 minutos, das 07:00 às 22:30" — `frequencia` = { value, label }. */
export function rotuloFrequencia(frequencia, agenda) {
  const descricao = descreverHorarios(agenda?.presets?.[frequencia.value]);
  return descricao ? `${frequencia.label}, ${descricao}` : frequencia.label;
}

/** Dica sob o seletor: janela de coleta e variação do horário (jitter). */
export function dicaAgenda(agenda) {
  if (!agenda) return null;
  const frases = [];
  if (agenda.janela?.ativa) {
    frases.push(`Coleta apenas entre ${agenda.janela.inicio} e ${agenda.janela.fim}.`);
  }
  const s = agenda.jitter_segundos;
  if (s > 0) {
    const tempo = s >= 60 ? `${Math.round(s / 60)} min` : `${s} s`;
    frases.push(`O horário exato varia em até ${tempo} a cada execução.`);
  }
  return frases.length ? frases.join(' ') : null;
}
