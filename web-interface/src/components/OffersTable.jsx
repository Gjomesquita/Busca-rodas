import React, { useEffect, useMemo, useState } from 'react';
import {
  listarOfertas,
  listarSites,
  novidadesDaVerificacao,
  listarNovidadesNaoVistas,
  alternarFavorito,
  alternarExclusao,
  contarExcluidos,
  marcarVista,
  marcarTodasVistas,
  SORT_OPTIONS
} from '../services/offersService';

// Truncamento de display (titulo e localizacao chegam sujos de algumas fontes)
const truncar = (texto, max) => {
  if (!texto) return '—';
  const t = String(texto).trim();
  return t.length > max ? t.slice(0, max).trimEnd() + '…' : t;
};

const LIMITE_TITULO = 60;
const LIMITE_LOCALIZACAO = 20;

// Preco simplificado: numero puro, sem R$, sem centavos
const formatarPreco = (preco) =>
  preco && preco > 0
    ? preco.toLocaleString('pt-BR', { maximumFractionDigits: 0 })
    : '—';

const formatarData = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleDateString('pt-BR') + ' ' + d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
};

// Campos textuais/numericos que passam pelo debounce (evita request a cada tecla)
const LIMPAR_DEBOUNCE = { q: '', localizacao: '', preco_min: '', preco_max: '' };

/**
 * Tabela paginada da aba Ofertas (design B-007/B-011).
 * props.verificacaoId: se presente (deep-link da notificação), mostra só as
 * novidades daquela verificação e a marca como Vista (B-006).
 */
export default function OffersTable({ verificacaoId, onLimparFiltro, excluidosInicial }) {
  const [items, setItems] = useState([]);
  const [meta, setMeta] = useState({ total: 0, page: 1, pages: 1 });
  const [loading, setLoading] = useState(true);        // primeira carga: tela cheia
  const [refreshing, setRefreshing] = useState(false); // recargas: mantem a tabela (e o foco) vivos
  const [error, setError] = useState(null);
  const [primeiraCarga, setPrimeiraCarga] = useState(true);
  const [modoVerificacao, setModoVerificacao] = useState(false);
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
    sort: 'ultimo_visto',
    dir: 'desc',
    excluido: false
  });
  const [page, setPage] = useState(1);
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
    contarExcluidos()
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
      if (verificacaoId) {
        // Deep-link: novidades da verificação + marca como Vista (B-006)
        const data = await novidadesDaVerificacao(verificacaoId);
        setItems(data.novidades || []);
        setMeta({ total: (data.novidades || []).length, page: 1, pages: 1 });
        setModoVerificacao(true);
        marcarVista(verificacaoId);
      } else {
        // Opcao A: na PRIMEIRA carga (antes de marcar Vista), pega as novidades
        // nao vistas para o banner — depois a marcacao (B-011) pode consumir
        if (primeiraCarga) {
          try {
            const nov = await listarNovidadesNaoVistas(1, 5);
            setNovidadesBanner({ total: nov.total, items: nov.items || [] });
          } catch (e) {
            console.warn('Falha ao carregar novidades para o banner:', e);
            setNovidadesBanner(null);
          }
        }
        const data = await listarOfertas({
          page,
          size: 50,
          sort: filtros.sort,
          dir: filtros.dir,
          favorito: filtros.favorito === '' ? undefined : filtros.favorito === 'true',
          site: filtros.site || undefined,
          preco_min: debounced.preco_min === '' ? undefined : debounced.preco_min,
          preco_max: debounced.preco_max === '' ? undefined : debounced.preco_max,
          localizacao: debounced.localizacao || undefined,
          q: debounced.q || undefined,
          excluido: filtros.excluido ? true : undefined
        });
        setItems(data.items || []);
        setMeta({ total: data.total, page: data.page, pages: data.pages });
        setModoVerificacao(false);
        carregarContagemExcluidos();
      }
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
  }, [verificacaoId, page, filtros.sort, filtros.dir, filtros.favorito, filtros.site, filtros.excluido, debounced]);

  // B-011: acessar a aba (sem deep-link) marca tudo como Vista — dispara
  // quando a primeira carga termina (loading false). Recargas usam refreshing,
  // entao este efeito NAO re-dispara a cada filtro/tecla.
  useEffect(() => {
    if (!verificacaoId && !loading) {
      marcarTodasVistas();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [verificacaoId, loading]);

  // Deep-link do push de reaparicao (QA #1): abre direto no modo Excluidos
  useEffect(() => {
    if (excluidosInicial) {
      alternarModoExcluidos(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [excluidosInicial]);

  const toggleFavorito = async (item) => {
    try {
      await alternarFavorito(item.id, !item.favorito);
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
      await alternarExclusao(item.id, true);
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
      await alternarExclusao(item.id, false);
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
    () => filtros.q || filtros.site || filtros.localizacao ||
      filtros.preco_min !== '' || filtros.preco_max !== '' || filtros.favorito !== '' ||
      filtros.excluido,
    [filtros]
  );

  // Ordenacao por clique no cabecalho: mesma coluna alterna asc/desc
  const ordenar = (campo) => {
    setFiltros(prev =>
      prev.sort === campo
        ? { ...prev, sort: campo, dir: prev.dir === 'asc' ? 'desc' : 'asc' }
        : { ...prev, sort: campo, dir: 'asc' }
    );
    setPage(1);
  };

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

  const seta = (campo) =>
    filtros.sort === campo ? (filtros.dir === 'asc' ? '↑' : '↓') : '';

  // Apenas a PRIMEIRA carga troca a tela; recargas mantem a arvore montada
  // (o input de busca nao perde o foco)
  if (loading) return <div className="offers-loading">Carregando ofertas...</div>;

  return (
    <div
      className="offers-table-container"
      style={{ opacity: refreshing ? 0.6 : 1, transition: 'opacity 0.15s' }}
    >
      {error && <div className="offers-error">Erro: {error}</div>}

      {contagemExcluidos > 0 && !filtros.excluido && !modoVerificacao && (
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

      {novidadesBanner && novidadesBanner.total > 0 && !modoVerificacao && (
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
      {modoVerificacao && (
        <div className="offers-banner">
          <span>
            🆕 Novidades da verificação #{verificacaoId} ({items.length})
          </span>
          <button className="offers-clear-filter" onClick={onLimparFiltro}>
            ✕ Limpar filtro
          </button>
        </div>
      )}

      {!modoVerificacao && (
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
          <input
            type="search"
            className="offers-input-localizacao"
            placeholder="📍 Localização..."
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

      <div className="offers-info">
        {modoVerificacao
          ? `${items.length} novidade(s)`
          : `${meta.total} anúncio(s) • página ${meta.page}/${meta.pages}`}
      </div>

      <table className="offers-table">
        <thead>
          <tr>
            <th className="col-fav">★</th>
            <th className="col-thumb">Foto</th>
            <th className="th-sort" onClick={() => ordenar('titulo')}>Título {seta('titulo')}</th>
            <th className="th-sort" onClick={() => ordenar('preco')}>Preço {seta('preco')}</th>
            <th className="th-sort" onClick={() => ordenar('site')}>Site {seta('site')}</th>
            <th className="th-sort" onClick={() => ordenar('localizacao')}>Localização {seta('localizacao')}</th>
            <th className="th-sort" onClick={() => ordenar('primeira_vez')}>Primeira vez {seta('primeira_vez')}</th>
            <th className="th-sort" onClick={() => ordenar('ultimo_visto')}>Última vez {seta('ultimo_visto')}</th>
            <th className="col-acoes"></th>
          </tr>
        </thead>
        <tbody>
          {items.length === 0 && (
            <tr>
              <td colSpan={9} className="offers-empty">
                Nenhuma oferta encontrada.
              </td>
            </tr>
          )}
          {items.map(item => (
            <tr
              key={`${item.id}-${item.link}`}
              className={`${item.favorito ? 'row-fav' : ''} ${item.excluido ? 'row-excluido' : ''}`.trim()}
              title={item.excluido && item.excluido_em ? `Excluído em ${formatarData(item.excluido_em)}` : undefined}
            >
              <td className="col-fav">
                <button
                  className={`fav-star ${item.favorito ? 'active' : ''}`}
                  title={item.favorito ? 'Remover favorito' : 'Favoritar'}
                  onClick={() => toggleFavorito(item)}
                >
                  {item.favorito ? '★' : '☆'}
                </button>
              </td>
              <td className="col-thumb">
                {item.imagem ? (
                  <img
                    src={item.imagem}
                    alt=""
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    onError={(e) => { e.target.style.display = 'none'; }}
                  />
                ) : '—'}
              </td>
              <td>
                <a
                  href={item.link}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="offer-title"
                  title={item.titulo}
                >
                  {truncar(item.titulo, LIMITE_TITULO)}
                </a>
              </td>
              <td>
                {(item.preco_atual ?? item.preco) ? (
                  <span className="offer-preco">{formatarPreco(item.preco_atual ?? item.preco)}</span>
                ) : '—'}
              </td>
              <td>{item.site}</td>
              <td title={item.localizacao || ''}>{truncar(item.localizacao, LIMITE_LOCALIZACAO)}</td>
              <td>{formatarData(item.primeira_vez ?? item.capturada_em)}</td>
              <td>{formatarData(item.ultimo_visto ?? item.capturada_em)}</td>
              <td className="col-acoes">
                {item.excluido ? (
                  <>
                  <button
                    className="btn-restaurar"
                    title="Restaurar — anúncio voltou a estar ativo"
                    onClick={() => restaurarAnuncio(item)}
                  >
                    ↩
                  </button>
                  <div className="excluido-em" title={`Excluído em ${formatarData(item.excluido_em)}`}>
                    {item.excluido_em ? formatarData(item.excluido_em).slice(0, 5) : ''}
                  </div>
                </>
              ) : (
                  <button
                    className="btn-excluir"
                    title="Excluir — anúncio fechado (volta sozinho se reaparecer na fonte)"
                    onClick={() => excluirAnuncio(item)}
                  >
                    🗑
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {!modoVerificacao && meta.pages > 1 && (
        <div className="offers-pagination">
          <button disabled={meta.page <= 1} onClick={() => setPage(p => p - 1)}>
            ‹ Anterior
          </button>
          <span>Página {meta.page} de {meta.pages}</span>
          <button disabled={meta.page >= meta.pages} onClick={() => setPage(p => p + 1)}>
            Próxima ›
          </button>
        </div>
      )}
    </div>
  );
}
