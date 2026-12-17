import pytest

from app.parser import formatar_centavos, parse_relatorio, parse_valor_centavos


def test_parse_valor_pt_br():
    assert parse_valor_centavos("1.234,56") == 123456
    assert parse_valor_centavos("1234,56") == 123456
    assert parse_valor_centavos("R$ 85.000,00") == 8500000
    assert parse_valor_centavos("0,99") == 99


@pytest.mark.parametrize("texto", ["", "abc", "10,5", "1,234", "1.234"])
def test_parse_valor_invalido(texto):
    with pytest.raises(ValueError):
        parse_valor_centavos(texto)


def test_formatar_centavos():
    assert formatar_centavos(123456) == "1.234,56"
    assert formatar_centavos(99) == "0,99"


def test_parse_relatorio_ignora_comentarios_e_vazios():
    texto = """
    # cabecalho
    RFB; IRPJ - 2026-01; 1.500,00; EM ABERTO

    PGFN; Inscricao 1234; 850,25; PAGO
    """
    debitos = parse_relatorio(texto)
    assert len(debitos) == 2
    assert debitos[0].tipo == "RFB"
    assert debitos[0].valor_centavos == 150000
    assert debitos[1].situacao == "PAGO"


def test_parse_relatorio_linha_invalida():
    with pytest.raises(ValueError, match="Linha 1"):
        parse_relatorio("RFB; descricao; 10,00")
