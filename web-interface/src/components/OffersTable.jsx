import React, { useEffect, useMemo, useState } from 'react';
import { Box, Group, Pagination, Paper, Stack, Text } from '@mantine/core';
import { listarSites, SORT_OPTIONS } from '../services/offersService';
import FiltroLocalidade from './FiltroLocalidade';
import { AnuncioCartao, AnuncioLinha } from './AnuncioItem';
import useMunicipios from '../hooks/useMunicipios';
import { buscarMunicipio, proximidadeDoAnuncio } from '../utils/proximidade';
import {
  listarOfertasDoMonitoramento,
  novidadesDoMonitoramento,
  favoritoNoMonitoramento,
  exclusaoNoMonitoramento,
  marcarVistasDoMonitoramento
} from '../services/monitoramentosService';

// Campos textuais/numericos que passam pelo debounce (evita request a cada tecla)
const LIMPAR_DEBOUNCE = { q: '', localizacao: '', preco_min: '', preco_max: '' };

/**
 * Lista de ofertas de UM Monitoramento (design B-020): banner de novidades,
 * filtros, ordenacao, paginacao, favorito e exclusao — tudo no escopo do dono
 * (props.monitoramentoId). Cada anuncio aparece como linha com foto (3B) no
 * computador e como cartao compacto (3C) no celular — AnuncioItem.jsx.
 */
export default function OffersTable({ monitoramentoId, excluidosInicial, referencia }) {
  const [items, setItems] = useState([]);
  // Distancia: cidade de referencia do PROPRIO Monitoramento (salva no servidor).
  // A tabela de municipios carrega sob demanda (hooks/useMunicipios).
  const { indice: indiceMunicipios } = useMunicipios();
  const minhaCidade = useMemo(
    () => (referencia && indiceMunicipios
      ? buscarMunicipio(indiceMunicipios, referencia.cidade, referencia.uf)
      : null),
    [referencia, indiceMunicipios]
  );
  const [meta, setMeta] = useState({ total: 0, page: 1, pages: 1 });
  const [loading, setLoading] = useState(true);        // primeira carga: tela cheia
  const [refreshing, setRefreshing] = useState(false); // recargas: mantem a tabela (e o foco) vivos
  const [error, setError] = useState(null);
  const [primeiraCarga, setPrimeiraCarga] = useState(true);
  // Opcao A: banner de novidades — carregado ANTES da marcacao de Vista (B-011)
  // para que "abrir a aba consuma o que ele ia mostrar" nao aconteca
  const [novidadesBanner, setNovidadesBanner] = useState(null); // {total, items} | null

  const [filtros, setFiltros] = useState({
    q: '',
    site: '',
    favorito: '',
    preco_min: '',
    preco_max: '',
    localizacao: '',
    ufs: [],          // estados marcados no filtro de localidade (vazio = todos)
    sort: 'ultimo_visto',
    dir: 'desc',
    excluido: false
  });
  const [page, setPage] = useState(1);
  // Lista de UFs vira texto para o array de dependencias (nova lista com o
  // mesmo conteudo nao dispara outra carga)
  const ufsChave = filtros.ufs.join(',');
  // Contador discreto de excluidos — banner de descoberta (desenho §5.4)
  const [contagemExcluidos, setContagemExcluidos] = useState(0);
  // Debounce dos filtros textuais/numericos: evita request a cada tecla
  const [debounced, setDebounced] = useState(LIMPAR_DEBOUNCE);
  // Sites distintos para o dropdown — carregados uma unica vez
  const [sites, setSites] = useState([]);

  useEffect(() => {
    listarSites()
      .then((d) => setSites(d.sites || []))
      .catch((e) => console.warn('Falha ao carregar sites para o filtro:', e));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(prev => {
        const proximo = {
          q: filtros.q,
          localizacao: filtros.localizacao,
          preco_min: filtros.preco_min,
          preco_max: filtros.preco_max
        };
        // identidade preservada quando nada mudou: nao dispara request a toa
        return (
          prev.q === proximo.q &&
          prev.localizacao === proximo.localizacao &&
          prev.preco_min === proximo.preco_min &&
          prev.preco_max === proximo.preco_max
        ) ? prev : proximo;
      });
    }, 350);
    return () => clearTimeout(t);
  }, [filtros.q, filtros.localizacao, filtros.preco_min, filtros.preco_max]);

  const carregarContagemExcluidos = () => {
    // Escopo do dono (B-021): conta so as exclusoes deste Monitoramento
    listarOfertasDoMonitoramento(monitoramentoId, { excluido: true, size: 1 })
      .then((d) => setContagemExcluidos(d.total || 0))
      .catch((e) => console.warn('Falha ao contar excluídos:', e));
  };

  const carregar = async () => {
    if (primeiraCarga) {
      setLoading(true);
    } else {
      setRefreshing(true);
    }
    setError(null);
    try {
      // Opcao A: na PRIMEIRA carga (antes de marcar Vista), pega as novidades
      // nao vistas do Monitoramento para o banner — depois a marcacao (B-011)
      // pode consumir. O deep-link do push (B-018) chega aqui tambem.
      if (primeiraCarga) {
        try {
          const nov = await novidadesDoMonitoramento(monitoramentoId, 1, 5);
          setNovidadesBanner({ total: nov.total, items: nov.items || [] });
        } catch (e) {
          console.warn('Falha ao carregar novidades para o banner:', e);
          setNovidadesBanner(null);
        }
      }
      const data = await listarOfertasDoMonitoramento(monitoramentoId, {
        page,
        size: 50,
        sort: filtros.sort,
        dir: filtros.dir,
        favorito: filtros.favorito === '' ? undefined : filtros.favorito === 'true',
        site: filtros.site || undefined,
        uf: filtros.ufs.length ? filtros.ufs.join(',') : undefined,
        preco_min: debounced.preco_min === '' ? undefined : debounced.preco_min,
        preco_max: debounced.preco_max === '' ? undefined : debounced.preco_max,
        localizacao: debounced.localizacao || undefined,
        q: debounced.q || undefined,
        excluido: filtros.excluido ? true : undefined
      });
      setItems(data.items || []);
      setMeta({ total: data.total, page: data.page, pages: data.pages });
      carregarContagemExcluidos();
    } catch (e) {
      setError(e.message);
      setItems([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
      setPrimeiraCarga(false);
    }
  };

  useEffect(() => {
    carregar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [monitoramentoId, page, filtros.sort, filtros.dir, filtros.favorito, filtros.site, ufsChave, filtros.excluido, debounced]);

  // B-011 no escopo: abrir a lista do Monitoramento marca as novidades dele como
  // Vistas — dispara quando a primeira carga termina (loading false). Recargas
  // usam refreshing, entao este efeito NAO re-dispara a cada filtro/tecla.
  useEffect(() => {
    if (!loading) {
      marcarVistasDoMonitoramento(monitoramentoId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [monitoramentoId, loading]);

  // Deep-link do push de reaparicao (QA #1): abre direto no modo Excluidos
  useEffect(() => {
    if (excluidosInicial) {
      alternarModoExcluidos(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [excluidosInicial]);

  const toggleFavorito = async (item) => {
    try {
      await favoritoNoMonitoramento(monitoramentoId, item.id, !item.favorito);
      setItems(prev => prev.map(it =>
        it.id === item.id ? { ...it, favorito: !item.favorito } : it
      ));
    } catch (e) {
      console.error('Falha ao favoritar:', e);
    }
  };

  // B-012: exclusão otimista — remove a linha imediatamente, POST em
  // background; erro → recarrega a listagem (rollback do item).
  const excluirAnuncio = async (item) => {
    setItems(prev => prev.filter(it => it.id !== item.id));
    setMeta(prev => ({ ...prev, total: Math.max(0, prev.total - 1) }));
    setContagemExcluidos(c => c + 1);
    try {
      await exclusaoNoMonitoramento(monitoramentoId, item.id, true);
    } catch (e) {
      console.error('Falha ao excluir anúncio:', e);
      carregar(); // rollback: traz o item de volta com o estado real
    }
  };

  // B-015: reverter exclusão a partir do modo "Excluídos".
  const restaurarAnuncio = async (item) => {
    setItems(prev => prev.filter(it => it.id !== item.id));
    setMeta(prev => ({ ...prev, total: Math.max(0, prev.total - 1) }));
    setContagemExcluidos(c => Math.max(0, c - 1));
    try {
      await exclusaoNoMonitoramento(monitoramentoId, item.id, false);
    } catch (e) {
      console.error('Falha ao restaurar anúncio:', e);
      carregar();
    }
  };

  const setFiltro = (campo, valor) => {
    setFiltros(prev => ({ ...prev, [campo]: valor }));
    setPage(1);
  };


  const temFiltrosAtivos = useMemo(
    () => filtros.q || filtros.site || filtros.localizacao || filtros.ufs.length > 0 ||
      filtros.preco_min !== '' || filtros.preco_max !== '' || filtros.favorito !== '' ||
      filtros.excluido,
    [filtros]
  );

  // Entrar no modo Excluidos: ordena pela exclusao mais recente (desenho §4);
  // sair: volta ao padrao da aba. Cliques no header seguem livres depois.
  const alternarModoExcluidos = (ativo) => {
    setFiltros(prev => ({
      ...prev,
      excluido: ativo,
      sort: ativo ? 'excluido_em' : 'ultimo_visto',
      dir: 'desc'
    }));
    setPage(1);
  };

  const linksNovos = useMemo(
    () => new Set((novidadesBanner?.items || []).map(n => n.link)),
    [novidadesBanner]
  );
  const acoes = {
    onFavorito: toggleFavorito,
    onExcluir: excluirAnuncio,
    onRestaurar: restaurarAnuncio,
  };

  // Apenas a PRIMEIRA carga troca a tela; recargas mantem a arvore montada
  // (o input de busca nao perde o foco)
  if (loading) return <div className="offers-loading">Carregando ofertas...</div>;

  return (
    <div
      className="offers-table-container"
      style={{ opacity: refreshing ? 0.6 : 1, transition: 'opacity 0.15s' }}
    >
      {error && <div className="offers-error">Erro: {error}</div>}

      {novidadesBanner && novidadesBanner.total > 0 && (
        <div className="offers-banner offers-banner-novidades">
          <span>
            🆕 {novidadesBanner.total} novidade(s) desde sua última visita
            {novidadesBanner.items.length > 0 && (
              <ul className="banner-novidades-lista">
                {novidadesBanner.items.map(n => (
                  <li key={n.link}>
                    <a href={n.link} target="_blank" rel="noopener noreferrer">
                      {n.titulo && n.titulo.length > 50 ? n.titulo.slice(0, 50) + '…' : n.titulo}
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </span>
          <button
            className="offers-clear-filter"
            onClick={() => setNovidadesBanner(null)}
            title="Dispensar (já foi marcado como visto)"
          >
            ✕ Dispensar
          </button>
        </div>
      )}
      {(
        <div className="offers-filters">
          <input
            type="search"
            placeholder="Buscar por título..."
            value={filtros.q}
            onChange={(e) => setFiltro('q', e.target.value)}
          />
          <select
            value={filtros.site}
            onChange={(e) => setFiltro('site', e.target.value)}
          >
            <option value="">Todos os sites</option>
            {sites.map(s => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <FiltroLocalidade
            ufs={filtros.ufs}
            onChange={(ufs) => setFiltro('ufs', ufs)}
          />
          <input
            type="search"
            className="offers-input-localizacao"
            placeholder="📍 Cidade ou bairro..."
            value={filtros.localizacao}
            onChange={(e) => setFiltro('localizacao', e.target.value)}
          />
          <div className="offers-price-group">
            <input
              type="number"
              className="offers-input-preco"
              min="0"
              placeholder="Preço mín"
              value={filtros.preco_min}
              onChange={(e) => setFiltro('preco_min', e.target.value)}
            />
            <span className="offers-price-sep">–</span>
            <input
              type="number"
              className="offers-input-preco"
              min="0"
              placeholder="Preço máx"
              value={filtros.preco_max}
              onChange={(e) => setFiltro('preco_max', e.target.value)}
            />
          </div>
          <select
            value={filtros.favorito}
            onChange={(e) => setFiltro('favorito', e.target.value)}
          >
            <option value="">Todos</option>
            <option value="true">★ Favoritos</option>
            <option value="false">Não favoritos</option>
          </select>
          <select
            value={filtros.excluido ? 'excluidos' : 'ativos'}
            onChange={(e) => alternarModoExcluidos(e.target.value === 'excluidos')}
            title="Excluído = anúncio que você marcou como fechado; reaparece sozinho se voltar à fonte"
          >
            <option value="ativos">Ativos</option>
            <option value="excluidos">🗑 Excluídos</option>
          </select>
          <select
            value={`${filtros.sort}:${filtros.dir}`}
            onChange={(e) => {
              const [sort, dir] = e.target.value.split(':');
              setFiltros(prev => ({ ...prev, sort, dir }));
              setPage(1);
            }}
          >
            {SORT_OPTIONS.map(opt => (
              <React.Fragment key={opt.value}>
                <option value={`${opt.value}:desc`}>{opt.label} ↓</option>
                <option value={`${opt.value}:asc`}>{opt.label} ↑</option>
              </React.Fragment>
            ))}
          </select>
          {temFiltrosAtivos && (
            <button
              className="offers-clear-filter"
              onClick={() => {
                setFiltros({
                  q: '', site: '', favorito: '',
                  preco_min: '', preco_max: '', localizacao: '',
                  ufs: [],
                  sort: 'ultimo_visto', dir: 'desc', excluido: false
                });
                setDebounced(LIMPAR_DEBOUNCE);
                setPage(1);
              }}
            >
              ✕ Limpar filtros
            </button>
          )}
        </div>
      )}

      <Text className="offers-info" size="sm">
        {`${meta.total} anúncio(s) • página ${meta.page} de ${meta.pages}`
          + (referencia ? ` • distância até ${referencia.cidade} - ${referencia.uf}` : '')}
      </Text>

      {items.length === 0 ? (
        <Paper withBorder p="lg" radius="md">
          <Text ta="center" c="dimmed">Nenhuma oferta encontrada.</Text>
        </Paper>
      ) : (
        <>
          <Box visibleFrom="sm">
            <Stack gap="xs">
              {items.map(item => (
                <AnuncioLinha key={`${item.id}-${item.link}`} item={item}
                              proximidade={proximidadeDoAnuncio(item, minhaCidade, indiceMunicipios)}
                              nova={linksNovos.has(item.link)} {...acoes} />
              ))}
            </Stack>
          </Box>
          <Box hiddenFrom="sm">
            <Stack gap="xs">
              {items.map(item => (
                <AnuncioCartao key={`${item.id}-${item.link}`} item={item}
                               proximidade={proximidadeDoAnuncio(item, minhaCidade, indiceMunicipios)}
                               nova={linksNovos.has(item.link)} {...acoes} />
              ))}
            </Stack>
          </Box>
        </>
      )}

      {meta.pages > 1 && (
        <Group justify="center">
          <Pagination total={meta.pages} value={meta.page} onChange={setPage}
                      siblings={1} boundaries={1} size="sm" />
        </Group>
      )}

      {/* Excluidos: informacao secundaria — fica no FIM da lista, depois da
          paginacao, para nao competir com novidades e filtros no topo */}
      {contagemExcluidos > 0 && !filtros.excluido && (
        <div className="offers-banner offers-banner-excluidos">
          <span>🗑 {contagemExcluidos} anúncio(s) excluído(s) por você</span>
          <button
            className="offers-clear-filter"
            onClick={() => alternarModoExcluidos(true)}
            title="Ver lista de excluídos (é possível restaurar)"
          >
            Ver excluídos
          </button>
        </div>
      )}
    </div>
  );
}
