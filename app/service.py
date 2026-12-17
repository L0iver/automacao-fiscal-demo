from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from .parser import Debito, formatar_centavos, parse_relatorio
from .source import FonteSimulada

REGIMES = {"Puro", "Híbrido", "A definir"}


class ValidacaoError(ValueError):
    """Dados de entrada inválidos."""


class ConflitoError(Exception):
    """Recurso já cadastrado."""


class NaoEncontradoError(Exception):
    """Recurso não encontrado."""


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalizar_cnpj(cnpj: str) -> str:
    digitos = "".join(ch for ch in cnpj if ch.isdigit())
    if len(digitos) != 14 or len(set(digitos)) == 1:
        raise ValidacaoError("CNPJ deve conter 14 dígitos (use dados fictícios na demo)")
    return digitos


def _empresa_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "cnpj": row["cnpj"],
        "razao_social": row["razao_social"],
        "regime": row["regime"],
        "criado_em": row["criado_em"],
    }


def criar_empresa(
    conn: sqlite3.Connection,
    cnpj: str,
    razao_social: str,
    regime: str = "A definir",
) -> dict[str, Any]:
    cnpj_norm = normalizar_cnpj(cnpj)
    razao = razao_social.strip()
    if not razao:
        raise ValidacaoError("Razão social é obrigatória")
    if regime not in REGIMES:
        raise ValidacaoError(f"Regime deve ser um de: {', '.join(sorted(REGIMES))}")
    try:
        cur = conn.execute(
            "INSERT INTO empresas (cnpj, razao_social, regime, criado_em) VALUES (?, ?, ?, ?)",
            (cnpj_norm, razao, regime, agora_iso()),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ConflitoError("Já existe empresa cadastrada com este CNPJ") from exc
    return obter_empresa(conn, cur.lastrowid)


def obter_empresa(conn: sqlite3.Connection, empresa_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
    if row is None:
        raise NaoEncontradoError(f"Empresa {empresa_id} não encontrada")
    return _empresa_dict(row)


def listar_empresas(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM empresas ORDER BY id").fetchall()
    return [_empresa_dict(r) for r in rows]


def _debitos_da_ultima_consulta(
    conn: sqlite3.Connection, empresa_id: int
) -> list[Debito] | None:
    row = conn.execute(
        """
        SELECT id FROM consultas
        WHERE empresa_id = ? AND status = 'CONCLUIDA'
        ORDER BY id DESC LIMIT 1
        """,
        (empresa_id,),
    ).fetchone()
    if row is None:
        return None
    debitos = conn.execute(
        """
        SELECT tipo, descricao, valor_centavos, situacao
        FROM debitos WHERE consulta_id = ? ORDER BY id
        """,
        (row["id"],),
    ).fetchall()
    return [
        Debito(
            tipo=d["tipo"],
            descricao=d["descricao"],
            valor_centavos=d["valor_centavos"],
            situacao=d["situacao"],
        )
        for d in debitos
    ]


def _chave(debito: Debito) -> tuple[str, str]:
    return (debito.tipo.casefold(), debito.descricao.casefold())


def gerar_alertas(anteriores: list[Debito], atuais: list[Debito]) -> list[dict[str, str]]:
    """Compara a consulta atual com a anterior e classifica as mudanças."""
    alertas: list[dict[str, str]] = []
    mapa_anterior = {_chave(d): d for d in anteriores}
    chaves_vistas: set[tuple[str, str]] = set()

    for atual in atuais:
        chave = _chave(atual)
        chaves_vistas.add(chave)
        anterior = mapa_anterior.get(chave)

        if anterior is None:
            severidade = "ALTA" if atual.valor_centavos >= 100_000 else "MEDIA"
            alertas.append(
                {
                    "tipo": "NOVO_DEBITO",
                    "severidade": severidade,
                    "mensagem": (
                        f"Novo débito: {atual.tipo} - {atual.descricao} "
                        f"({formatar_centavos(atual.valor_centavos)})"
                    ),
                }
            )
            continue

        if anterior.situacao != atual.situacao:
            alertas.append(
                {
                    "tipo": "ALTERACAO_STATUS",
                    "severidade": "MEDIA",
                    "mensagem": (
                        f"Débito {atual.tipo} - {atual.descricao}: "
                        f"{anterior.situacao} -> {atual.situacao}"
                    ),
                }
            )
        if anterior.valor_centavos != atual.valor_centavos:
            alertas.append(
                {
                    "tipo": "ALTERACAO_VALOR",
                    "severidade": "MEDIA",
                    "mensagem": (
                        f"Débito {atual.tipo} - {atual.descricao}: "
                        f"{formatar_centavos(anterior.valor_centavos)} -> "
                        f"{formatar_centavos(atual.valor_centavos)}"
                    ),
                }
            )

    for chave, anterior in mapa_anterior.items():
        if chave not in chaves_vistas:
            alertas.append(
                {
                    "tipo": "DEBITO_REMOVIDO",
                    "severidade": "INFO",
                    "mensagem": (
                        f"Débito não encontrado nesta consulta: "
                        f"{anterior.tipo} - {anterior.descricao}"
                    ),
                }
            )
    return alertas


def executar_consulta(
    conn: sqlite3.Connection,
    empresa_id: int,
    fonte: FonteSimulada | None = None,
    variacao: int = 0,
) -> dict[str, Any]:
    empresa = obter_empresa(conn, empresa_id)
    fonte = fonte or FonteSimulada()
    anteriores = _debitos_da_ultima_consulta(conn, empresa_id)

    cur = conn.execute(
        """
        INSERT INTO consultas (empresa_id, status, variacao, iniciada_em)
        VALUES (?, 'PROCESSANDO', ?, ?)
        """,
        (empresa_id, variacao, agora_iso()),
    )
    consulta_id = cur.lastrowid
    conn.commit()

    try:
        relatorio = fonte.consultar(empresa["cnpj"], variacao=variacao)
        debitos = parse_relatorio(relatorio)
    except Exception as exc:  # registra a falha e devolve a consulta com status ERRO
        conn.execute(
            "UPDATE consultas SET status = 'ERRO', erro = ?, finalizada_em = ? WHERE id = ?",
            (str(exc), agora_iso(), consulta_id),
        )
        conn.commit()
        return obter_consulta(conn, consulta_id)

    for debito in debitos:
        conn.execute(
            """
            INSERT INTO debitos (consulta_id, tipo, descricao, valor_centavos, situacao)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                consulta_id,
                debito.tipo,
                debito.descricao,
                debito.valor_centavos,
                debito.situacao,
            ),
        )

    # A primeira consulta de uma empresa é baseline e não gera alertas.
    alertas = [] if anteriores is None else gerar_alertas(anteriores, debitos)
    for alerta in alertas:
        conn.execute(
            """
            INSERT INTO alertas (empresa_id, consulta_id, tipo, severidade, mensagem, criado_em)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                empresa_id,
                consulta_id,
                alerta["tipo"],
                alerta["severidade"],
                alerta["mensagem"],
                agora_iso(),
            ),
        )

    conn.execute(
        "UPDATE consultas SET status = 'CONCLUIDA', finalizada_em = ? WHERE id = ?",
        (agora_iso(), consulta_id),
    )
    conn.commit()
    return obter_consulta(conn, consulta_id)


def obter_consulta(conn: sqlite3.Connection, consulta_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT c.*, e.razao_social, e.cnpj, e.regime
        FROM consultas c JOIN empresas e ON e.id = c.empresa_id
        WHERE c.id = ?
        """,
        (consulta_id,),
    ).fetchone()
    if row is None:
        raise NaoEncontradoError(f"Consulta {consulta_id} não encontrada")

    debitos = [
        dict(d)
        for d in conn.execute(
            """
            SELECT tipo, descricao, valor_centavos, situacao
            FROM debitos WHERE consulta_id = ? ORDER BY id
            """,
            (consulta_id,),
        ).fetchall()
    ]
    alertas = [
        dict(a)
        for a in conn.execute(
            """
            SELECT tipo, severidade, mensagem, criado_em
            FROM alertas WHERE consulta_id = ? ORDER BY id
            """,
            (consulta_id,),
        ).fetchall()
    ]
    return {
        "id": row["id"],
        "empresa_id": row["empresa_id"],
        "razao_social": row["razao_social"],
        "cnpj": row["cnpj"],
        "regime": row["regime"],
        "status": row["status"],
        "variacao": row["variacao"],
        "iniciada_em": row["iniciada_em"],
        "finalizada_em": row["finalizada_em"],
        "erro": row["erro"],
        "debitos": debitos,
        "alertas": alertas,
    }


def listar_alertas(
    conn: sqlite3.Connection, empresa_id: int | None = None
) -> list[dict[str, Any]]:
    if empresa_id is None:
        rows = conn.execute(
            """
            SELECT a.id, a.empresa_id, e.razao_social, a.consulta_id,
                   a.tipo, a.severidade, a.mensagem, a.criado_em
            FROM alertas a JOIN empresas e ON e.id = a.empresa_id
            ORDER BY a.id DESC
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT a.id, a.empresa_id, e.razao_social, a.consulta_id,
                   a.tipo, a.severidade, a.mensagem, a.criado_em
            FROM alertas a JOIN empresas e ON e.id = a.empresa_id
            WHERE a.empresa_id = ? ORDER BY a.id DESC
            """,
            (empresa_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def criar_rotina(
    conn: sqlite3.Connection,
    nome: str,
    empresa_id: int,
    intervalo_segundos: int,
) -> dict[str, Any]:
    if not nome.strip():
        raise ValidacaoError("Nome da rotina é obrigatório")
    if intervalo_segundos < 5:
        raise ValidacaoError("Intervalo mínimo da rotina é 5 segundos")
    obter_empresa(conn, empresa_id)
    cur = conn.execute(
        """
        INSERT INTO rotinas (nome, empresa_id, intervalo_segundos)
        VALUES (?, ?, ?)
        """,
        (nome.strip(), empresa_id, intervalo_segundos),
    )
    conn.commit()
    return {
        "id": cur.lastrowid,
        "nome": nome.strip(),
        "empresa_id": empresa_id,
        "intervalo_segundos": intervalo_segundos,
        "ativa": True,
        "ultima_execucao": None,
    }


def listar_rotinas(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM rotinas ORDER BY id").fetchall()
    return [
        {
            "id": r["id"],
            "nome": r["nome"],
            "empresa_id": r["empresa_id"],
            "intervalo_segundos": r["intervalo_segundos"],
            "ativa": bool(r["ativa"]),
            "ultima_execucao": r["ultima_execucao"],
        }
        for r in rows
    ]


def executar_rotinas_vencidas(
    conn: sqlite3.Connection,
    fonte: FonteSimulada | None = None,
    agora: datetime | None = None,
) -> list[dict[str, Any]]:
    """Executa as rotinas ativas cujo intervalo já venceu."""
    agora = agora or datetime.now(timezone.utc)
    executadas: list[dict[str, Any]] = []
    rows = conn.execute("SELECT * FROM rotinas WHERE ativa = 1 ORDER BY id").fetchall()

    for rotina in rows:
        vencida = True
        if rotina["ultima_execucao"]:
            try:
                ultima = datetime.fromisoformat(rotina["ultima_execucao"])
                if ultima.tzinfo is None:
                    ultima = ultima.replace(tzinfo=timezone.utc)
                vencida = (agora - ultima).total_seconds() >= rotina["intervalo_segundos"]
            except ValueError:
                vencida = True

        if not vencida:
            continue

        consulta = executar_consulta(conn, rotina["empresa_id"], fonte=fonte)
        conn.execute(
            "UPDATE rotinas SET ultima_execucao = ? WHERE id = ?",
            (agora.isoformat(timespec="seconds"), rotina["id"]),
        )
        conn.commit()
        executadas.append(
            {
                "rotina_id": rotina["id"],
                "nome": rotina["nome"],
                "consulta_id": consulta["id"],
                "status": consulta["status"],
            }
        )
    return executadas


def resumo(conn: sqlite3.Connection) -> dict[str, int]:
    def contar(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0])

    return {
        "empresas": contar("SELECT COUNT(*) FROM empresas"),
        "consultas": contar("SELECT COUNT(*) FROM consultas"),
        "consultas_concluidas": contar(
            "SELECT COUNT(*) FROM consultas WHERE status = 'CONCLUIDA'"
        ),
        "alertas": contar("SELECT COUNT(*) FROM alertas"),
        "alertas_alta": contar(
            "SELECT COUNT(*) FROM alertas WHERE severidade = 'ALTA'"
        ),
        "rotinas_ativas": contar("SELECT COUNT(*) FROM rotinas WHERE ativa = 1"),
    }
