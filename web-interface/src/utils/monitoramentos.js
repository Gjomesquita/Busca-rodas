// Estado de um Monitoramento no painel. Funções puras, testáveis sem navegador.

// `ultima_falha` é gravada como "<instante ISO> — <mensagem>" (offer_store.registrar_execucao)
const FALHA_RE = /^(\S+)\s+—\s*/;

// Instante ISO sem fuso (datetime.now().isoformat()) em ms: o Python grava microssegundos,
// que o Date.parse nem sempre aceita.
const instante = (iso) => Date.parse(String(iso).replace(/(\.\d{3})\d+/, '$1'));

/**
 * Falha que ainda vale a pena mostrar no card, ou null.
 *
 * O banco preserva `ultima_falha` mesmo depois de uma execução bem-sucedida (B-026):
 * quem enxerga a recuperação é o painel, comparando os dois instantes. A falha só segue
 * ativa se for mais recente que a última execução. Falha parcial: o scheduler grava a
 * execução ok primeiro e a falha logo depois, então ela fica ativa até a próxima
 * execução completa.
 */
export function falhaAtiva(mon) {
  const falha = mon?.ultima_falha;
  if (!falha) return null;
  const achou = FALHA_RE.exec(falha);
  const quando = achou ? instante(achou[1]) : NaN;
  const execucao = mon.ultima_execucao ? instante(mon.ultima_execucao) : NaN;
  // Sem instantes legíveis (ou sem execução ok ainda): melhor um aviso a mais que esconder uma falha
  if (Number.isNaN(quando) || Number.isNaN(execucao)) return falha;
  return quando > execucao ? falha : null;
}
