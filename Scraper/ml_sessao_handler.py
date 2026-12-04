"""Handler do protocolo `mlsessao://` — botao "Renovar sessao" do app.

O navegador nao executa programas locais, e o backend (Docker) nao abre janela
no PC. O Windows resolve: `instalar_protocolo_ml.py` registra `mlsessao://` na
conta do usuario e o link do app chama ESTE script, que abre o Chrome (perfil
isolado) para o login manual e salva a sessao em data/ (o container a le pelo
volume).

Seguranca: qualquer pagina pode disparar um link `mlsessao://...`, entao
- so a acao exata `login` e aceita; o resto da URL (caminho, query, hash) e
  IGNORADO e nunca vira argumento de comando;
- uma trava (data/ml_login.lock) impede abrir varias janelas de login, e o
  pior que um link malicioso consegue e abrir a tela de login do ML.
"""
import asyncio
import os
import sys
import time
from typing import Optional
from urllib.parse import urlparse

import ml_sessao

ACAO_VALIDA = 'login'
LOCK_PATH = os.path.join(ml_sessao.DATA_DIR, 'ml_login.lock')
LOG_PATH = os.path.join(ml_sessao.DATA_DIR, 'ml_sessao_handler.log')
LOCK_TTL_SEGUNDOS = 15 * 60   # login (10 min) + folga; trava velha e descartada


def acao_da_url(url: str) -> Optional[str]:
    """'login' se a URL e exatamente `mlsessao://login` (barra final aceita)."""
    try:
        p = urlparse((url or '').strip().strip('"'))
    except ValueError:
        return None
    if p.scheme.lower() != 'mlsessao':
        return None
    # mlsessao://login e mlsessao://login/ (host + caminho vazio) ou
    # mlsessao:login (so caminho). Estrito: qualquer caminho extra recusa —
    # nada da URL e usado, mas nao ha motivo para aceitar o que nao pedimos.
    if p.netloc:
        acao = p.netloc.lower() if p.path in ('', '/') else None
    else:
        acao = p.path.strip('/').lower()
    return ACAO_VALIDA if acao == ACAO_VALIDA else None


def adquirir_lock(path: str = LOCK_PATH, ttl: float = LOCK_TTL_SEGUNDOS,
                  agora=time.time) -> bool:
    """True se esta execucao pode seguir; False se ja ha um login em andamento."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if agora() - os.path.getmtime(path) < ttl:
                    return False
                os.remove(path)          # trava velha (processo morreu): descarta
            except OSError:
                return False
            continue
        with os.fdopen(fd, 'w') as f:
            f.write(str(os.getpid()))
        return True
    return False


def liberar_lock(path: str = LOCK_PATH) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _executar(argv) -> int:
    print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] chamado com: {argv[1:]!r}")
    if len(argv) < 2 or acao_da_url(argv[1]) != ACAO_VALIDA:
        print('ignorado: so a acao `mlsessao://login` e aceita')
        return 2
    if not adquirir_lock(LOCK_PATH):
        print('ignorado: ja existe um login em andamento')
        return 0
    try:
        caminho = asyncio.run(ml_sessao.login_interativo())
        print('sessao salva em', caminho)
        return 0
    except Exception as erro:
        print('login nao concluido:', repr(erro))
        return 1
    finally:
        liberar_lock(LOCK_PATH)


def main(argv) -> int:
    # sem console (pythonw): tudo vai para o log, que e o unico lugar onde um
    # erro do login aparece
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    antes = sys.stdout, sys.stderr
    with open(LOG_PATH, 'a', encoding='utf-8', buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            return _executar(argv)
        finally:
            sys.stdout, sys.stderr = antes


if __name__ == '__main__':
    sys.exit(main(sys.argv))
