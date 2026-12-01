// Proximidade entre a cidade do usuario e a cidade de cada anuncio.
// Funcoes puras, sem React e sem rede: a tabela de municipios chega por
// parametro (src/data/municipios.json, carregada sob demanda).

const RAIO_TERRA_KM = 6371;

// Escala: 0 km = verde (perto); LIMITE_KM ou mais = vermelho (longe).
// Passa pelo amarelo no meio. Matiz HSL: 120 verde, 60 amarelo, 0 vermelho.
export const LIMITE_KM = 2000;

// Chave comparavel: sem acento, minuscula, espacos colapsados.
export const normalizarNome = (texto) =>
  String(texto ?? '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();

const grau = (g) => (g * Math.PI) / 180;

/** Distancia em km entre dois pontos (formula de Haversine). */
export function distanciaKm(lat1, lon1, lat2, lon2) {
  const dLat = grau(lat2 - lat1);
  const dLon = grau(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(grau(lat1)) * Math.cos(grau(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * RAIO_TERRA_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/**
 * Cor (HSL) da distancia: verde perto, amarelo no meio, vermelho longe;
 * contínua até LIMITE_KM. Luminosidade menor escurece a cor (usada no
 * texto, para ler sobre branco).
 */
export function corDaDistancia(km, luminosidade = 45) {
  const t = Math.min(1, Math.max(0, km) / LIMITE_KM);
  const matiz = Math.round(120 * (1 - t));
  return `hsl(${matiz} 75% ${luminosidade}%)`;
}

/** Rotulo curto para a distancia: "0 km", "212 km", "1.603 km". */
export function rotuloDistancia(km) {
  return `${Math.round(km).toLocaleString('pt-BR')} km`;
}

/** Indice (cidade normalizada + UF) -> municipio, para busca O(1). */
export function criarIndice(municipios) {
  const indice = new Map();
  for (const [nome, uf, lat, lon] of municipios) {
    indice.set(`${normalizarNome(nome)}|${uf}`, { nome, uf, lat, lon });
  }
  return indice;
}

/** Municipio pelo nome e UF (ex.: 'Mateus Leme', 'MG'), ou null. */
export function buscarMunicipio(indice, nome, uf) {
  if (!indice || !nome || !uf) return null;
  return indice.get(`${normalizarNome(nome)}|${String(uf).toUpperCase()}`) ?? null;
}

/**
 * Distancia do anuncio ate a cidade escolhida pelo usuario.
 * Anuncio sem cidade ou UF estruturadas (ofertas antigas) fica sem cor.
 */
export function proximidadeDoAnuncio(item, minhaCidade, indice) {
  if (!minhaCidade || !indice) return null;
  const destino = buscarMunicipio(indice, item.cidade, item.uf);
  if (!destino) return null;
  const km = distanciaKm(minhaCidade.lat, minhaCidade.lon, destino.lat, destino.lon);
  return {
    km,
    cor: corDaDistancia(km),          // barra
    corTexto: corDaDistancia(km, 33),  // km escrito (legivel sobre branco)
    rotulo: rotuloDistancia(km),
  };
}
