import { useEffect, useMemo, useState } from 'react';
import { criarIndice } from '../utils/proximidade';

// Tabela de municipios do IBGE (~70 KB comprimido), carregada so quando
// algum componente precisa dela. Devolve a lista e o indice para busca.
export default function useMunicipios() {
  const [municipios, setMunicipios] = useState(null);

  useEffect(() => {
    let cancelado = false;
    import('../data/municipios.json').then((m) => {
      if (!cancelado) setMunicipios(m.default);
    });
    return () => { cancelado = true; };
  }, []);

  const indice = useMemo(() => (municipios ? criarIndice(municipios) : null), [municipios]);
  return { municipios, indice };
}
