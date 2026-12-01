import React, { useMemo } from 'react';
import { Select } from '@mantine/core';

/**
 * Seletor pesquisavel "Cidade - UF" da cidade de referencia do Monitoramento.
 * `cidade` = {nome, uf} | null (valor vindo do servidor, via formulario).
 * `onChange` recebe {nome, uf, lat, lon} | null — o front usa lat/lon para
 * medir a distancia; o formulario grava so {cidade, uf}.
 */
export default function SeletorMinhaCidade({ municipios, cidade, onChange, rotulo = 'Cidade de referência' }) {
  const dados = useMemo(
    () =>
      municipios
        ? municipios.map(([nome, uf]) => ({ value: `${nome}|${uf}`, label: `${nome} - ${uf}` }))
        : [],
    [municipios]
  );

  const valor = cidade ? `${cidade.nome}|${cidade.uf}` : null;

  const escolher = (chave) => {
    if (!chave || !municipios) {
      onChange(null);
      return;
    }
    const [nome, uf, lat, lon] = municipios.find(([n, u]) => `${n}|${u}` === chave) ?? [];
    onChange(nome ? { nome, uf, lat, lon } : null);
  };

  return (
    <Select
      label={rotulo}
      placeholder={municipios ? 'Digite para buscar uma cidade' : 'Carregando cidades...'}
      data={dados}
      value={valor}
      onChange={escolher}
      searchable
      clearable
      limit={40}
      nothingFoundMessage="Nenhuma cidade"
      disabled={!municipios}
      style={{ minWidth: 240 }}
    />
  );
}
