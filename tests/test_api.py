from fastapi.testclient import TestClient

from app.source import FonteSimulada
from app.web import criar_app


def criar_cliente(tmp_path):
    app = criar_app(db_path=tmp_path / "api.sqlite", fonte=FonteSimulada())
    return TestClient(app)


def test_health_e_resumo_inicial(tmp_path):
    client = criar_cliente(tmp_path)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/resumo").json()["empresas"] == 0


def test_fluxo_completo_via_api(tmp_path):
    client = criar_cliente(tmp_path)

    resposta = client.post(
        "/api/empresas",
        json={
            "cnpj": "12.345.678/0000-01",
            "razao_social": "Empresa Alfa Ltda",
            "regime": "Puro",
        },
    )
    assert resposta.status_code == 201
    empresa = resposta.json()
    empresa_id = empresa["id"]

    duplicada = client.post(
        "/api/empresas",
        json={"cnpj": "12345678000001", "razao_social": "Outra"},
    )
    assert duplicada.status_code == 409

    invalida = client.post(
        "/api/empresas",
        json={"cnpj": "123", "razao_social": "Invalida"},
    )
    assert invalida.status_code == 422

    consulta = client.post(f"/api/empresas/{empresa_id}/consultas", json={"variacao": 0})
    assert consulta.status_code == 201
    dados = consulta.json()
    assert dados["status"] == "CONCLUIDA"
    assert len(dados["debitos"]) == 2

    obtida = client.get(f"/api/consultas/{dados['id']}")
    assert obtida.status_code == 200
    assert obtida.json()["id"] == dados["id"]

    variacao = client.post(f"/api/empresas/{empresa_id}/consultas", json={"variacao": 1})
    assert variacao.status_code == 201
    assert len(variacao.json()["alertas"]) >= 1

    alertas = client.get(f"/api/empresas/{empresa_id}/alertas")
    assert alertas.status_code == 200
    assert len(alertas.json()) >= 1

    assert client.get("/api/empresas/999").status_code == 404
    assert client.get("/api/consultas/999").status_code == 404
    assert client.post("/api/empresas/999/consultas", json={}).status_code == 404


def test_rotinas_via_api(tmp_path):
    client = criar_cliente(tmp_path)
    empresa = client.post(
        "/api/empresas",
        json={"cnpj": "12345678000001", "razao_social": "Empresa Alfa Ltda"},
    ).json()

    resposta = client.post(
        "/api/rotinas",
        json={"nome": "Consulta diária", "empresa_id": empresa["id"], "intervalo_segundos": 60},
    )
    assert resposta.status_code == 201
    assert client.get("/api/rotinas").json()[0]["nome"] == "Consulta diária"

    execucao = client.post("/api/rotinas/executar-vencidas")
    assert execucao.status_code == 200
    assert len(execucao.json()["executadas"]) == 1

    # segunda chamada imediata não executa nada
    execucao2 = client.post("/api/rotinas/executar-vencidas")
    assert execucao2.json()["executadas"] == []
