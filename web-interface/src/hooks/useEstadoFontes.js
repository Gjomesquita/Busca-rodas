import { useEffect, useState } from 'react';
import { obterEstadoFontes } from '../services/fontesService';

const INTERVALO_MS = 30_000;

/**
 * Estado das fontes com sessão, atualizado a cada 30 s e ao voltar para a aba
 * (quem acabou de renovar a sessão vê o aviso sumir sem recarregar a página).
 * Falha de rede não derruba nada: mantém o último estado conhecido.
 */
export default function useEstadoFontes() {
  const [fontes, setFontes] = useState([]);

  useEffect(() => {
    let ativo = true;
    const atualizar = () => {
      obterEstadoFontes()
        .then((dados) => { if (ativo) setFontes(dados); })
        .catch(() => { /* API fora do ar: mantém o último estado */ });
    };
    const aoVoltar = () => { if (document.visibilityState === 'visible') atualizar(); };

    atualizar();
    const timer = setInterval(atualizar, INTERVALO_MS);
    document.addEventListener('visibilitychange', aoVoltar);
    window.addEventListener('focus', atualizar);
    return () => {
      ativo = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', aoVoltar);
      window.removeEventListener('focus', atualizar);
    };
  }, []);

  return fontes;
}
