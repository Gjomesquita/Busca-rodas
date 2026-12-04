"""Estado das Fontes que exigem sessao logada (ex.: Mercado Livre).

Quando o site devolve o desafio, a sessao salva expirou (ou foi revogada pelo
site): abre-se um EPISODIO de bloqueio, o app avisa uma vez, as tentativas
daquela fonte ficam PAUSADAS (nao adianta bater no desafio a cada execucao) e
um unico lembrete sai depois de algumas horas. O episodio fecha quando uma
sessao NOVA e salva (login manual no PC) — a coleta seguinte valida: se o site
ainda barrar, abre-se outro episodio e o aviso sai de novo.

Persistido em data/estado_fontes.json (sobrevive a reinicio; no Docker o
volume ./Scraper:/app compartilha com o PC). Todos os instantes sao epoch
(time.time()): comparaveis entre o PC que grava a sessao e o container que le,
sem depender de fuso.

Nota: as datas dos cookies de login (~400 dias) NAO indicam a validade real —
quem decide e o servidor do site —, entao a deteccao e reativa.
"""
import json
import os
import threading
import time
from typing import Any, Callable, Dict, Optional

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
ESTADO_PATH = os.environ.get('FONTE_ESTADO_PATH', os.path.join(DATA_DIR, 'estado_fontes.json'))
LEMBRETE_HORAS_PADRAO = 6.0


def _lembrete_horas() -> float:
    try:
        valor = float(os.environ.get('FONTE_LEMBRETE_HORAS', LEMBRETE_HORAS_PADRAO))
        return valor if valor > 0 else LEMBRETE_HORAS_PADRAO
    except ValueError:
        return LEMBRETE_HORAS_PADRAO


class EstadoFontes:
    def __init__(self, path: Optional[str] = None,
                 relogio: Callable[[], float] = time.time):
        self.path = path or ESTADO_PATH
        self._relogio = relogio
        self._lock = threading.RLock()

    # -- persistencia ----------------------------------------------------

    def _ler(self) -> Dict[str, Any]:
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                dados = json.load(f)
            return dados if isinstance(dados, dict) else {}
        except (OSError, ValueError):
            return {}

    def _gravar(self, dados: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    # -- consulta --------------------------------------------------------

    def obter(self, fonte: str) -> Dict[str, Any]:
        with self._lock:
            return dict(self._ler().get(fonte) or {})

    def bloqueada(self, fonte: str) -> bool:
        return bool(self.obter(fonte).get('bloqueada'))

    def renovada(self, fonte: str, sessao_salva_ts: Optional[float]) -> bool:
        """Ha sessao salva DEPOIS do inicio do episodio de bloqueio?"""
        e = self.obter(fonte)
        return bool(e.get('bloqueada') and sessao_salva_ts
                    and sessao_salva_ts > e.get('desde_ts', 0))

    # -- transicoes ------------------------------------------------------

    def registrar_bloqueio(self, fonte: str, motivo: str) -> bool:
        """Abre o episodio. True so na transicao (aviso unico); False se ja aberto."""
        with self._lock:
            dados = self._ler()
            if (dados.get(fonte) or {}).get('bloqueada'):
                return False
            agora = self._relogio()
            dados[fonte] = {'bloqueada': True, 'desde_ts': agora,
                            'lembrete_ts': agora, 'motivo': (motivo or '')[:400]}
            self._gravar(dados)
            return True

    def limpar(self, fonte: str) -> None:
        """Fecha o episodio (sessao renovada)."""
        with self._lock:
            dados = self._ler()
            if dados.pop(fonte, None) is not None:
                self._gravar(dados)

    def deve_lembrar(self, fonte: str, horas: Optional[float] = None) -> bool:
        """True (uma vez por intervalo) enquanto o episodio segue aberto."""
        horas = horas if horas is not None else _lembrete_horas()
        with self._lock:
            dados = self._ler()
            e = dados.get(fonte) or {}
            if not e.get('bloqueada'):
                return False
            agora = self._relogio()
            if agora - e.get('lembrete_ts', e.get('desde_ts', agora)) < horas * 3600:
                return False
            e['lembrete_ts'] = agora
            dados[fonte] = e
            self._gravar(dados)
            return True


ESTADOS_FONTES = EstadoFontes()


def situacao_fonte(fonte: str, pattern: Dict[str, Any], sessao: Dict[str, Any],
                   estados: Optional[EstadoFontes] = None,
                   agora: Optional[float] = None) -> Dict[str, Any]:
    """Visao de uma fonte com sessao para o app (GET /fontes/estado).

    estado: 'ausente' (sem sessao salva), 'expirada' (bloqueada e ninguem
    renovou), 'renovada' (sessao nova, a proxima coleta valida) ou 'ativa'.
    `sessao` = status_sessao() da fonte.
    """
    estados = estados or ESTADOS_FONTES
    agora = agora if agora is not None else time.time()
    salva_ts = sessao.get('salvo_em_ts')
    episodio = estados.obter(fonte)

    if not sessao.get('existe') or not sessao.get('cookies'):
        estado = 'ausente'
    elif episodio.get('bloqueada'):
        estado = 'renovada' if estados.renovada(fonte, salva_ts) else 'expirada'
    else:
        estado = 'ativa'

    return {
        'fonte': fonte,
        'rotulo': pattern.get('label') or fonte,
        'estado': estado,
        'pausada': estado in ('ausente', 'expirada'),
        'bloqueada_desde_ts': episodio.get('desde_ts') if episodio.get('bloqueada') else None,
        'motivo': episodio.get('motivo') if episodio.get('bloqueada') else None,
        'sessao_salva_em_ts': salva_ts,
        'sessao_idade_dias': (round((agora - salva_ts) / 86400, 1) if salva_ts else None),
        'como_renovar': pattern.get('renew_hint'),
        # botao "Renovar sessao": protocolo registrado no PC (instalar_protocolo_ml.py)
        'renovar_url': pattern.get('renew_url'),
        'renovar_ajuda': pattern.get('renew_install_hint'),
    }
