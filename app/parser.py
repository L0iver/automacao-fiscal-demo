from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Debito:
    tipo: str
    descricao: str
    valor_centavos: int
    situacao: str


def formatar_centavos(valor_centavos: int) -> str:
    """Formata centavos no padrão brasileiro: 123456 -> '1.234,56'."""
    reais, centavos = divmod(abs(int(valor_centavos)), 100)
    sinal = "-" if valor_centavos < 0 else ""
    return f"{sinal}{reais:,}".replace(",", ".") + f",{centavos:02d}"


def parse_valor_centavos(texto: str) -> int:
    """Converte texto pt-BR como '1.234,56' ou '1234,56' em centavos."""
    limpo = texto.strip().replace("R$", "").replace(" ", "")
    if not limpo:
        raise ValueError("Valor vazio")
    if "," not in limpo:
        raise ValueError(f"Valor inválido: {texto!r}")
    inteiro, decimal = limpo.rsplit(",", 1)
    if not decimal.isdigit() or len(decimal) != 2:
        raise ValueError(f"Valor inválido: {texto!r}")
    inteiro = inteiro.replace(".", "")
    if not inteiro.isdigit():
        raise ValueError(f"Valor inválido: {texto!r}")
    return int(inteiro) * 100 + int(decimal)


def parse_relatorio(texto: str) -> list[Debito]:
    """
    Faz o parser de um relatório sintético com linhas separadas por ';':
        TIPO;DESCRICAO;VALOR;SITUACAO
    Linhas vazias e comentários iniciados por '#' são ignorados.
    """
    debitos: list[Debito] = []
    for numero, linha in enumerate(texto.splitlines(), start=1):
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        partes = [p.strip() for p in limpa.split(";")]
        if len(partes) != 4:
            raise ValueError(f"Linha {numero}: esperados 4 campos separados por ';'")
        tipo, descricao, valor, situacao = partes
        if not tipo or not descricao or not situacao:
            raise ValueError(f"Linha {numero}: campo obrigatório vazio")
        try:
            valor_centavos = parse_valor_centavos(valor)
        except ValueError as exc:
            raise ValueError(f"Linha {numero}: {exc}") from exc
        debitos.append(
            Debito(
                tipo=tipo,
                descricao=descricao,
                valor_centavos=valor_centavos,
                situacao=situacao,
            )
        )
    return debitos
