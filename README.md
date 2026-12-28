# Automação Fiscal — Demo

[![CI](https://github.com/L0iver/automacao-fiscal-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/L0iver/automacao-fiscal-demo/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

Demonstração pública e **100% fictícia** de um serviço de automação de consultas fiscais em lote:
API FastAPI + SQLite, parser de relatório, comparação entre consultas, geração de alertas e rotinas
agendáveis.

> Peça irmã da demo de coleta: o [rpa-coleta-demo](https://github.com/L0iver/rpa-coleta-demo)
> mostra a camada de aquisição resiliente (Playwright, fila assíncrona, retry/backoff e
> idempotência). Aqui o foco é a API, as regras de negócio, o diff e os alertas.

> Projeto criado para portfólio. Não contém código, dados, credenciais ou regras internas de
> empregador ou cliente. A "fonte externa" é uma classe Python que gera relatórios sintéticos.

## O que o projeto demonstra

- **Backend Python/FastAPI** com validação de entrada, tratamento de erros e documentação automática (`/docs`).
- **Persistência em SQLite** com modelagem relacional, chaves estrangeiras e consultas parametrizadas.
- **Automação em lote** com registro de cada execução (status `PROCESSANDO`, `CONCLUIDA`, `ERRO`).
- **Parser** de relatório delimitado por `;`, com valores no padrão brasileiro (`1.234,56`).
- **Motor de diff** entre a consulta atual e a anterior: novo débito, alteração de status/valor e remoção.
- **Rotinas** com controle de vencimento por intervalo, executáveis por endpoint ou CLI.
- **Testes automatizados** (pytest) cobrindo parser, regras de negócio, tratamento de falha e API — **21 testes**.
- **Docker** e **GitHub Actions** de CI.

## Arquitetura

```mermaid
flowchart LR
    API[API FastAPI / docs] --> SERVICO[Serviço de consulta]
    CLI[CLI seed / consultar] --> SERVICO
    ROT[Rotinas vencidas] --> SERVICO
    FONTE[Fonte simulada<br/>dados fictícios] --> PARSER[Parser do relatório]
    PARSER --> SERVICO
    SERVICO --> DB[(SQLite)]
    SERVICO --> DIFF[Comparação com consulta anterior]
    DIFF --> ALERTAS[Alertas]
    ALERTAS --> DB
```

## Como rodar localmente

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt

# cria 3 empresas fictícias e uma consulta baseline de cada uma
python -m app.cli seed

# sobe a API (Swagger em http://127.0.0.1:8000/docs)
uvicorn app.web:criar_app --factory --host 127.0.0.1 --port 8000
```

Depois, um exemplo de fluxo pela API:

```bash
# consulta sem variação (baseline)
curl -X POST http://127.0.0.1:8000/api/empresas/1/consultas \
  -H "Content-Type: application/json" -d '{"variacao": 0}'

# consulta com variação simulada: gera novo débito e alteração de status
curl -X POST http://127.0.0.1:8000/api/empresas/1/consultas \
  -H "Content-Type: application/json" -d '{"variacao": 1}'

curl http://127.0.0.1:8000/api/empresas/1/alertas
```

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| GET | `/health` | Verificação simples de saúde |
| GET | `/api/resumo` | Totais de empresas, consultas, alertas e rotinas |
| POST | `/api/empresas` | Cadastra empresa fictícia |
| GET | `/api/empresas` | Lista empresas |
| GET | `/api/empresas/{id}` | Detalhe da empresa |
| POST | `/api/empresas/{id}/consultas` | Executa consulta (`{"variacao": 0}`) |
| GET | `/api/consultas/{id}` | Consulta com débitos e alertas |
| GET | `/api/empresas/{id}/alertas` | Alertas da empresa |
| GET | `/api/alertas` | Todos os alertas |
| POST | `/api/rotinas` | Cria rotina (`nome`, `empresa_id`, `intervalo_segundos`) |
| GET | `/api/rotinas` | Lista rotinas |
| POST | `/api/rotinas/executar-vencidas` | Executa rotinas cujo intervalo venceu |

## Testes

```bash
pytest -q
```

Os testes usam banco temporário e não dependem de rede, credenciais ou dados reais.

## Docker

```bash
docker compose up --build
```

A API fica em `http://localhost:8000` e o banco SQLite em um volume nomeado.

## CLI

```bash
python -m app.cli seed
python -m app.cli listar-empresas
python -m app.cli consultar --empresa-id 1 --variacao 1
python -m app.cli listar-rotinas
python -m app.cli executar-rotinas
```

## Estrutura

```text
app/
  config.py    # caminho do banco via variável de ambiente
  db.py        # schema e conexão SQLite
  parser.py    # parser do relatório sintético e formatação monetária
  source.py    # fonte externa simulada (dados 100% fictícios)
  service.py   # regras de negócio, diff, alertas e rotinas
  web.py       # API FastAPI (factory)
  cli.py       # seed e comandos de linha de comando
tests/         # testes unitários e de API
```

## Decisões e limites desta demo

- A execução da consulta é síncrona para manter a demo simples; em produção o mesmo serviço
  pode ser chamado por um worker/fila.
- O CNPJ é validado apenas por formato (14 dígitos) e os dados são inventados; não há chamada a
  qualquer serviço externo real.
- A fonte simulada e o parser ficam desacoplados para facilitar a troca por integrações reais.

## Licença

MIT.
