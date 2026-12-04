// Testes do aviso de sessão das fontes. Rodar: npm run test:fontes
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fontesPausadas, mensagemAviso, tituloDaAba } from './fontes.js';

const ml = (extra) => ({
  fonte: 'mercadolivre',
  rotulo: 'Mercado Livre',
  como_renovar: 'No PC, na pasta Scraper: python ml_sessao.py login',
  ...extra,
});
const fmt = () => '03/12 21:30';

test('expirada: erro com desde e comando de renovação', () => {
  const m = mensagemAviso(ml({ estado: 'expirada', pausada: true, bloqueada_desde_ts: 1 }), fmt);
  assert.equal(m.nivel, 'erro');
  assert.equal(m.titulo, 'Sessão do Mercado Livre expirada');
  assert.match(m.texto, /pausadas desde 03\/12 21:30/);
  assert.match(m.comando, /ml_sessao\.py login/);
});

test('expirada sem data conhecida não inventa "desde"', () => {
  // formatador real: sem timestamp devolve null e a frase omite o "desde"
  const m = mensagemAviso(ml({ estado: 'expirada', bloqueada_desde_ts: null }));
  assert.doesNotMatch(m.texto, /desde/);
});

test('ausente: erro de configuração; renovada: info sem comando', () => {
  const ausente = mensagemAviso(ml({ estado: 'ausente', pausada: true }));
  assert.equal(ausente.nivel, 'erro');
  assert.equal(ausente.titulo, 'Sessão do Mercado Livre não configurada');
  const renovada = mensagemAviso(ml({ estado: 'renovada', pausada: false }));
  assert.equal(renovada.nivel, 'info');
  assert.equal(renovada.comando, null);
});

test('ativa não mostra nada', () => {
  assert.equal(mensagemAviso(ml({ estado: 'ativa', pausada: false })), null);
});

test('só fontes pausadas pedem ação', () => {
  const lista = [ml({ estado: 'ativa', pausada: false }), ml({ fonte: 'x', estado: 'expirada', pausada: true })];
  assert.deepEqual(fontesPausadas(lista).map((f) => f.fonte), ['x']);
  assert.deepEqual(fontesPausadas(null), []);
});

test('título da aba ganha o alerta só quando há ação pendente', () => {
  assert.equal(tituloDaAba('Busca de Veículos', [ml({ estado: 'ativa' })]), 'Busca de Veículos');
  assert.equal(tituloDaAba('Busca de Veículos', [ml({ estado: 'renovada' })]), 'Busca de Veículos');
  assert.equal(tituloDaAba('Busca de Veículos', [ml({ estado: 'expirada' })]),
    '(!) Sessão Mercado Livre · Busca de Veículos');
  assert.equal(tituloDaAba('Busca de Veículos', []), 'Busca de Veículos');
  assert.equal(tituloDaAba('Busca de Veículos', undefined), 'Busca de Veículos');
});

test('botão de renovar: URL do protocolo e ajuda de primeira vez quando pausada', () => {
  const comBotao = (extra) => ml({ renovar_url: 'mlsessao://login', renovar_ajuda: 'rode o .bat', ...extra });
  for (const estado of ['expirada', 'ausente']) {
    const m = mensagemAviso(comBotao({ estado, pausada: true }));
    assert.equal(m.acaoUrl, 'mlsessao://login');
    assert.equal(m.ajuda, 'rode o .bat');
    assert.match(m.comando, /ml_sessao\.py login/);
  }
  const renovada = mensagemAviso(comBotao({ estado: 'renovada' }));
  assert.equal(renovada.acaoUrl, null);                 // nada a fazer: só aguarda a validação
  const semProtocolo = mensagemAviso(ml({ estado: 'expirada' }));
  assert.equal(semProtocolo.acaoUrl, null);             // backend sem renew_url: só o comando
});
