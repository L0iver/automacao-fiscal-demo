from datetime import datetime, timedelta, timezone

import pytest

from app.db import conectar, inicializar_db
from app.parser import Debito
from app.service import (
    ConflitoError,
    NaoEncontradoError,
    ValidacaoError,
    criar_empresa,
    criar_rotina,
    executar_consulta,
    executar_rotinas_vencidas,
    gerar_alertas,
    listar_alertas,
    obter_consulta,
    resumo,
)
from app.source import FonteSimulada


@pytest.fixture()
def conn(tmp_path):
    db = tmp_path / "teste.sqlite"
    inicializar_db(db)
    conexao = conectar(db)
    try:
        yield conexao
    finally:
        conexao.close()


def test_criar_empresa_valida_e_duplicada(conn):
    empresa = criar_empresa(conn, "12.345.678/0000-01", "Empresa Alfa Ltda", "Puro")
    assert empresa["cnpj"] == "12345678000001"
    assert empresa["regime"] == "Puro"

    with pytest.raises(ConflitoError):
        criar_empresa(conn, "12345678000001", "Outra", "A definir")


def test_criar_empresa_invalida(conn):
    with pytest.raises(ValidacaoError):
        criar_empresa(conn, "123", "X")
    with pytest.raises(ValidacaoError):
        criar_empresa(conn, "12345678000001", " ")
    with pytest.raises(ValidacaoError):
        criar_empresa(conn, "12345678000001", "X", "Inexistente")


def test_consulta_baseline_e_variacao_gera_alertas(conn):
    empresa = criar_empresa(conn, "12345678000001", "Empresa Alfa Ltda")
    empresa_id = empresa["id"]

    baseline = executar_consulta(conn, empresa_id)
    assert baseline["status"] == "CONCLUIDA"
    assert len(baseline["debitos"]) == 2
    assert baseline["alertas"] == []

    variacao = executar_consulta(conn, empresa_id, variacao=1)
    assert variacao["status"] == "CONCLUIDA"
    assert len(variacao["debitos"]) == 3
    tipos = {a["tipo"] for a in variacao["alertas"]}
    assert "NOVO_DEBITO" in tipos
    assert "ALTERACAO_STATUS" in tipos
    assert len(variacao["alertas"]) == 2

    # repetir a mesma variação não deve gerar novos alertas
    repetida = executar_consulta(conn, empresa_id, variacao=1)
    assert repetida["alertas"] == []

    alertas = listar_alertas(conn, empresa_id)
    assert len(alertas) == len(variacao["alertas"]) + len(repetida["alertas"])


class FonteComErro:
    def consultar(self, cnpj: str, variacao: int = 0) -> str:
        raise RuntimeError("falha simulada na fonte")


def test_consulta_registra_erro_da_fonte(conn):
    empresa = criar_empresa(conn, "12345678000001", "Empresa Alfa Ltda")
    resultado = executar_consulta(conn, empresa["id"], fonte=FonteComErro())
    assert resultado["status"] == "ERRO"
    assert "falha simulada" in resultado["erro"]
    assert resultado["debitos"] == []
    assert resultado["alertas"] == []


def test_consulta_empresa_inexistente(conn):
    with pytest.raises(NaoEncontradoError):
        executar_consulta(conn, 999)


def test_obter_consulta_inexistente(conn):
    with pytest.raises(NaoEncontradoError):
        obter_consulta(conn, 999)


def test_gerar_alertas_remocao_e_alteracao_valor():
    anteriores = [
        Debito("RFB", "Debito A", 100_00, "EM ABERTO"),
        Debito("RFB", "Debito B", 200_00, "EM ABERTO"),
    ]
    atuais = [Debito("RFB", "Debito A", 250_00, "EM ABERTO")]
    alertas = gerar_alertas(anteriores, atuais)
    tipos = {a["tipo"] for a in alertas}
    assert tipos == {"ALTERACAO_VALOR", "DEBITO_REMOVIDO"}


def test_rotinas_vencidas_executam_uma_vez_no_intervalo(conn):
    empresa = criar_empresa(conn, "12345678000001", "Empresa Alfa Ltda")
    criar_rotina(conn, "Rotina diária", empresa["id"], 3600)

    agora = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    executadas = executar_rotinas_vencidas(conn, FonteSimulada(), agora=agora)
    assert len(executadas) == 1
    assert executadas[0]["status"] == "CONCLUIDA"

    # dentro do intervalo não executa de novo
    assert executar_rotinas_vencidas(conn, FonteSimulada(), agora=agora + timedelta(seconds=60)) == []

    # depois do intervalo executa
    depois = agora + timedelta(seconds=3601)
    assert len(executar_rotinas_vencidas(conn, FonteSimulada(), agora=depois)) == 1


def test_resumo(conn):
    empresa = criar_empresa(conn, "12345678000001", "Empresa Alfa Ltda")
    executar_consulta(conn, empresa["id"])
    r = resumo(conn)
    assert r["empresas"] == 1
    assert r["consultas"] == 1
    assert r["consultas_concluidas"] == 1
    assert r["rotinas_ativas"] == 0
