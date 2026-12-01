import React, { useState } from 'react';
import { ActionIcon, Anchor, Badge, Box, Card, Group, Image, Stack, Text, Tooltip } from '@mantine/core';
import { regiaoDaUf } from '../utils/localidades';

/**
 * Um anuncio da lista do Monitoramento em dois formatos (Mantine):
 * - AnuncioLinha (3B): computador — foto a esquerda, titulo, local e datas
 *   no meio, preco e acoes a direita; uma linha por anuncio.
 * - AnuncioCartao (3C): celular — cartao compacto com foto, preco em
 *   destaque, titulo em ate duas linhas e local.
 * As acoes (favorito, excluir, restaurar) vem do OffersTable.
 */

export const formatarPreco = (preco) =>
  preco && preco > 0
    ? `R$ ${preco.toLocaleString('pt-BR', { maximumFractionDigits: 0 })}`
    : 'Sem preço';

export const formatarData = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return `${d.toLocaleDateString('pt-BR')} ${d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}`;
};

const dataCurta = (iso) =>
  iso ? new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) : '—';

const precoDo = (item) => item.preco_atual ?? item.preco;

// Local em ordem de leitura: regiao · UF · cidade. Cidade estruturada da
// coleta; sem ela (ofertas antigas, fontes sem cidade/UF) cai no texto bruto.
const localDo = (item) =>
  [item.regiao || regiaoDaUf(item.uf), item.uf, item.cidade || item.localizacao]
    .filter(Boolean)
    .join(' · ') || '—';

function Foto({ src, largura, altura }) {
  const [falhou, setFalhou] = useState(false);
  if (!src || falhou) {
    return (
      <Box
        w={largura}
        h={altura}
        bg="gray.1"
        style={{ borderRadius: 'var(--mantine-radius-sm)', flex: 'none', display: 'flex',
                 alignItems: 'center', justifyContent: 'center' }}
      >
        <Text size="xs" c="dimmed">sem foto</Text>
      </Box>
    );
  }
  return (
    <Image
      src={src}
      w={largura}
      h={altura}
      radius="sm"
      fit="cover"
      loading="lazy"
      referrerPolicy="no-referrer"
      alt=""
      style={{ flex: 'none' }}
      onError={() => setFalhou(true)}
    />
  );
}

function Acoes({ item, onFavorito, onExcluir, onRestaurar, vertical = false }) {
  const Grupo = vertical ? Stack : Group;
  return (
    <Grupo gap={4} style={{ flex: 'none' }}>
      <Tooltip label={item.favorito ? 'Remover favorito' : 'Favoritar'} withArrow>
        <ActionIcon
          variant="subtle"
          color={item.favorito ? 'yellow' : 'gray'}
          aria-label={item.favorito ? 'Remover favorito' : 'Favoritar'}
          onClick={() => onFavorito(item)}
        >
          {item.favorito ? '★' : '☆'}
        </ActionIcon>
      </Tooltip>
      {item.excluido ? (
        <Tooltip label="Restaurar — o anúncio voltou a estar ativo" withArrow>
          <ActionIcon variant="subtle" color="violet" aria-label="Restaurar"
                      onClick={() => onRestaurar(item)}>
            ↩
          </ActionIcon>
        </Tooltip>
      ) : (
        <Tooltip label="Excluir — anúncio fechado (volta sozinho se reaparecer na fonte)" withArrow>
          <ActionIcon variant="subtle" color="gray" aria-label="Excluir"
                      onClick={() => onExcluir(item)}>
            🗑
          </ActionIcon>
        </Tooltip>
      )}
    </Grupo>
  );
}

function Titulo({ item, linhas }) {
  return (
    <Anchor
      href={item.link}
      target="_blank"
      rel="noopener noreferrer"
      c="dark"
      fw={500}
      size="sm"
      lineClamp={linhas}
      title={item.titulo}
    >
      {item.titulo || 'Sem título'}
    </Anchor>
  );
}

// Barra vertical na cor da distancia ate a cidade do usuario (sem cor = sem barra).
function BarraProximidade({ cor }) {
  if (!cor) return null;
  return (
    <Box
      w={5}
      aria-hidden="true"
      style={{ alignSelf: 'stretch', background: cor, borderRadius: 4, flex: 'none' }}
    />
  );
}

const estiloExcluido = (item) => (item.excluido ? { opacity: 0.6 } : undefined);

/** 3B — computador: uma linha por anuncio. */
export function AnuncioLinha({ item, nova, proximidade, ...acoes }) {
  return (
    <Card withBorder padding="xs" radius="md" style={estiloExcluido(item)}>
      <Group wrap="nowrap" gap="md">
        <BarraProximidade cor={proximidade?.cor} />
        <Foto src={item.imagem} largura={112} altura={78} />
        <Stack gap={4} style={{ flex: 1, minWidth: 0 }}>
          <Group gap={6} wrap="nowrap">
            <Titulo item={item} linhas={1} />
            {nova && <Badge size="xs" variant="light" color="violet" style={{ flex: 'none' }}>Nova</Badge>}
          </Group>
          <Group gap={6} wrap="nowrap">
            <Text size="sm" fw={700} lineClamp={1} title={item.localizacao || ''} style={{ minWidth: 0 }}>
              {localDo(item)}
            </Text>
            {proximidade && (
              <Text
                component="span"
                size="sm"
                fw={700}
                title={`${proximidade.rotulo} da sua cidade`}
                style={{ color: proximidade.corTexto, whiteSpace: 'nowrap', flex: 'none' }}
              >
                {proximidade.rotulo}
              </Text>
            )}
          </Group>
          <Text size="xs" c="dimmed">
            {item.site || '—'} · 1ª vez {dataCurta(item.primeira_vez ?? item.capturada_em)}
            {' · '}última {formatarData(item.ultimo_visto ?? item.capturada_em)}
            {item.excluido && item.excluido_em ? ` · excluído em ${formatarData(item.excluido_em)}` : ''}
          </Text>
        </Stack>
        <Text fw={700} size="lg" style={{ whiteSpace: 'nowrap' }}>
          {formatarPreco(precoDo(item))}
        </Text>
        <Acoes item={item} {...acoes} />
      </Group>
    </Card>
  );
}

/** 3C — celular: cartao compacto. */
export function AnuncioCartao({ item, nova, proximidade, ...acoes }) {
  return (
    <Card withBorder padding="xs" radius="md" style={estiloExcluido(item)}>
      <Group wrap="nowrap" gap="sm" align="flex-start">
        <BarraProximidade cor={proximidade?.cor} />
        <Foto src={item.imagem} largura={84} altura={84} />
        <Stack gap={2} style={{ flex: 1, minWidth: 0 }}>
          <Group gap={6} wrap="nowrap" justify="space-between">
            <Text fw={700}>{formatarPreco(precoDo(item))}</Text>
            {nova && <Badge size="xs" variant="light" color="violet">Nova</Badge>}
          </Group>
          <Titulo item={item} linhas={2} />
          <Group gap={6} wrap="nowrap">
            <Text size="sm" fw={700} lineClamp={1} title={item.localizacao || ''} style={{ minWidth: 0 }}>
              {localDo(item)}
            </Text>
            {proximidade && (
              <Text
                component="span"
                size="sm"
                fw={700}
                title={`${proximidade.rotulo} da sua cidade`}
                style={{ color: proximidade.corTexto, whiteSpace: 'nowrap', flex: 'none' }}
              >
                {proximidade.rotulo}
              </Text>
            )}
          </Group>
          <Text size="xs" c="dimmed" lineClamp={1}>
            {item.site || '—'} · {dataCurta(item.ultimo_visto ?? item.capturada_em)}
          </Text>
        </Stack>
        <Acoes item={item} {...acoes} vertical />
      </Group>
    </Card>
  );
}
