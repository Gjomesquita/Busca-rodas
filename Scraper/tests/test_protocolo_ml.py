"""Botao "Renovar sessao": protocolo mlsessao:// (handler + instalador).

Sem tocar o registro real nem abrir o Chrome: winreg e o login sao falsos.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import instalar_protocolo_ml as inst
import ml_sessao_handler as handler


# ------------------------------------------------------------------
# Handler: so a acao exata `login`, o resto da URL e ignorado
# ------------------------------------------------------------------

@pytest.mark.parametrize('url', [
    'mlsessao://login', 'mlsessao://login/', 'MLSESSAO://LOGIN', '"mlsessao://login"',
    'mlsessao:login', 'mlsessao://login/?x=1#y',
])
def test_aceita_so_login(url):
    assert handler.acao_da_url(url) == 'login'


@pytest.mark.parametrize('url', [
    '', None, 'mlsessao://', 'mlsessao://logout', 'mlsessao://login/../../calc',
    'mlsessao://loginx', 'http://login', 'mlsessao://evil.com/login',
    'mlsessao://login&calc.exe',
])
def test_rejeita_qualquer_outra_coisa(url):
    assert handler.acao_da_url(url) is None


def test_trava_impede_dois_logins_e_expira(tmp_path):
    lock = str(tmp_path / 'l.lock')
    assert handler.adquirir_lock(lock, ttl=60) is True
    assert handler.adquirir_lock(lock, ttl=60) is False                 # ja em andamento
    # trava velha (processo morreu): descartada depois do ttl
    velho = os.path.getmtime(lock) + 61
    assert handler.adquirir_lock(lock, ttl=60, agora=lambda: velho) is True
    handler.liberar_lock(lock)
    assert not os.path.exists(lock)


@pytest.fixture
def isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(handler, 'LOCK_PATH', str(tmp_path / 'l.lock'))
    monkeypatch.setattr(handler, 'LOG_PATH', str(tmp_path / 'h.log'))
    chamadas = []

    async def login_falso():
        chamadas.append('login')
        return str(tmp_path / 'ml_sessao.json')

    monkeypatch.setattr(handler.ml_sessao, 'login_interativo', login_falso)
    return chamadas, tmp_path


def test_main_faz_login_e_libera_trava(isolado):
    chamadas, tmp = isolado
    stdout = sys.stdout
    assert handler.main(['h', 'mlsessao://login']) == 0
    assert chamadas == ['login']
    assert not os.path.exists(handler.LOCK_PATH)                       # liberada
    assert sys.stdout is stdout                                         # restaura a saida
    assert 'sessao salva em' in open(handler.LOG_PATH, encoding='utf-8').read()


def test_main_ignora_url_estranha_sem_login(isolado):
    chamadas, _ = isolado
    assert handler.main(['h', 'mlsessao://outra-coisa']) == 2
    assert handler.main(['h']) == 2
    assert chamadas == []


def test_main_com_login_em_andamento_nao_abre_outro(isolado):
    chamadas, _ = isolado
    assert handler.adquirir_lock(handler.LOCK_PATH)
    assert handler.main(['h', 'mlsessao://login']) == 0
    assert chamadas == []


def test_main_registra_falha_do_login(isolado, monkeypatch):
    async def falha():
        raise TimeoutError('login nao detectado a tempo')
    monkeypatch.setattr(handler.ml_sessao, 'login_interativo', falha)
    assert handler.main(['h', 'mlsessao://login']) == 1
    assert 'TimeoutError' in open(handler.LOG_PATH, encoding='utf-8').read()
    assert not os.path.exists(handler.LOCK_PATH)


# ------------------------------------------------------------------
# Instalador (winreg falso)
# ------------------------------------------------------------------

class WinregFalso:
    HKEY_CURRENT_USER = 'HKCU'
    KEY_WRITE = 1
    REG_SZ = 1

    def __init__(self):
        self.chaves = {}

    class _Chave:
        def __init__(self, reg, nome):
            self.reg, self.nome = reg, nome

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def CreateKeyEx(self, raiz, nome, reservado, acesso):
        self.chaves.setdefault(nome, {})
        return self._Chave(self, nome)

    def SetValueEx(self, chave, nome, reservado, tipo, valor):
        self.chaves[chave.nome][nome] = valor

    def DeleteKey(self, raiz, nome):
        if nome not in self.chaves:
            raise FileNotFoundError(nome)
        del self.chaves[nome]


def test_comando_usa_pythonw_e_aspas(tmp_path):
    py = tmp_path / 'python.exe'
    pyw = tmp_path / 'pythonw.exe'
    py.write_text('')
    assert inst.montar_comando(str(py), 'C:/x/h.py') == f'"{py}" "C:/x/h.py" "%1"'
    pyw.write_text('')
    assert inst.montar_comando(str(py), 'C:/x/h.py') == f'"{pyw}" "C:/x/h.py" "%1"'


def test_instala_e_remove_no_hkcu():
    reg = WinregFalso()
    assert inst.main(['x'], winreg=reg) == 0
    raiz = reg.chaves[inst.CHAVE]
    assert raiz['URL Protocol'] == '' and raiz[''].startswith('URL:')
    comando = reg.chaves[inst.CHAVE + r'\shell\open\command']['']
    assert comando.endswith('"%1"') and 'ml_sessao_handler.py' in comando

    assert inst.main(['x', '--remover'], winreg=reg) == 0
    assert reg.chaves == {}
    assert inst.remover(reg) is False                                  # ja removido


def test_estado_da_fonte_expoe_botao():
    from fonte_estado import EstadoFontes, situacao_fonte
    import tempfile
    pattern = {'label': 'Mercado Livre', 'renew_url': 'mlsessao://login',
               'renew_install_hint': 'Primeira vez? rode o .bat'}
    sit = situacao_fonte('ml', pattern, {'existe': False},
                         EstadoFontes(os.path.join(tempfile.mkdtemp(), 'e.json')))
    assert sit['renovar_url'] == 'mlsessao://login'
    assert sit['renovar_ajuda'] == 'Primeira vez? rode o .bat'
