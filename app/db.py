from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS empresas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cnpj TEXT NOT NULL UNIQUE,
    razao_social TEXT NOT NULL,
    regime TEXT NOT NULL DEFAULT 'A definir',
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS consultas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa_id INTEGER NOT NULL REFERENCES empresas(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    variacao INTEGER NOT NULL DEFAULT 0,
    iniciada_em TEXT NOT NULL,
    finalizada_em TEXT,
    erro TEXT
);

CREATE TABLE IF NOT EXISTS debitos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consulta_id INTEGER NOT NULL REFERENCES consultas(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    valor_centavos INTEGER NOT NULL,
    situacao TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    empresa_id INTEGER NOT NULL REFERENCES empresas(id) ON DELETE CASCADE,
    consulta_id INTEGER NOT NULL REFERENCES consultas(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    severidade TEXT NOT NULL,
    mensagem TEXT NOT NULL,
    criado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rotinas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    empresa_id INTEGER NOT NULL REFERENCES empresas(id) ON DELETE CASCADE,
    intervalo_segundos INTEGER NOT NULL,
    ativa INTEGER NOT NULL DEFAULT 1,
    ultima_execucao TEXT
);

CREATE INDEX IF NOT EXISTS idx_consultas_empresa ON consultas(empresa_id);
CREATE INDEX IF NOT EXISTS idx_debitos_consulta ON debitos(consulta_id);
CREATE INDEX IF NOT EXISTS idx_alertas_empresa ON alertas(empresa_id);
"""


def inicializar_db(db_path: str | Path) -> None:
    caminho = Path(db_path)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho))
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def conectar(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
