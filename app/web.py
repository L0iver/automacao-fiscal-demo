from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import get_db_path
from .db import conectar, inicializar_db
from .service import (
    ConflitoError,
    NaoEncontradoError,
    ValidacaoError,
    criar_empresa,
    criar_rotina,
    executar_consulta,
    executar_rotinas_vencidas,
    listar_alertas,
    listar_empresas,
    listar_rotinas,
    obter_consulta,
    obter_empresa,
    resumo,
)
from .source import FonteSimulada


class EmpresaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cnpj: str = Field(examples=["12.345.678/0000-01"])
    razao_social: str = Field(min_length=1, max_length=200)
    regime: str = "A definir"


class ConsultaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variacao: int = Field(default=0, ge=0, le=10)


class RotinaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome: str = Field(min_length=1, max_length=120)
    empresa_id: int = Field(gt=0)
    intervalo_segundos: int = Field(default=3600, ge=5, le=86400)


def criar_app(
    db_path: str | Path | None = None,
    fonte: FonteSimulada | None = None,
) -> FastAPI:
    caminho = Path(db_path or get_db_path())
    inicializar_db(caminho)

    app = FastAPI(
        title="Automação Fiscal — Demo",
        version="1.0.0",
        description=(
            "Demonstração de portfólio: consultas em lote, parser de relatório, "
            "alertas por comparação e rotinas. Todos os dados são fictícios."
        ),
    )
    app.state.db_path = caminho
    app.state.fonte = fonte or FonteSimulada()

    def get_conn():
        conn = conectar(app.state.db_path)
        try:
            yield conn
        finally:
            conn.close()

    @app.exception_handler(ValidacaoError)
    async def _validacao(_request, exc: ValidacaoError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ConflitoError)
    async def _conflito(_request, exc: ConflitoError):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(NaoEncontradoError)
    async def _nao_encontrado(_request, exc: NaoEncontradoError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/resumo")
    def obter_resumo(conn=Depends(get_conn)) -> dict[str, int]:
        return resumo(conn)

    @app.post("/api/empresas", status_code=201)
    def post_empresa(payload: EmpresaIn, conn=Depends(get_conn)) -> dict:
        return criar_empresa(conn, payload.cnpj, payload.razao_social, payload.regime)

    @app.get("/api/empresas")
    def get_empresas(conn=Depends(get_conn)) -> list[dict]:
        return listar_empresas(conn)

    @app.get("/api/empresas/{empresa_id}")
    def get_empresa(empresa_id: int, conn=Depends(get_conn)) -> dict:
        return obter_empresa(conn, empresa_id)

    @app.post("/api/empresas/{empresa_id}/consultas", status_code=201)
    def post_consulta(
        empresa_id: int,
        payload: ConsultaIn | None = None,
        conn=Depends(get_conn),
    ) -> dict:
        variacao = payload.variacao if payload else 0
        return executar_consulta(conn, empresa_id, app.state.fonte, variacao=variacao)

    @app.get("/api/consultas/{consulta_id}")
    def get_consulta(consulta_id: int, conn=Depends(get_conn)) -> dict:
        return obter_consulta(conn, consulta_id)

    @app.get("/api/empresas/{empresa_id}/alertas")
    def get_alertas_empresa(empresa_id: int, conn=Depends(get_conn)) -> list[dict]:
        obter_empresa(conn, empresa_id)
        return listar_alertas(conn, empresa_id)

    @app.get("/api/alertas")
    def get_alertas(conn=Depends(get_conn)) -> list[dict]:
        return listar_alertas(conn)

    @app.post("/api/rotinas", status_code=201)
    def post_rotina(payload: RotinaIn, conn=Depends(get_conn)) -> dict:
        return criar_rotina(
            conn, payload.nome, payload.empresa_id, payload.intervalo_segundos
        )

    @app.get("/api/rotinas")
    def get_rotinas(conn=Depends(get_conn)) -> list[dict]:
        return listar_rotinas(conn)

    @app.post("/api/rotinas/executar-vencidas")
    def post_executar_rotinas(conn=Depends(get_conn)) -> dict:
        executadas = executar_rotinas_vencidas(conn, app.state.fonte)
        return {"executadas": executadas}

    return app
