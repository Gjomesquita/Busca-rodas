from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import os
import json
from typing import List, Dict, Any, Optional
from datetime import datetime

from notification_service import NotificationService
from difference_detector import DifferenceDetector
from offer_store import OfferStore, REFERENCIA_NAO_INFORMADA
from engines.adaptive_scraper import AdaptiveScraper
from engines.pattern_manager import PatternManager
from scheduler import get_monitoramento_scheduler, FONTES, agenda_info
from fonte_estado import situacao_fonte
from ml_sessao import status_sessao

app = FastAPI(title="Vehicle Scraper API")

# Allow local web dev (explicit origins required when allow_credentials=True)
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)

BASE_DIR = os.path.dirname(__file__)
RESULTS_PATH = os.path.join(BASE_DIR, 'results', 'resultados.json')
PARAMETERS_PATH = os.path.join(BASE_DIR, 'config', 'parameters.json')
# Initialize services
notification_service = NotificationService()
difference_detector = DifferenceDetector()
offer_store = OfferStore()
# Scheduler multi-monitoramento (Fase 2): 1 job por Monitoramento Ativo,
# fonte da verdade = tabela monitoramento (aposenta cron_config.json).
monitoramento_scheduler = get_monitoramento_scheduler()

# Global state
is_scraping = False
last_scrape_time = None


@app.get("/health")
def health() -> Dict[str, str]:
	return {"status": "ok"}


# ------------------------------------------------------------------
# Busca Avulsa (B-025) — busca na hora, NAO grava nada
# ------------------------------------------------------------------

def _parametros_salvos() -> List[Dict[str, Any]]:
    """Parametros salvos (retrocompat: frontend atual chama /scrape sem corpo)."""
    try:
        with open(PARAMETERS_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="parameters.json not found")
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


def _validar_parametros_avulso(parametros: Any) -> List[Dict[str, Any]]:
    """B-025: parametros digitados na hora — cada bloco exige `modelo`."""
    if not isinstance(parametros, list) or not parametros:
        raise HTTPException(status_code=400,
                            detail="'parametros' deve ser uma lista nao vazia")
    for p in parametros:
        if not isinstance(p, dict) or not str(p.get('modelo') or '').strip():
            raise HTTPException(status_code=400,
                                detail="cada parametro exige 'modelo' nao vazio")
        for campo in ('preco_min', 'preco_max', 'ano_min', 'ano_max'):
            valor = p.get(campo)
            if valor is None:
                continue
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise HTTPException(status_code=400,
                                    detail=f"'{campo}' deve ser numerico")
    return parametros


@app.post("/scrape")
async def scrape_avulso(payload: Optional[Dict[str, Any]] = None):
    """Busca Avulsa (B-025): parâmetros digitados na hora, NAO grava nada.

    Sem persistencia (nem SQLite, nem resultados.json) e sem notificacao —
    os resultados vao na propria resposta e vivem so na sessao. O lock por
    Fonte (B-027) vale aqui tambem: a busca avulsa nao bate junto com as
    execucoes agendadas no mesmo site.
    """
    global is_scraping, last_scrape_time

    if is_scraping:
        raise HTTPException(status_code=409,
                            detail="ja existe uma busca em andamento")

    if payload and 'parametros' in payload:
        parametros = _validar_parametros_avulso(payload.get('parametros'))
    elif not payload:
        # Frontend atual (a aba nova so chega na Fase 4) chama POST /scrape
        # sem corpo: usa os parametros salvos e CONTINUA sem gravar nada.
        parametros = _validar_parametros_avulso(_parametros_salvos())
    else:
        raise HTTPException(status_code=400, detail="'parametros' e obrigatorio")

    sites_disponiveis = PatternManager().get_all_sites()
    fontes = payload.get('fontes') if payload else None
    if fontes is None:
        fontes = sites_disponiveis
    else:
        if (not isinstance(fontes, list) or not fontes
                or not all(isinstance(f, str) for f in fontes)):
            raise HTTPException(status_code=400,
                                detail="'fontes' deve ser uma lista de nomes de sites")
        desconhecidas = [f for f in fontes if f not in sites_disponiveis]
        if desconhecidas:
            raise HTTPException(status_code=400,
                                detail=f"fontes desconhecidas: {desconhecidas}")

    scraper = AdaptiveScraper()
    resultados: List[Dict[str, Any]] = []
    is_scraping = True
    last_scrape_time = datetime.now()
    try:
        for fonte in fontes:
            try:
                async with FONTES.get(fonte):
                    ofertas = await scraper.scrape_site(fonte, parametros)
                resultados.extend(ofertas)
            except Exception as fonte_error:
                print(f"Busca avulsa: falha na fonte {fonte}: {fonte_error}")
    finally:
        is_scraping = False
    return JSONResponse(content=resultados, media_type="application/json")


@app.get("/results")
async def get_results():
	if not os.path.exists(RESULTS_PATH):
		return JSONResponse(content=[], media_type="application/json")
	try:
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			data: List[Dict[str, Any]] = json.load(f)
		return JSONResponse(content=data, media_type="application/json")
	except Exception as error:
		return JSONResponse(status_code=500, content={"error": str(error)})


@app.get("/parameters")
async def get_parameters():
	try:
		with open(PARAMETERS_PATH, 'r', encoding='utf-8') as f:
			data = json.load(f)
		return JSONResponse(content=data, media_type="application/json")
	except FileNotFoundError:
		raise HTTPException(status_code=404, detail="parameters.json not found")
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.put("/parameters")
async def put_parameters(payload: List[Dict[str, Any]]):
	try:
		os.makedirs(os.path.dirname(PARAMETERS_PATH), exist_ok=True)
		with open(PARAMETERS_PATH, 'w', encoding='utf-8') as f:
			json.dump(payload, f, ensure_ascii=False, indent=2)
		return {"status": "saved"}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# Notification endpoints
@app.post("/notifications/subscribe")
async def subscribe_notifications(subscription: Dict[str, Any]):
	"""Subscribe to push notifications"""
	success = notification_service.add_subscription(subscription)
	if success:
		return {"status": "subscribed"}
	else:
		raise HTTPException(status_code=500, detail="Failed to subscribe")


@app.delete("/notifications/unsubscribe")
async def unsubscribe_notifications(endpoint: str):
	"""Unsubscribe from push notifications"""
	success = notification_service.remove_subscription(endpoint)
	if success:
		return {"status": "unsubscribed"}
	else:
		raise HTTPException(status_code=500, detail="Failed to unsubscribe")


@app.get("/notifications/subscriptions")
async def get_subscriptions():
	"""Get current notification subscriptions"""
	return {"subscriptions": notification_service.subscriptions}


@app.post("/notifications/test")
async def test_notifications():
	"""Send a real Web Push test notification to all subscriptions"""
	try:
		summary = notification_service.send_notification(
			title="🔔 Teste de Notificação",
			body="Esta é uma notificação de teste real do Buscador de Veículos",
			data={"type": "test"}
		)
		return {"status": "ok", **summary}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# Ofertas endpoints (design: docs/DESENHO_ABA_OFERTAS.md)
def _listar_ofertas_response(**kwargs):
    """Corpo comum de /ofertas e /monitoramentos/{id}/ofertas (B-020)."""
    try:
        return offer_store.listar_anuncios(**kwargs)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))



@app.get("/ofertas/sites")
async def ofertas_sites():
	"""Sites distintos com anuncios — alimenta o dropdown de filtro de site."""
	try:
		return {"sites": offer_store.listar_sites()}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/ofertas")
async def listar_ofertas(
    page: int = 1,
    size: int = 50,
    sort: str = 'ultimo_visto',
    dir: str = 'desc',
    favorito: Optional[bool] = None,
    site: Optional[str] = None,
    uf: Optional[str] = None,
    regiao: Optional[str] = None,
    preco_min: Optional[float] = None,
    preco_max: Optional[float] = None,
    localizacao: Optional[str] = None,
    q: Optional[str] = None,
    excluido: Optional[bool] = None,
):
    """Listagem paginada de anuncios (B-003) com filtros de preco/site/localizacao.

    B-013: excluido=None (default) lista so ativos; true lista so os excluidos.
    """
    return _listar_ofertas_response(
        page=page, size=size, sort=sort, direction=dir,
        favorito=favorito, site=site, uf=uf, regiao=regiao,
        preco_min=preco_min, preco_max=preco_max,
        localizacao=localizacao, q=q, excluido=excluido,
    )


@app.get("/ofertas/excluidos")
async def contar_excluidos():
    """Total de anuncios excluidos — contador discreto do frontend."""
    try:
        return {"total": offer_store.contar_excluidos()}
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/ofertas/{anuncio_id}/exclusao")
async def alternar_exclusao(anuncio_id: int, payload: Dict[str, Any]):
    """Exclusao do anuncio (B-012/B-015) — espelha o contrato de /favorito.

    Idempotente; exclusao e temporaria: reaparecer na fonte des-faz (B-014).
    """
    excluido = payload.get('excluido')
    if not isinstance(excluido, bool):
        raise HTTPException(status_code=400, detail="'excluido' deve ser boolean")
    try:
        offer_store.alternar_exclusao(anuncio_id, excluido)
        return {"status": "ok", "excluido": excluido}
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/ofertas/{anuncio_id}/favorito")
async def alternar_favorito(anuncio_id: int, payload: Dict[str, Any]):
	"""Toggle de favorito sobre o anuncio (B-004)"""
	favorito = payload.get('favorito')
	if not isinstance(favorito, bool):
		raise HTTPException(status_code=400, detail="'favorito' deve ser boolean")
	try:
		offer_store.alternar_favorito(anuncio_id, favorito)
		return {"status": "ok", "favorito": favorito}
	except LookupError as error:
		raise HTTPException(status_code=404, detail=str(error))
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/ofertas/novidades")
async def ofertas_novidades(page: int = 1, size: int = 50):
	"""Novidades nao vistas (B-010)"""
	try:
		return offer_store.novidades_nao_vistas(page=page, size=size)
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/verificacoes")
async def listar_verificacoes(limit: int = 50):
	"""Lista de verificacoes para auditoria/debug do deep-link"""
	return {"verificacoes": offer_store.listar_verificacoes(limit=limit)}


@app.get("/verificacoes/{verificacao_id}/novidades")
async def novidades_da_verificacao(verificacao_id: int):
	"""Ofertas descobridoras da verificacao (B-005, deep-link da notificacao)"""
	return {
		"verificacao_id": verificacao_id,
		"novidades": offer_store.ofertas_da_verificacao(verificacao_id),
	}


@app.post("/verificacoes/{verificacao_id}/vista")
async def marcar_vista(verificacao_id: int, payload: Optional[Dict[str, Any]] = None):
	"""Marca verificacao como Vista (B-009). Idempotente; body opcional."""
	vista = (payload or {}).get('vista', True)
	if not isinstance(vista, bool):
		raise HTTPException(status_code=400, detail="'vista' deve ser boolean")
	try:
		offer_store.marcar_vista(verificacao_id, vista)
		return {"status": "ok", "vista": vista}
	except LookupError as error:
		raise HTTPException(status_code=404, detail=str(error))
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.post("/verificacoes/vista-todas")
async def marcar_todas_vistas():
	"""Marca todas as verificacoes nao-vistas com novidades (B-011)"""
	try:
		marcadas = offer_store.marcar_todas_vistas()
		return {"status": "ok", "marcadas": marcadas}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# ------------------------------------------------------------------
# Monitoramentos (Fase 3 — desenho docs/DESENHO_MONITORAMENTOS.md §5)
# ------------------------------------------------------------------

def _proximas_execucoes() -> Dict[str, Optional[str]]:
    """Proximo disparo por job (id `monitoramento-{id}`), via scheduler."""
    return {str(job.id): str(job.next_run_time)
            for job in monitoramento_scheduler.jobs()}


def _obter_monitoramento_ou_404(monitoramento_id: int) -> Dict[str, Any]:
    try:
        return offer_store.obter_monitoramento(monitoramento_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))


@app.get("/monitoramentos")
async def listar_monitoramentos_endpoint():
    """Painel (B-016/B-024): estado, proxima execucao, badge e contagens."""
    contagens = offer_store.resumo_monitoramentos()
    proximas = _proximas_execucoes()
    items = []
    for mon in offer_store.listar_monitoramentos():
        resumo = contagens.get(mon['id'], {})
        items.append({
            **mon,
            'n_ofertas': resumo.get('n_ofertas', 0),
            'n_novidades': resumo.get('n_novidades', 0),
            'proxima_execucao': proximas.get(f'monitoramento-{mon["id"]}'),
        })
    return {"monitoramentos": items, "total": len(items)}


@app.post("/monitoramentos")
async def criar_monitoramento_endpoint(payload: Dict[str, Any]):
    """B-016: cria o Monitoramento (nasce Ativo) e ja agenda o job."""
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="corpo deve ser um objeto")
    titulo = payload.get('titulo')
    frequencia = payload.get('frequencia')
    if not isinstance(titulo, str) or not titulo.strip():
        raise HTTPException(status_code=400, detail="'titulo' obrigatorio")
    if not isinstance(frequencia, str):
        raise HTTPException(status_code=400,
                            detail="'frequencia' obrigatoria (preset 30m|1h|2h|6h|12h|diario)")
    notificar = payload.get('notificar', True)
    if not isinstance(notificar, bool):
        raise HTTPException(status_code=400, detail="'notificar' deve ser boolean")
    parametros = payload.get('parametros') or []
    if not isinstance(parametros, list):
        raise HTTPException(status_code=400, detail="'parametros' deve ser uma lista")
    try:
        monitoramento_id = offer_store.criar_monitoramento(
            titulo, frequencia, parametros,
            notificar=notificar, hora_diario=payload.get('hora_diario'),
            referencia=payload.get('referencia'))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    mon = _obter_monitoramento_ou_404(monitoramento_id)
    return {**mon, 'job_id': monitoramento_scheduler.agendar(mon)}


@app.get("/monitoramentos/{monitoramento_id}")
async def obter_monitoramento_endpoint(monitoramento_id: int):
    """Um Monitoramento com parametros, contagens e proxima execucao."""
    mon = _obter_monitoramento_ou_404(monitoramento_id)
    resumo = offer_store.resumo_monitoramentos().get(monitoramento_id, {})
    return {
        **mon,
        'parametros': offer_store.listar_parametros(monitoramento_id),
        'n_ofertas': resumo.get('n_ofertas', 0),
        'n_novidades': resumo.get('n_novidades', 0),
        'proxima_execucao': _proximas_execucoes().get(
            f'monitoramento-{monitoramento_id}'),
    }


@app.patch("/monitoramentos/{monitoramento_id}")
async def editar_monitoramento(monitoramento_id: int, payload: Dict[str, Any]):
    """B-017: edita titulo/parametros/frequencia/notificar e re-agenda na hora."""
    if not isinstance(payload, dict) or not payload:
        raise HTTPException(status_code=400, detail="corpo vazio")
    for campo in ('titulo', 'frequencia', 'hora_diario'):
        if campo in payload and payload[campo] is not None \
                and not isinstance(payload[campo], str):
            raise HTTPException(status_code=400, detail=f"'{campo}' deve ser texto")
    if 'notificar' in payload and not isinstance(payload['notificar'], bool):
        raise HTTPException(status_code=400, detail="'notificar' deve ser boolean")
    if 'parametros' in payload and not isinstance(payload['parametros'], list):
        raise HTTPException(status_code=400, detail="'parametros' deve ser uma lista")
    try:
        mon = offer_store.atualizar_monitoramento(
            monitoramento_id,
            titulo=payload.get('titulo'),
            frequencia=payload.get('frequencia'),
            hora_diario=payload.get('hora_diario'),
            notificar=payload.get('notificar'),
            parametros=payload.get('parametros'),
            referencia=(payload['referencia'] if 'referencia' in payload
                        else REFERENCIA_NAO_INFORMADA),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {**mon, 'job_id': monitoramento_scheduler.reagendar(monitoramento_id)}


@app.post("/monitoramentos/{monitoramento_id}/estado")
async def alternar_estado_monitoramento(monitoramento_id: int, payload: Dict[str, Any]):
    """B-022: ativo executa; pausado interrompe (retomavel); arquivado sem agendar."""
    estado = payload.get('estado') if isinstance(payload, dict) else None
    try:
        offer_store.alternar_estado_monitoramento(monitoramento_id, estado)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    return {
        "status": "ok",
        "id": monitoramento_id,
        "estado": estado,
        "job_id": monitoramento_scheduler.reagendar(monitoramento_id),
    }


@app.delete("/monitoramentos/{monitoramento_id}")
async def deletar_monitoramento_endpoint(monitoramento_id: int):
    """B-023: DESTRUTIVO — verificacoes, ofertas e marcacoes do dono somem."""
    try:
        offer_store.deletar_monitoramento(monitoramento_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    monitoramento_scheduler.remover(monitoramento_id)
    return {"status": "deletado", "id": monitoramento_id}


@app.get("/monitoramentos/{monitoramento_id}/ofertas")
async def ofertas_do_monitoramento(
    monitoramento_id: int,
    page: int = 1,
    size: int = 50,
    sort: str = 'ultimo_visto',
    dir: str = 'desc',
    favorito: Optional[bool] = None,
    site: Optional[str] = None,
    uf: Optional[str] = None,
    regiao: Optional[str] = None,
    preco_min: Optional[float] = None,
    preco_max: Optional[float] = None,
    localizacao: Optional[str] = None,
    q: Optional[str] = None,
    excluido: Optional[bool] = None,
):
    """B-020: a lista do monitoramento — mesmos filtros da /ofertas, escopo do dono."""
    return _listar_ofertas_response(
        page=page, size=size, sort=sort, direction=dir,
        favorito=favorito, site=site, uf=uf, regiao=regiao,
        preco_min=preco_min, preco_max=preco_max,
        localizacao=localizacao, q=q, excluido=excluido,
        monitoramento_id=monitoramento_id,
    )


@app.get("/monitoramentos/{monitoramento_id}/novidades")
async def novidades_do_monitoramento(monitoramento_id: int, page: int = 1, size: int = 50):
    """B-010 no escopo: novidades nao vistas do dono (badge do banner)."""
    try:
        return offer_store.novidades_nao_vistas(page=page, size=size,
                                                monitoramento_id=monitoramento_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/monitoramentos/{monitoramento_id}/vista-todas")
async def marcar_vistas_do_monitoramento(monitoramento_id: int):
    """B-011 no escopo: marca todas as novidades nao vistas do dono."""
    try:
        marcadas = offer_store.marcar_todas_vistas(monitoramento_id=monitoramento_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))
    return {"status": "ok", "marcadas": marcadas}


def _marcacao_escopada(monitoramento_id: int, payload: Dict[str, Any], campo: str):
    """B-021: marca favorito/excluido no escopo (monitoramento, anuncio)."""
    anuncio_id = payload.get('anuncio_id')
    estado = payload.get(campo)
    if not isinstance(anuncio_id, int) or isinstance(anuncio_id, bool):
        raise HTTPException(status_code=400, detail="'anuncio_id' deve ser inteiro")
    if not isinstance(estado, bool):
        raise HTTPException(status_code=400, detail=f"'{campo}' deve ser boolean")
    try:
        if campo == 'favorito':
            offer_store.alternar_favorito(anuncio_id, estado,
                                          monitoramento_id=monitoramento_id)
        else:
            offer_store.alternar_exclusao(anuncio_id, estado,
                                          monitoramento_id=monitoramento_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))
    return {"status": "ok", "anuncio_id": anuncio_id, campo: estado}


@app.post("/monitoramentos/{monitoramento_id}/favorito")
async def favorito_no_monitoramento(monitoramento_id: int, payload: Dict[str, Any]):
    """B-021: favorito escopado (corpo: anuncio_id + favorito)."""
    return _marcacao_escopada(monitoramento_id, payload, 'favorito')


@app.post("/monitoramentos/{monitoramento_id}/exclusao")
async def exclusao_no_monitoramento(monitoramento_id: int, payload: Dict[str, Any]):
    """B-021: exclusao escopada (corpo: anuncio_id + excluido)."""
    return _marcacao_escopada(monitoramento_id, payload, 'excluido')


@app.get("/agenda")
async def get_agenda():
	"""Janela diurna, jitter e disparos de cada preset (rotulos do front)."""
	return agenda_info()


# Scheduler multi-monitoramento (Fase 2 — aposenta /cron/start e
# /cron/stop do cron global: a frequencia vive no Monitoramento).
@app.get("/cron/status")
async def get_cron_status():
	"""Visao do scheduler multi-monitoramento (jobs por Monitoramento)."""
	jobs = [{"id": job.id, "name": job.name, "next_run": str(job.next_run_time)}
		for job in monitoramento_scheduler.jobs()]
	return {
		"running": monitoramento_scheduler.rodando,
		"jobs": jobs,
		"is_scraping": is_scraping,
		"last_scrape": last_scrape_time.isoformat() if last_scrape_time else None
	}


# Status da sessao de cada Fonte que exige login (padrao `session`), por chave
_STATUS_SESSAO = {"ml": status_sessao}


@app.get("/fontes/estado")
async def get_fontes_estado():
	"""Fontes com sessao logada: ativa, ausente, expirada (pausada) ou renovada.

	O front consulta isto para o banner "sessao expirada" e o titulo da aba.
	"""
	patterns = PatternManager()
	fontes = []
	for nome in patterns.get_all_sites():
		pattern = patterns.get_site_pattern(nome)
		status = _STATUS_SESSAO.get(pattern.get("session") or "")
		if status is not None:
			fontes.append(situacao_fonte(nome, pattern, status()))
	return {"fontes": fontes}


# Statistics endpoints
@app.get("/stats/scrape")
async def get_scrape_stats():
	"""Get scraping statistics"""
	return difference_detector.get_scrape_stats()


@app.get("/stats/offers")
async def get_offer_stats():
	"""Get current offer statistics"""
	try:
		if not os.path.exists(RESULTS_PATH):
			return {"error": "No results found"}
		
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			offers = json.load(f)
		
		return difference_detector.get_offer_statistics(offers)
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


@app.get("/stats/differences")
async def get_differences():
	"""Get information about new offers since last scrape"""
	try:
		if not os.path.exists(RESULTS_PATH):
			return {"new_offers": [], "stats": {}}
		
		with open(RESULTS_PATH, 'r', encoding='utf-8') as f:
			current_offers = json.load(f)
		
		# Read-only detection: does not consume/update the scrape history
		new_offers = difference_detector.detect_new_offers(current_offers, update_history=False)
		
		return {
			"new_offers": new_offers,
			"new_count": len(new_offers),
			"total_count": len(current_offers),
			"stats": difference_detector.get_scrape_stats()
		}
	except Exception as error:
		raise HTTPException(status_code=500, detail=str(error))


# Startup event
@app.on_event("startup")
async def startup_event():
	"""Initialize services on startup"""
	print("Starting Vehicle Scraper API...")
	print("Notification service initialized")
	print("Difference detector initialized")
	print("Scheduler initialized")

		# Restore: jobs por Monitoramento a partir do banco (Fase 2)
	try:
		monitoramento_scheduler.start()
		monitoramento_scheduler.restaurar()
	except Exception as error:
		print(f"Falha ao restaurar jobs de monitoramentos: {error}")


# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
	"""Cleanup on shutdown"""
	print("Shutting down Vehicle Scraper API...")
	monitoramento_scheduler.shutdown()
	print("Scheduler stopped")
