// Testes das funcoes de proximidade. Rodar: npm run test:proximidade
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  buscarMunicipio,
  corDaDistancia,
  criarIndice,
  distanciaKm,
  normalizarNome,
  proximidadeDoAnuncio,
  rotuloDistancia,
} from './proximidade.js';

const MUNICIPIOS = [
  ['São Paulo', 'SP', -23.5505, -46.6333],
  ['Mateus Leme', 'MG', -19.9875, -44.4311],
  ['Salvador', 'BA', -12.9714, -38.5014],
  ['Cubatão', 'SP', -23.8945, -46.4256],
  ['Brasília', 'DF', -15.7939, -47.8828],
];
const indice = criarIndice(MUNICIPIOS);
const minha = { nome: 'São Paulo', uf: 'SP', lat: -23.5505, lon: -46.6333 };

test('normaliza acentos, caixa e espacos', () => {
  assert.equal(normalizarNome('  São   Paulo '), 'sao paulo');
  assert.equal(normalizarNome('CUBATÃO'), 'cubatao');
  assert.equal(normalizarNome(null), '');
});

test('distancia de Haversine: mesmo ponto e ida-volta', () => {
  assert.equal(Math.round(distanciaKm(-23.5, -46.6, -23.5, -46.6)), 0);
  const ida = distanciaKm(-23.5505, -46.6333, -12.9714, -38.5014);
  const volta = distanciaKm(-12.9714, -38.5014, -23.5505, -46.6333);
  assert.ok(Math.abs(ida - volta) < 1e-9);
  // Sao Paulo - Salvador: cerca de 1.455 km em linha reta
  assert.ok(ida > 1440 && ida < 1470, `ida=${ida}`);
});

test('cor verde perto, amarela no meio, vermelha longe', () => {
  // matiz (primeiro numero): 120 verde, 60 amarelo, 0 vermelho
  const matiz = (cor) => Number(cor.match(/hsl\((\d+)/)[1]);
  assert.equal(matiz(corDaDistancia(0)), 120, 'perto de casa e verde');
  assert.ok(matiz(corDaDistancia(200)) > 100, 'cidade vizinha a 200 km e verde');
  assert.equal(matiz(corDaDistancia(1000)), 60, 'metade do limite e amarela');
  assert.ok(matiz(corDaDistancia(1600)) < 40, 'Bahia a 1.600 km e vermelha');
  assert.equal(matiz(corDaDistancia(9999)), 0, 'acima do limite fica no vermelho');
  assert.ok(matiz(corDaDistancia(100)) > matiz(corDaDistancia(500)), 'esfria ao ficar longe');
});

test('luminosidade menor escurece o texto', () => {
  const claro = Number(corDaDistancia(1000, 45).match(/ (\d+)%\)$/)[1]);
  const escuro = Number(corDaDistancia(1000, 33).match(/ (\d+)%\)$/)[1]);
  assert.equal(claro, 45);
  assert.equal(escuro, 33);
});

test('rotulo em pt-BR com separador de milhar', () => {
  assert.equal(rotuloDistancia(0.4), '0 km');
  assert.equal(rotuloDistancia(212.6), '213 km');
  assert.equal(rotuloDistancia(1603), '1.603 km');
});

test('busca de municipio ignora acento e caixa', () => {
  assert.equal(buscarMunicipio(indice, 'CUBATAO', 'sp').nome, 'Cubatão');
  assert.equal(buscarMunicipio(indice, 'Mateus Leme', 'MG').uf, 'MG');
  assert.equal(buscarMunicipio(indice, 'Cidade Inexistente', 'SP'), null);
  assert.equal(buscarMunicipio(indice, 'Salvador', 'SP'), null, 'mesmo nome, UF diferente');
  assert.equal(buscarMunicipio(indice, null, 'SP'), null);
});

test('anuncio: calcula distancia, cor e rotulo', () => {
  const p = proximidadeDoAnuncio({ cidade: 'Cubatão', uf: 'SP' }, minha, indice);
  assert.equal(p.rotulo, `${Math.round(distanciaKm(-23.5505, -46.6333, -23.8945, -46.4256))} km`);
  assert.match(p.cor, /^hsl\(/);
});

test('anuncio sem cidade, sem UF ou cidade nao cadastrada fica sem cor', () => {
  assert.equal(proximidadeDoAnuncio({ cidade: null, uf: 'SP' }, minha, indice), null);
  assert.equal(proximidadeDoAnuncio({ cidade: 'Mateus Leme', uf: null }, minha, indice), null);
  assert.equal(proximidadeDoAnuncio({ cidade: 'Bairro X', uf: 'SP' }, minha, indice), null);
});

test('sem cidade escolhida ou sem tabela: nenhuma cor', () => {
  assert.equal(proximidadeDoAnuncio({ cidade: 'Salvador', uf: 'BA' }, null, indice), null);
  assert.equal(proximidadeDoAnuncio({ cidade: 'Salvador', uf: 'BA' }, minha, null), null);
});
