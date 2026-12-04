// Testes do aviso de falha do card do Monitoramento. Rodar: npm run test:monitoramentos
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { falhaAtiva } from './monitoramentos.js';

const MSG = 'parcial — mercadolivre: mercadolivre pausada: sessao expirada';

test('sem falha registrada: nada a mostrar', () => {
  assert.equal(falhaAtiva({ ultima_falha: null, ultima_execucao: '2026-12-04T16:31:57.775180' }), null);
  assert.equal(falhaAtiva({}), null);
  assert.equal(falhaAtiva(undefined), null);
});

test('execução ok depois da falha: recuperou, o aviso some (caso do ML renovado)', () => {
  const mon = {
    ultima_falha: `2026-12-04T16:00:38.188123 — ${MSG}`,
    ultima_execucao: '2026-12-04T16:31:57.775180',
  };
  assert.equal(falhaAtiva(mon), null);
});

test('falha total depois da última execução ok: continua visível', () => {
  const falha = '2026-12-04T17:00:00.100000 — erro desconhecido';
  const mon = { ultima_falha: falha, ultima_execucao: '2026-12-04T16:31:57.775180' };
  assert.equal(falhaAtiva(mon), falha);
});

test('falha parcial: o scheduler grava a execução ok e a falha logo depois, e ela fica ativa', () => {
  const falha = `2026-12-04T16:00:38.188123 — ${MSG}`;
  const mon = { ultima_falha: falha, ultima_execucao: '2026-12-04T16:00:38.120000' };
  assert.equal(falhaAtiva(mon), falha);
});

test('sem nenhuma execução ok ainda: mostra a falha', () => {
  const falha = '2026-12-04T16:00:38.188123 — erro';
  assert.equal(falhaAtiva({ ultima_falha: falha, ultima_execucao: null }), falha);
});

test('instante sem fração de segundo (microssegundo zero) também compara', () => {
  const recuperada = { ultima_falha: '2026-12-04T16:00:38 — erro', ultima_execucao: '2026-12-04T16:31:57.5' };
  assert.equal(falhaAtiva(recuperada), null);
  const ativa = { ultima_falha: '2026-12-04T17:00:00 — erro', ultima_execucao: '2026-12-04T16:31:57.775180' };
  assert.equal(falhaAtiva(ativa), '2026-12-04T17:00:00 — erro');
});

test('formato ilegível: mostra (melhor um aviso a mais que esconder uma falha)', () => {
  const mon = { ultima_falha: 'algo sem instante', ultima_execucao: '2026-12-04T16:31:57.775180' };
  assert.equal(falhaAtiva(mon), 'algo sem instante');
});
