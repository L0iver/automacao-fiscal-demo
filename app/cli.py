from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import get_db_path
from .db import conectar, inicializar_db
from .service import (
    ConflitoError,
    criar_empresa,
    executar_consulta,
    executar_rotinas_vencidas,
    listar_empresas,
    listar_rotinas,
    ValidacaoError,
)
from .source import FonteSimulada

EMPRESAS_DEMO = [
    ("12.345.678/0000-01", "Empresa Alfa Ltda", "Puro"),
    ("23.456.789/0000-11", "Comércio Beta ME", "Híbrido"),
    ("34.567.890/0000-22", "Serviços Gama EIRELI", "A definir"),
]


def seed(db_path: Path) -> None:
    inicializar_db(db_path)
    conn = conectar(db_path)
    try:
        if listar_empresas(conn):
            print("Banco já possui dados; seed ignorado.")
            return
        for cnpj, razao, regime in EMPRESAS_DEMO:
            try:
                criar_empresa(conn, cnpj, razao, regime)
            except (ConflitoError, ValidacaoError):
                pass
        for empresa in listar_empresas(conn):
            executar_consulta(conn, empresa["id"], FonteSimulada(), variacao=0)
        print(f"Seed concluído: {len(listar_empresas(conn))} empresas fictícias.")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="CLI da demo de automação fiscal")
    parser.add_argument("--db", default=str(get_db_path()), help="Caminho do SQLite")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("seed", help="Cria empresas e consultas fictícias")

    p_consultar = sub.add_parser("consultar", help="Executa consulta para uma empresa")
    p_consultar.add_argument("--empresa-id", type=int)
    p_consultar.add_argument("--cnpj")
    p_consultar.add_argument("--variacao", type=int, default=0)

    sub.add_parser("listar-empresas", help="Lista empresas cadastradas")
    sub.add_parser("listar-rotinas", help="Lista rotinas cadastradas")
    sub.add_parser("executar-rotinas", help="Executa rotinas vencidas")

    args = parser.parse_args()
    db_path = Path(args.db)
    inicializar_db(db_path)

    if args.comando == "seed":
        seed(db_path)
        return

    conn = conectar(db_path)
    try:
        if args.comando == "consultar":
            empresa_id = args.empresa_id
            if empresa_id is None:
                if not args.cnpj:
                    parser.error("Informe --empresa-id ou --cnpj")
                digitos = "".join(ch for ch in args.cnpj if ch.isdigit())
                encontrada = next(
                    (e for e in listar_empresas(conn) if e["cnpj"] == digitos), None
                )
                if not encontrada:
                    parser.error("Empresa não encontrada para o CNPJ informado")
                empresa_id = encontrada["id"]
            resultado = executar_consulta(
                conn, empresa_id, FonteSimulada(), variacao=args.variacao
            )
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        elif args.comando == "listar-empresas":
            print(json.dumps(listar_empresas(conn), ensure_ascii=False, indent=2))
        elif args.comando == "listar-rotinas":
            print(json.dumps(listar_rotinas(conn), ensure_ascii=False, indent=2))
        elif args.comando == "executar-rotinas":
            print(
                json.dumps(
                    executar_rotinas_vencidas(conn, FonteSimulada()),
                    ensure_ascii=False,
                    indent=2,
                )
            )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
