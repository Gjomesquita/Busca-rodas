import React, { useState } from 'react';
import { mensagemAviso } from '../utils/fontes';

/**
 * Faixa fixa no topo enquanto uma fonte está com a sessão expirada/ausente
 * (as buscas dela ficam pausadas). Não tem "fechar": some sozinha quando a
 * sessão é renovada — o aviso persistente é o ponto.
 */
export default function AvisoFontes({ fontes }) {
  const [copiado, setCopiado] = useState(null);
  const avisos = (fontes || [])
    .map((fonte) => ({ fonte, msg: mensagemAviso(fonte) }))
    .filter((a) => a.msg);
  if (avisos.length === 0) return null;

  const copiar = async (fonte, comando) => {
    // o texto da dica traz "No PC, na pasta Scraper: <comando>" — copia só o comando
    const apenasComando = comando.includes(':') ? comando.split(':').slice(1).join(':').trim() : comando;
    try {
      await navigator.clipboard.writeText(apenasComando);
      setCopiado(fonte);
      setTimeout(() => setCopiado(null), 2000);
    } catch (_) { /* sem permissão de área de transferência: o comando segue visível */ }
  };

  return (
    <div className="avisos-fontes" role="alert" aria-live="polite">
      {avisos.map(({ fonte, msg }) => (
        <div key={fonte.fonte} className={`aviso-fonte aviso-fonte-${msg.nivel}`}>
          <div className="aviso-fonte-texto">
            <strong>{msg.nivel === 'erro' ? '⚠️ ' : '✅ '}{msg.titulo}</strong>
            <span>{msg.texto}</span>
          </div>
          {msg.comando && (
            <div className="aviso-fonte-comando">
              <code>{msg.comando}</code>
              <button
                type="button"
                className="btn secondary"
                onClick={() => copiar(fonte.fonte, msg.comando)}
              >
                {copiado === fonte.fonte ? 'Copiado ✓' : 'Copiar comando'}
              </button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
