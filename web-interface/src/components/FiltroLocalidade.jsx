import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { REGIOES, NOMES_UF } from '../utils/localidades';

/**
 * Filtro de localidade por checkboxes: regiões e estados, com várias
 * escolhas ao mesmo tempo.
 *
 * O valor é a lista de UFs marcadas. Marcar uma região marca todos os
 * estados dela (desmarcar, desmarca); região com parte dos estados fica em
 * estado intermediário. Lista vazia = sem filtro (todos os estados).
 */
export default function FiltroLocalidade({ ufs, onChange }) {
  const [aberto, setAberto] = useState(false);
  const raiz = useRef(null);
  const painel = useRef(null);
  const [deslocamento, setDeslocamento] = useState(0);
  const marcadas = new Set(ufs);

  // O botão fica no meio da barra de filtros: desloca o painel para a
  // esquerda o quanto for preciso para ele caber inteiro na janela.
  useLayoutEffect(() => {
    if (!aberto || !painel.current || !raiz.current) {
      setDeslocamento(0);
      return;
    }
    const margem = 8;
    const largura = painel.current.offsetWidth;
    const esquerdaBotao = raiz.current.getBoundingClientRect().left;
    const sobra = esquerdaBotao + largura - (window.innerWidth - margem);
    setDeslocamento(sobra > 0 ? -Math.min(sobra, esquerdaBotao - margem) : 0);
  }, [aberto]);

  // Fecha ao clicar fora ou apertar Esc
  useEffect(() => {
    if (!aberto) return undefined;
    const fora = (e) => {
      if (raiz.current && !raiz.current.contains(e.target)) setAberto(false);
    };
    const esc = (e) => { if (e.key === 'Escape') setAberto(false); };
    document.addEventListener('mousedown', fora);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('mousedown', fora);
      document.removeEventListener('keydown', esc);
    };
  }, [aberto]);

  const emitir = (conjunto) => {
    // ordem estável (a da tabela de regiões) para a URL não variar à toa
    onChange(REGIOES.flatMap((r) => r.ufs).filter((uf) => conjunto.has(uf)));
  };

  const alternarUf = (uf) => {
    const novo = new Set(marcadas);
    if (novo.has(uf)) novo.delete(uf); else novo.add(uf);
    emitir(novo);
  };

  const alternarRegiao = (regiao) => {
    const novo = new Set(marcadas);
    const todas = regiao.ufs.every((uf) => novo.has(uf));
    regiao.ufs.forEach((uf) => (todas ? novo.delete(uf) : novo.add(uf)));
    emitir(novo);
  };

  // Resumo do botão: regiões completas pelo nome, estados soltos pela sigla
  const resumo = () => {
    if (marcadas.size === 0) return 'Todas as regiões e estados';
    const partes = [];
    REGIOES.forEach((r) => {
      const dentro = r.ufs.filter((uf) => marcadas.has(uf));
      if (dentro.length === r.ufs.length) partes.push(r.nome);
      else partes.push(...dentro);
    });
    return partes.length > 4
      ? `${partes.slice(0, 3).join(', ')} +${partes.length - 3}`
      : partes.join(', ');
  };

  return (
    <div className="filtro-localidade" ref={raiz}>
      <button
        type="button"
        className={`filtro-localidade-botao${marcadas.size ? ' ativo' : ''}`}
        onClick={() => setAberto((a) => !a)}
        aria-expanded={aberto}
        title="Filtrar por região e estado (várias opções)"
      >
        🗺 {resumo()} ▾
      </button>
      {aberto && (
        <div
          className="filtro-localidade-painel"
          role="dialog"
          aria-label="Regiões e estados"
          ref={painel}
          style={{ left: deslocamento }}
        >
          <div className="filtro-localidade-grupos">
            {REGIOES.map((r) => {
              const dentro = r.ufs.filter((uf) => marcadas.has(uf)).length;
              return (
                <fieldset key={r.nome} className="filtro-localidade-grupo">
                  <legend>
                    <label>
                      <input
                        type="checkbox"
                        checked={dentro === r.ufs.length}
                        ref={(el) => {
                          if (el) el.indeterminate = dentro > 0 && dentro < r.ufs.length;
                        }}
                        onChange={() => alternarRegiao(r)}
                      />
                      {r.nome}
                    </label>
                  </legend>
                  {r.ufs.map((uf) => (
                    <label key={uf} title={NOMES_UF[uf]}>
                      <input
                        type="checkbox"
                        checked={marcadas.has(uf)}
                        onChange={() => alternarUf(uf)}
                      />
                      {uf} <span className="filtro-localidade-nome">{NOMES_UF[uf]}</span>
                    </label>
                  ))}
                </fieldset>
              );
            })}
          </div>
          <div className="filtro-localidade-acoes">
            <button type="button" onClick={() => onChange([])} disabled={marcadas.size === 0}>
              Limpar
            </button>
            <button type="button" onClick={() => setAberto(false)}>Fechar</button>
          </div>
        </div>
      )}
    </div>
  );
}
