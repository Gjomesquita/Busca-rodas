// Testes das frases de frequência. Rodar: npm run test:agenda
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { descreverHorarios, dicaAgenda, rotuloFrequencia } from './agenda.js';

const hora = (inicio, fim, passoMin) => {
  const [h1, m1] = inicio.split(':').map(Number);
  const [h2, m2] = fim.split(':').map(Number);
  const out = [];
  for (let t = h1 * 60 + m1; t < h2 * 60 + m2; t += passoMin) {
    out.push(`${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`);
  }
  return out;
};

const agendaDe = (inicio, fim, jitter = 300) => ({
  janela: { ativa: true, inicio, fim },
  jitter_segundos: jitter,
  presets: {
    '30m': { passo_minutos: 30, horarios: hora(inicio, fim, 30) },
    '1h': { passo_minutos: 60, horarios: hora(inicio, fim, 60) },
    '6h': { passo_minutos: 360, horarios: hora(inicio, fim, 360) },
    '12h': { passo_minutos: 720, horarios: hora(inicio, fim, 720) },
  },
});

const F = (value, label) => ({ value, label });

test('muitos disparos viram intervalo; poucos são listados', () => {
  const agenda = agendaDe('07:00', '23:00');
  assert.equal(rotuloFrequencia(F('30m', 'A cada 30 minutos'), agenda),
    'A cada 30 minutos, das 07:00 às 22:30');
  assert.equal(rotuloFrequencia(F('6h', 'A cada 6 horas'), agenda),
    'A cada 6 horas, às 07:00, 13:00 e 19:00');
  assert.equal(rotuloFrequencia(F('12h', 'A cada 12 horas'), agenda),
    'A cada 12 horas, às 07:00 e 19:00');
});

test('as frases acompanham a janela configurada (nada fixo no front)', () => {
  const agenda = agendaDe('08:30', '20:00');
  assert.equal(rotuloFrequencia(F('1h', 'A cada 1 hora'), agenda),
    'A cada 1 hora, das 08:30 às 19:30');
  assert.equal(rotuloFrequencia(F('6h', 'A cada 6 horas'), agenda),
    'A cada 6 horas, às 08:30 e 14:30');
});

test('sem agenda, janela desligada ou preset desconhecido: rótulo base', () => {
  const f = F('30m', 'A cada 30 minutos');
  assert.equal(rotuloFrequencia(f, null), 'A cada 30 minutos');
  assert.equal(rotuloFrequencia(f, { presets: { '30m': { horarios: null } } }), 'A cada 30 minutos');
  assert.equal(rotuloFrequencia(F('diario', 'Diário'), agendaDe('07:00', '23:00')), 'Diário');
  assert.equal(descreverHorarios(undefined), null);
  assert.equal(descreverHorarios({ horarios: [] }), null);
});

test('dica: janela e variação do horário', () => {
  assert.equal(dicaAgenda(agendaDe('07:00', '23:00')),
    'Coleta apenas entre 07:00 e 23:00. O horário exato varia em até 5 min a cada execução.');
  assert.equal(dicaAgenda(agendaDe('07:00', '23:00', 45)),
    'Coleta apenas entre 07:00 e 23:00. O horário exato varia em até 45 s a cada execução.');
  assert.equal(dicaAgenda({ janela: { ativa: false }, jitter_segundos: 0 }), null);
  assert.equal(dicaAgenda(null), null);
});
