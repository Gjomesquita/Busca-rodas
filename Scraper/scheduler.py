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
- B-018: push por execucao do Monitoramento (copy "N novidade(s) em
  '<titulo>'"), respeitando `notificar`.
- B-029: queda de preco vista pelo Monitoramento sai num push proprio
  ("N queda(s) de preco em '<titulo>'"), com o mesmo toggle.
- B-026: falha de execucao registrada em `ultima_falha` — SEM push (Q13).
- B-022: execucao so roda monitoramento Ativo (estado re-checado no disparo).
"""
import asyncio
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from engines.adaptive_scraper import AdaptiveScraper
from engines.pattern_manager import PatternManager
from notification_service import NotificationService
from offer_store import OfferStore

TZ = 'America/Sao_Paulo'


def _trigger_de_frequencia(frequencia: str, hora_diario: Optional[str] = None,
                           cron: Optional[str] = None,
                           timezone: str = TZ) -> CronTrigger:
    """B-017: trigger do job a partir do preset do Monitoramento.

    `cron` (avançado opcional, coluna derivada) tem prioridade sobre o
    preset quando preenchido; presets ficam alinhados ao relogio de parede.
    """
    if cron:
        return CronTrigger.from_crontab(cron, timezone=timezone)
    if frequencia == '30m':
        return CronTrigger(minute='*/30', timezone=timezone)
    if frequencia == '1h':
        return CronTrigger(minute=0, timezone=timezone)
    if frequencia == '2h':
        return CronTrigger(hour='*/2', minute=0, timezone=timezone)
    if frequencia == '6h':
        return CronTrigger(hour='*/6', minute=0, timezone=timezone)
    if frequencia == '12h':
        return CronTrigger(hour='*/12', minute=0, timezone=timezone)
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
