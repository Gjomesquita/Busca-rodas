"""Registra (ou remove) o protocolo `mlsessao://` no Windows.

    python instalar_protocolo_ml.py            # instala (uma vez)
    python instalar_protocolo_ml.py --remover  # desfaz

Escreve so em HKEY_CURRENT_USER\\Software\\Classes\\mlsessao: vale para o seu
usuario, nao pede administrador e `--remover` apaga tudo. O comando registrado
chama ml_sessao_handler.py com o Python que rodou este instalador (pythonw
quando existir, para nao abrir console). Se a pasta do projeto mudar de lugar,
rode o instalador de novo.

Na primeira vez que o link `mlsessao://login` e clicado, o Chrome pergunta se
pode abrir o aplicativo: marque "sempre permitir".
"""
import os
import sys
from typing import Any, Optional

CHAVE = r'Software\Classes\mlsessao'
HANDLER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ml_sessao_handler.py')


def python_sem_console(python_exe: str) -> str:
    """pythonw.exe ao lado do python.exe, se existir (login sem janela de console)."""
    pasta, nome = os.path.split(python_exe)
    if nome.lower() == 'python.exe':
        candidato = os.path.join(pasta, 'pythonw.exe')
        if os.path.exists(candidato):
            return candidato
    return python_exe


def montar_comando(python_exe: str, handler: str = HANDLER) -> str:
    """Linha de comando do registro; %1 recebe a URL clicada (entre aspas)."""
    return f'"{python_sem_console(python_exe)}" "{handler}" "%1"'


def instalar(winreg: Any, comando: str, chave: str = CHAVE) -> None:
    raiz = winreg.HKEY_CURRENT_USER
    with winreg.CreateKeyEx(raiz, chave, 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, 'URL:Renovar sessao do Mercado Livre')
        winreg.SetValueEx(k, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKeyEx(raiz, chave + r'\shell\open\command', 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, '', 0, winreg.REG_SZ, comando)


def remover(winreg: Any, chave: str = CHAVE) -> bool:
    """Apaga as subchaves de baixo para cima; False se nao estava instalado."""
    raiz = winreg.HKEY_CURRENT_USER
    removeu = False
    for sub in (chave + r'\shell\open\command', chave + r'\shell\open',
                chave + r'\shell', chave):
        try:
            winreg.DeleteKey(raiz, sub)
            removeu = True
        except FileNotFoundError:
            pass
    return removeu


def main(argv: list, winreg: Optional[Any] = None) -> int:
    if winreg is None:
        try:
            import winreg  # type: ignore
        except ImportError:
            print('Este instalador e so para Windows (modulo winreg ausente).')
            return 1
    if '--remover' in argv[1:]:
        print('Protocolo removido.' if remover(winreg) else 'O protocolo nao estava instalado.')
        return 0
    comando = montar_comando(sys.executable)
    instalar(winreg, comando)
    print('Protocolo mlsessao:// instalado para o seu usuario.')
    print('Comando registrado:', comando)
    print('Agora o botao "Renovar sessao" do app abre o login do Mercado Livre.')
    print('Na primeira vez o Chrome pergunta se pode abrir o link: marque "sempre permitir".')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
