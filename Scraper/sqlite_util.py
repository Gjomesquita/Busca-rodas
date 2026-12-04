"""Helpers sqlite compartilhados por db.py e migracao_v5.py (so stdlib).

Ficam num modulo a parte para que db.py (conexao, schema e migracoes simples)
e migracao_v5.py (presenca + estado da oferta) usem as mesmas funcoes sem
importar um ao outro.
"""

import sqlite3


def tabela_existe(path, nome):
    """O arquivo `path` tem uma tabela chamada `nome`?"""
    conn = sqlite3.connect(path)
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (nome,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def versao_schema(path):
    """Versao registrada no schema_info (1 se a tabela ainda nao existe)."""
    conn = sqlite3.connect(path)
    try:
        tem_tabela = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_info'"
        ).fetchone() is not None
        if not tem_tabela:
            return 1
        row = conn.execute('SELECT MAX(version) AS v FROM schema_info').fetchone()
        return row[0] if row and row[0] is not None else 1
    finally:
        conn.close()


def versao_conn(conn):
    """Versao registrada no schema_info, numa conexao ja aberta."""
    row = conn.execute('SELECT MAX(version) FROM schema_info').fetchone()
    return row[0] if row and row[0] is not None else 1


def carimbar_versao(conn, versao):
    """Registra que o banco chegou a `versao` — sem nunca rebaixar.

    Cada migracao carimba a PROPRIA versao: carimbar SCHEMA_VERSION faria
    uma migracao antiga declarar pronta uma mudanca que ainda nao rodou.
    """
    conn.execute('UPDATE schema_info SET version = ? WHERE version < ?', (versao, versao))


def vacuum_into(path, destino):
    """Copia consistente de `path` para `destino` (arquivo novo).

    Aspas simples no caminho (ex.: pasta "d'ir") quebravam o SQL do VACUUM
    INTO; por isso o caminho e escapado. Parametro vinculado nao e portavel
    para VACUUM INTO, entao o caminho vem do proprio processo, nao de input.
    """
    seguro = destino.replace('\\', '/').replace("'", "''")
    src = sqlite3.connect(path)
    try:
        src.execute(f"VACUUM INTO '{seguro}'")
    finally:
        src.close()
