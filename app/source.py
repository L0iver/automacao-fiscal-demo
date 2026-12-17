from __future__ import annotations

from .parser import formatar_centavos


class FonteSimulada:
    """
    Fonte externa 100% fictícia que imita um relatório de situação fiscal.

    Gera valores determinísticos a partir dos dígitos do CNPJ. O parâmetro
    `variacao` simula mudanças entre duas consultas (novo débito e alteração
    de status), úteis para testar a comparação e a geração de alertas.
    """

    def consultar(self, cnpj: str, variacao: int = 0) -> str:
        digitos = "".join(ch for ch in cnpj if ch.isdigit()) or "0"
        semente = sum(int(d) * (i + 1) for i, d in enumerate(digitos))

        valor_irpj = 150_000 + (semente % 50) * 100
        valor_pgfn = 85_000 + (semente % 30) * 100

        if variacao:
            situacao_irpj = "PAGO"
        else:
            situacao_irpj = "PAGO" if semente % 3 == 0 else "EM ABERTO"

        linhas = [
            "# RELATORIO SINTETICO - DADOS FICTICIOS PARA DEMONSTRACAO",
            f"RFB; IRPJ - periodo 2026-01; {formatar_centavos(valor_irpj)}; {situacao_irpj}",
            f"PGFN; Inscricao simulada {semente:04d}; {formatar_centavos(valor_pgfn)}; EM ABERTO",
        ]
        if variacao:
            linhas.append(
                f"RFB; Debito adicional simulado (variacao {variacao}); 123,45; EM ABERTO"
            )
        return "\n".join(linhas)
