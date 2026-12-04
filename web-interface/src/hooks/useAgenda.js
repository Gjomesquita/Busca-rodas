import { useEffect, useState } from 'react';
import { obterAgenda } from '../services/monitoramentosService';

// A agenda (janela diurna/jitter) só muda com a configuração do servidor:
// uma busca por sessão da página basta, compartilhada entre os componentes.
let promessa = null;

/** Agenda vigente do backend (GET /agenda) ou null enquanto carrega/indisponível. */
export default function useAgenda() {
  const [agenda, setAgenda] = useState(null);

  useEffect(() => {
    let cancelado = false;
    promessa = promessa || obterAgenda().catch(() => { promessa = null; return null; });
    promessa.then((dados) => { if (!cancelado) setAgenda(dados); });
    return () => { cancelado = true; };
  }, []);

  return agenda;
}
