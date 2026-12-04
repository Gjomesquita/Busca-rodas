import React, { useState } from 'react';
import { mensagemAviso } from '../utils/fontes';

/**
 * Faixa fixa no topo enquanto uma fonte está com a sessão expirada/ausente
 * (as buscas dela ficam pausadas). Não tem "fechar": some sozinha quando a
 * sessão é renovada — o aviso persistente é o ponto.
 *
 * "Renovar sessão" é um link `mlsessao://login`: o Windows (protocolo instalado
 * uma vez com instalar-protocolo-ml.bat) abre o login no Chrome do PC. Se o
 * protocolo não estiver instalado o clique não faz nada — por isso a ajuda de
 * "primeira vez" e o comando manual continuam visíveis.
 */
export default function AvisoFontes({ fontes }) {
  const [copiado, setCopiado] = useState(null);
  const [aberto, setAberto] = useState(null);
  const avisos = (fontes || [])
    .map((fonte) => ({ fonte, msg: mensagemAviso(fonte) }))
    .filter((a) => a.msg);
  if (avisos.length === 0) return null;

  const copiar = async (fonte, comando) => {
    // a dica traz "No PC, na pasta Scraper: <comando>" — copia só o comando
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
            {aberto === fonte.fonte && (
              <span className="aviso-fonte-dica">
                Abrimos o login no Chrome do PC. Entre na conta: a janela fecha sozinha e este
                aviso some em instantes.
              </span>
            )}
          </div>

          {(msg.acaoUrl || msg.comando) && (
            <div className="aviso-fonte-acoes">
              {msg.acaoUrl && (
                <a
                  className="btn primary"
                  href={msg.acaoUrl}
                  onClick={() => setAberto(fonte.fonte)}
                >
                  🔑 Renovar sessão
                </a>
              )}
              {msg.comando && (
                <details className="aviso-fonte-alternativa">
                  <summary>{msg.acaoUrl ? 'O botão não abriu nada?' : 'Como renovar'}</summary>
                  {msg.ajuda && <p>{msg.ajuda}</p>}
                  <div className="aviso-fonte-comando">
                    <span>Ou rode no PC:</span>
                    <code>{msg.comando}</code>
                    <button
                      type="button"
                      className="btn secondary"
                      onClick={() => copiar(fonte.fonte, msg.comando)}
                    >
                      {copiado === fonte.fonte ? 'Copiado ✓' : 'Copiar comando'}
                    </button>
                  </div>
                </details>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
