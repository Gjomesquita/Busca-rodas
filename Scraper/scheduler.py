"""Scheduler multi-monitoramento — Fase 2 de docs/DESENHO_MONITORAMENTOS.md.

- B-019: jobs APScheduler INDEPENDENTES por Monitoramento — cada execucao
  grava 1 Verificacao propria (registrar_verificacao com monitoramento_id
  explicito) e a falha de um nao atrasa os outros.
- B-027: lock assincrono POR FONTE — duas execucoes simultaneas nao batem
  juntas no mesmo site (o delay 2-5s por request segue no motor). O lock
  e compartilhado com o fluxo manual/CLI (main.py) para valer sistema todo.
- Persistencia/restore: a fonte da verdade e a TABELA monitoramento —
  no startup os jobs dos monitoramentos Ativos voltam (aposenta
  cron_config.json).
- B-017/Q17: preset aplica ao pacote inteiro; `diario` roda todos os
  parametros juntos na hora escolhida (trigger CronTrigger alinhado ao
  relogio — o restore apos restart recomeca no mesmo horario de parede).
- Agenda humanizada (global, todas as fontes): jitter (SCRAPER_JITTER_SEGUNDOS,
  padrao 300) e janela diurna (SCRAPER_JANELA_DIURNA, padrao 07:00-23:00 em
  America/Sao_Paulo) nos presets de intervalo; `diario` e `cron` ficam como estao.
- B-018: push por execucao do Monitoramento (copy "N novidade(s) em
  '<titulo>'"), respeitando `notificar`.
- B-029: queda de preco vista pelo Monitoramento sai num push proprio
  ("N queda(s) de preco em '<titulo>'"), com o mesmo toggle.
- B-026: falha de execucao registrada em `ultima_falha` — SEM push (Q13).
- B-022: execucao so roda monitoramento Ativo (estado re-checado no disparo).
"""
import asyncio
import logging
import os
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.combining import OrTrigger
from apscheduler.triggers.cron import CronTrigger

from engines.adaptive_scraper import AdaptiveScraper
from engines.pattern_manager import PatternManager
from notification_service import NotificationService
from offer_store import OfferStore

TZ = 'America/Sao_Paulo'

logger = logging.getLogger(__name__)


JITTER_PADRAO_SEGUNDOS = 300
JANELA_PADRAO = '07:00-23:00'

# passo (em minutos) de cada preset de intervalo
_PASSO_PRESET_MIN = {'30m': 30, '1h': 60, '2h': 120, '6h': 360, '12h': 720}


def _jitter_segundos() -> int:
    """Jitter global (env SCRAPER_JITTER_SEGUNDOS; 0 desliga).

    Vale para os presets de intervalo; o APScheduler soma um atraso
    aleatorio de 0..jitter segundos ao disparo. Valor invalido -> padrao.
    """
    bruto = os.getenv('SCRAPER_JITTER_SEGUNDOS')
    if bruto is None or not bruto.strip():
        return JITTER_PADRAO_SEGUNDOS
    try:
        valor = int(bruto.strip())
        if valor < 0:
            raise ValueError
        return valor
    except ValueError:
        logger.warning(
            "SCRAPER_JITTER_SEGUNDOS invalido (%r) — usando padrao de %ds",
            bruto, JITTER_PADRAO_SEGUNDOS)
        return JITTER_PADRAO_SEGUNDOS


def _janela_diurna() -> Optional[Tuple[int, int]]:
    """Janela diurna global (env SCRAPER_JANELA_DIURNA='HH:MM-HH:MM').

    Retorna (inicio, fim) em minutos desde 00:00, intervalo semiaberto
    [inicio, fim). `off`/vazio desliga; formato invalido ou inicio >= fim
    desliga com aviso (nunca derruba o app).
    """
    bruto = os.getenv('SCRAPER_JANELA_DIURNA')
    if bruto is None:
        bruto = JANELA_PADRAO
    bruto = bruto.strip()
    if bruto == '' or bruto.lower() == 'off':
        return None
    m = re.fullmatch(r'(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})', bruto)
    if m:
        h1, m1, h2, m2 = (int(g) for g in m.groups())
        if h1 <= 23 and h2 <= 23 and m1 <= 59 and m2 <= 59:
            inicio, fim = h1 * 60 + m1, h2 * 60 + m2
            if inicio < fim:
                return inicio, fim
    logger.warning(
        "SCRAPER_JANELA_DIURNA invalida (%r; esperado 'HH:MM-HH:MM' com "
        "inicio < fim) — janela diurna desligada", bruto)
    return None


def _trigger_preset_na_janela(passo_min: int, janela: Tuple[int, int],
                              timezone: str, jitter: int):
    """Disparos = inicio, inicio+passo, ... enquanto < fim (mesmo dia).

    Agrupa por minuto e junta grupos com as mesmas horas num unico
    CronTrigger; so cai em OrTrigger quando nao ha expressao cron unica
    (ex.: 30m com janela iniciando em minuto desalinhado do fim).
    """
    inicio, fim = janela
    grupos: Dict[int, List[int]] = {}
    for t in range(inicio, fim, passo_min):
        grupos.setdefault(t % 60, []).append(t // 60)
    por_horas: Dict[Tuple[int, ...], List[int]] = {}
    for minuto, horas in grupos.items():
        por_horas.setdefault(tuple(sorted(set(horas))), []).append(minuto)
    triggers = [
        CronTrigger(hour=','.join(map(str, horas)),
                    minute=','.join(map(str, sorted(minutos))),
                    timezone=timezone, jitter=jitter or None)
        for horas, minutos in por_horas.items()
    ]
    if len(triggers) == 1:
        return triggers[0]
    return OrTrigger(triggers, jitter=jitter or None)


def _hhmm(minutos: int) -> str:
    return f'{minutos // 60:02d}:{minutos % 60:02d}'


def agenda_info() -> Dict[str, Any]:
    """Agenda vigente (janela, jitter e disparos diarios de cada preset).

    Fonte unica para o front montar os rotulos de frequencia: editar
    SCRAPER_JANELA_DIURNA / SCRAPER_JITTER_SEGUNDOS muda as frases sem tocar
    em codigo. `horarios` e None quando a janela esta desligada (presets
    seguem o relogio de parede, 24h).
    """
    janela = _janela_diurna()
    presets = {
        preset: {
            'passo_minutos': passo,
            'horarios': [_hhmm(t) for t in range(janela[0], janela[1], passo)]
            if janela else None,
        }
        for preset, passo in _PASSO_PRESET_MIN.items()
    }
    return {
        'janela': {
            'ativa': janela is not None,
            'inicio': _hhmm(janela[0]) if janela else None,
            'fim': _hhmm(janela[1]) if janela else None,
        },
        'jitter_segundos': _jitter_segundos(),
        'presets': presets,
    }


def _trigger_de_frequencia(frequencia: str, hora_diario: Optional[str] = None,
                           cron: Optional[str] = None,
                           timezone: str = TZ) -> CronTrigger:
    """B-017: trigger do job a partir do preset do Monitoramento.

    `cron` (avançado opcional, coluna derivada) tem prioridade sobre o
    preset quando preenchido. Presets de intervalo recebem jitter global e,
    com a janela diurna ativa, ancoram no inicio dela (ex.: 6h -> 07/13/19);
    com a janela desligada, ficam alinhados ao relogio de parede como antes.
    `diario` e `cron` nao sofrem janela nem jitter.
    """
    if cron:
        return CronTrigger.from_crontab(cron, timezone=timezone)
    if frequencia in _PASSO_PRESET_MIN:
        jitter = _jitter_segundos()
        janela = _janela_diurna()
        if janela is not None:
            return _trigger_preset_na_janela(
                _PASSO_PRESET_MIN[frequencia], janela, timezone, jitter)
        j = jitter or None
        if frequencia == '30m':
            return CronTrigger(minute='*/30', timezone=timezone, jitter=j)
        if frequencia == '1h':
            return CronTrigger(minute=0, timezone=timezone, jitter=j)
        hora = {'2h': 2, '6h': 6, '12h': 12}[frequencia]
        return CronTrigger(hour=f'*/{hora}', minute=0, timezone=timezone,
                           jitter=j)
    if frequencia == 'diario':
        if not (isinstance(hora_diario, str) and len(hora_diario) == 5
                and hora_diario[2] == ':' and hora_diario[:2].isdigit()
                and hora_diario[3:].isdigit()):
            raise ValueError(
                f"diario exige hora_diario 'HH:MM' (recebido: {hora_diario!r})")
        hh, mm = int(hora_diario[:2]), int(hora_diario[3:])
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError(f"hora_diario fora da faixa: {hora_diario!r}")
        return CronTrigger(hour=hh, minute=mm, timezone=timezone)
    raise ValueError(f'frequencia invalida: {frequencia!r}')


class FonteLocks:
    """B-027 — lock assincrono por Fonte (nome do site/Fonte).

    Instancia unica do processo (FONTES): execucoes agendadas, o fluxo
    manual (/scrape) e o CLI compartilham os mesmos locks, garantindo que
    ninguem bata juntos no mesmo site.
    """

    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}

    def get(self, fonte: str) -> asyncio.Lock:
        lock = self._locks.get(fonte)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[fonte] = lock
        return lock


FONTES = FonteLocks()


class MonitoramentoScheduler:
    """Um job APScheduler por Monitoramento Ativo (B-019).

    Dependencias injetaveis (store/scraper/sites/notificador) para testes
    sem rede; em producao os defaults conversam com o banco real e o motor
    de scraping real.
    """

    def __init__(self,
                 store: Optional[OfferStore] = None,
                 scraper: Optional[Any] = None,
                 sites: Optional[Any] = None,
                 notificador: Optional[Any] = None,
                 scheduler: Optional[AsyncIOScheduler] = None):
        self.store = store or OfferStore()
        self._scraper = scraper                    # default: AdaptiveScraper()
        self._sites = sites                        # lista ou callable
        self.notificador = notificador             # default: NotificationService()
        self.scheduler = scheduler or AsyncIOScheduler(timezone=TZ)

    # ------------------------------------------------------------------
    # Agendamento (B-016/B-017/B-022 — API da Fase 3 consome daqui)
    # ------------------------------------------------------------------

    @staticmethod
    def id_job(monitoramento_id: int) -> str:
        return f'monitoramento-{monitoramento_id}'

    @property
    def rodando(self) -> bool:
        return self.scheduler.running

    def jobs(self) -> List[Any]:
        return self.scheduler.get_jobs() if self.scheduler.running else []

    def agendar(self, monitoramento: Dict[str, Any]) -> Optional[str]:
        """Agrega (ou re-agenda) o job de um Monitoramento Ativo.

        B-022: estado != ativo (pausado/arquivado) NAO agenda — e remove
        job remanescente. Id do job e estavel (replace_existing=True).
        """
        mid = monitoramento['id']
        if monitoramento.get('estado') != 'ativo':
            self.remover(mid)
            return None
        trigger = _trigger_de_frequencia(
            monitoramento['frequencia'],
            monitoramento.get('hora_diario'),
            monitoramento.get('cron'),
        )
        self.scheduler.add_job(
            self.executar_monitoramento,
            trigger,
            args=[mid],
            id=self.id_job(mid),
            name=f"Monitoramento: {monitoramento['titulo']}",
            replace_existing=True,
            coalesce=True,            # restart acumulado dispara 1x
            max_instances=1,          # o mesmo monitoramento nao se acumula
            misfire_grace_time=3600,
        )
        return self.id_job(mid)

    def reagendar(self, monitoramento_id: int) -> Optional[str]:
        """B-017: edicao de frequencia re-agenda na hora (leitura fresca)."""
        return self.agendar(self.store.obter_monitoramento(monitoramento_id))

    def remover(self, monitoramento_id: int) -> bool:
        try:
            self.scheduler.remove_job(self.id_job(monitoramento_id))
            return True
        except JobLookupError:
            return False

    def restaurar(self) -> int:
        """Restore no startup: jobs a partir da tabela monitoramento.

        Aposenta cron_config.json — a frequencia vive no Monitoramento.
        Reconcilia: monitoramento nao-ativo perde job remanescente.
        Retorna quantos jobs ficaram agendados.
        """
        agendados = 0
        for mon in self.store.listar_monitoramentos():
            if mon['estado'] == 'ativo' and self.agendar(mon):
                agendados += 1
            else:
                self.remover(mon['id'])
        print(f"Scheduler multi-monitoramento: "
              f"{agendados} job(s) restaurado(s) do banco")
        return agendados

    def start(self) -> None:
        if not self.scheduler.running:
            self.scheduler.start()

    def shutdown(self, wait: bool = True) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=wait)

    # ------------------------------------------------------------------
    # Execucao (B-019/B-022/B-026/B-018)
    # ------------------------------------------------------------------

    async def executar_monitoramento(self, monitoramento_id: int) -> None:
        """Corpo do job: 1 execucao = 1 Verificacao propria (B-019)."""
        tag = self.id_job(monitoramento_id)
        try:
            mon = self.store.obter_monitoramento(monitoramento_id)
        except LookupError:
            print(f"[{tag}] monitoramento sumiu do banco — execucao ignorada")
            return
        if mon['estado'] != 'ativo':
            # B-022: pausado/arquivado nao executa (re-checado no disparo —
            # cobre pausa entre o agendamento e o tick).
            print(f"[{tag}] estado '{mon['estado']}' — execucao pulada (B-022)")
            return

        params = self.store.listar_parametros(monitoramento_id)
        if not params:
            print(f"[{tag}] sem parametros — nada a buscar")
            return

        fontes = self._listar_fontes()
        resultados: List[Dict[str, Any]] = []
        falhas: List[str] = []
        for fonte in fontes:
            try:
                # B-027: lock por Fonte — dois Monitoramentos simultaneos
                # nao batem juntos no mesmo site (delay 2-5s segue no motor).
                async with FONTES.get(fonte):
                    ofertas = await self._scrape(fonte, params)
                resultados.extend(ofertas)
            except Exception as fonte_error:
                # B-019: falha de uma fonte nao atrasa as outras
                falhas.append(f'{fonte}: {fonte_error}')
                print(f"[{tag}] falha na fonte {fonte}: {fonte_error}")

        if falhas and len(falhas) == len(fontes):
            # B-026: todas as fontes falharam — registra falha, sem push
            self.store.registrar_execucao(
                monitoramento_id, ok=False, mensagem='; '.join(falhas))
            return

        try:
            resumo = self.store.registrar_verificacao(
                resultados, origem='agendado',
                monitoramento_id=monitoramento_id)
        except Exception as store_error:
            self.store.registrar_execucao(
                monitoramento_id, ok=False,
                mensagem=f'falha ao persistir verificacao: {store_error}')
            return

        self.store.registrar_execucao(monitoramento_id, ok=True)
        if falhas:
            # Falha parcial tambem vai para ultima_falha (gravada DEPOIS do
            # ok, fica mais recente): uma Fonte bloqueada (ex.: ML exigindo
            # login) nao pode sumir no log so porque as outras responderam.
            self.store.registrar_execucao(
                monitoramento_id, ok=False,
                mensagem='parcial — ' + '; '.join(falhas))
            print(f"[{tag}] execucao parcial: {len(falhas)} fonte(s) falharam")
        print(f"[{tag}] verificacao {resumo['verificacao_id']} persistida:"
              f" {len(resumo.get('novidades', []))} novidade(s),"
              f" {len(resumo.get('reaparecidos', []))} reaparecido(s),"
              f" {len(resumo.get('quedas_preco', []))} queda(s) de preco")
        self._notificar_novidades(mon, resumo)

    # ------------------------------------------------------------------
    # Dependencias (lazy — testes injetam fakes)
    # ------------------------------------------------------------------

    async def _scrape(self, fonte: str, params: List[Dict[str, Any]]):
        scraper = self._scraper or AdaptiveScraper()
        return await scraper.scrape_site(fonte, params)

    def _listar_fontes(self) -> List[str]:
        if self._sites is None:
            return PatternManager().get_all_sites()
        return list(self._sites) if not callable(self._sites) \
            else list(self._sites())

    def _notificar_novidades(self, mon: Dict[str, Any],
                             resumo: Dict[str, Any]) -> None:
        """B-018: push por execucao do Monitoramento, respeitando `notificar`."""
        if not mon.get('notificar'):
            return
        notificador = self.notificador or NotificationService()
        try:
            if resumo.get('novidades'):
                notificador.send_new_offers_notification(
                    resumo['novidades'],
                    verificacao_id=resumo['verificacao_id'],
                    titulo_monitoramento=mon['titulo'],
                    monitoramento_id=mon['id'],
                )
            if resumo.get('reaparecidos'):
                notificador.send_new_offers_notification(
                    resumo['reaparecidos'],
                    tipo='reaparecido',
                    titulo_monitoramento=mon['titulo'],
                    monitoramento_id=mon['id'],
                )
            if resumo.get('quedas_preco'):
                # B-029: push proprio de queda de preco (D8: separado)
                notificador.send_new_offers_notification(
                    resumo['quedas_preco'],
                    tipo='queda_preco',
                    titulo_monitoramento=mon['titulo'],
                    monitoramento_id=mon['id'],
                )
        except Exception as notify_error:
            print(f"[{self.id_job(mon['id'])}] erro ao notificar: {notify_error}")


_scheduler_singleton: Optional[MonitoramentoScheduler] = None


def get_monitoramento_scheduler() -> MonitoramentoScheduler:
    """Singleton do processo (api.py); testes constroem instancias proprias."""
    global _scheduler_singleton
    if _scheduler_singleton is None:
        _scheduler_singleton = MonitoramentoScheduler()
    return _scheduler_singleton
