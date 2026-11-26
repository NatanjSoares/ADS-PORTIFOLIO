"""Testes da leitura da planilha de custos (CTP) na importação."""

import io
from decimal import Decimal

import pytest
from openpyxl import Workbook

from adonai.regras import importacao

CABECALHO_CTP = [
    "Produto",
    "Preço por Peça (R$)",
    "Quantidade de Peças",
    "Frete Total (R$)",
    "Embalagem por Peça (R$)",
    "Custo Total (R$)",
    "CTP / Custo Final por Peça (R$)",
]


def _xlsx(linhas):
    pasta = Workbook()
    planilha = pasta.active
    for linha in linhas:
        planilha.append(linha)
    saida = io.BytesIO()
    pasta.save(saida)
    return saida.getvalue()


def _ler(*produtos, multiplicador=2.5, existentes=()):
    """Monta uma planilha parecida com a real (título, linha vazia, cabeçalho)."""
    linhas = [
        ["PLANILHA DE CÁLCULO – CTP / CUSTO POR PEÇA"],
        [None],
        CABECALHO_CTP,
        *produtos,
    ]
    return importacao.ler_produtos(
        "custos.xlsx", _xlsx(linhas), existentes, multiplicador
    )


def test_custo_soma_o_frete_e_o_preco_bate_com_a_planilha():
    resultado = _ler(["Brinco flor cristais banhado", 23.99, 1, 2.03, 5.36])

    produto = resultado.produtos[0]

    assert resultado.erros == []
    assert produto["custo"] == Decimal("26.02")
    assert produto["embalagem"] == Decimal("5.36")
    assert produto["preco"] == Decimal("78.45")
    assert produto["estoque"] == 1
    assert produto["frete"] == 0


def test_frete_e_dividido_entre_as_pecas():
    resultado = _ler(["Anel duplo cristais aço", 22.99, 2, 1.53, 4.58])

    produto = resultado.produtos[0]

    assert produto["custo"] == Decimal("23.76")
    assert produto["preco"] == Decimal("70.85")
    assert produto["estoque"] == 2


def test_quantidade_zero_conta_como_uma_peca_no_frete():
    resultado = _ler(["Anel cravejado rubi banhado", 19.99, 0, 2.03, 5.36])

    produto = resultado.produtos[0]

    assert resultado.erros == []
    assert produto["custo"] == Decimal("22.02")
    assert produto["preco"] == Decimal("68.45")
    assert produto["estoque"] == 0


def test_categoria_vem_da_primeira_palavra_do_nome():
    nomes = [
        "Anel x",
        "BRINCO y",
        "Colar z",
        "Pulseira w",
        "Conjunto a",
        "Kit brinco",
        "Porta Joias pequeno",
        "Corrente aço",
        "Tornozeleira k",
    ]

    resultado = _ler(*[[nome, 10, 1, 0, 0] for nome in nomes])

    assert [p["categoria"] for p in resultado.produtos] == [
        "Anéis",
        "Brincos",
        "Colares",
        "Pulseiras",
        "Conjuntos",
        "Kits",
        "Porta-joias",
        "Correntes",
        "Outros",
    ]


def test_descricao_e_o_nome_do_produto():
    resultado = _ler(["Colar pérola", 10, 1, 0, 0])

    assert resultado.produtos[0]["descricao"] == "Colar pérola"


def test_multiplicador_escolhido_vale_para_todos_os_produtos():
    resultado = _ler(["Anel", 10, 1, 0, 0], ["Colar", 20, 1, 0, 0], multiplicador=3.0)

    assert [p["multiplicador"] for p in resultado.produtos] == [3.0, 3.0]
    assert [p["preco"] for p in resultado.produtos] == [
        Decimal("30.00"),
        Decimal("60.00"),
    ]


def test_notas_do_rodape_viram_aviso_e_nao_erro():
    resultado = _ler(
        ["Anel", 10, 1, 0, 0],
        ["FÓRMULA UTILIZADA:"],
        ["CTP × 2,5 | CTP × 3,0"],
    )

    assert len(resultado.produtos) == 1
    assert resultado.erros == []
    assert len(resultado.ignorados) == 2
    assert resultado.ignorados[0].startswith("Linha 5:")


def test_anotacoes_fora_das_colunas_da_planilha_sao_ignoradas():
    resultado = _ler(
        ["Anel", 10, 1, 0, 0],
        [None] * 13 + ["anotação solta"],
        [None, None, None, None, "325,88 pulseira prata com fotos"],
        ["Colar", 10, 1, 0, 0] + [None] * 8 + ["outra anotação"],
    )

    assert [p["nome"] for p in resultado.produtos] == ["Anel", "Colar"]
    assert resultado.erros == []
    assert resultado.ignorados == []


def test_primeira_linha_repetida_vale_e_as_outras_viram_aviso():
    resultado = _ler(
        ["Colar duplo aço dourado", 16.79, 0, 2.03, 5.36],
        ["Colar duplo aço dourado", 14, 1, 2.03, 5.36],
    )

    assert len(resultado.produtos) == 1
    assert resultado.produtos[0]["estoque"] == 0
    assert resultado.ignorados[0].startswith("Linha 5:")
    assert "mais de uma vez" in resultado.ignorados[0]


def test_nome_que_ja_existe_no_sistema_e_ignorado():
    resultado = _ler(["Anel", 10, 1, 0, 0], existentes=("anel",))

    assert resultado.produtos == []
    assert "já existe" in resultado.ignorados[0]


def test_sem_multiplicador_recusa_a_planilha_de_custos():
    with pytest.raises(importacao.ErroDeImportacao, match="multiplicador"):
        _ler(["Anel", 10, 1, 0, 0], multiplicador=None)


def test_multiplicador_fora_da_faixa_recusa_a_planilha_de_custos():
    with pytest.raises(importacao.ErroDeImportacao, match="1,5 e 4"):
        _ler(["Anel", 10, 1, 0, 0], multiplicador=5)


def test_erros_de_linha_apontam_o_problema():
    resultado = _ler(
        ["Anel", "abc", 1, 0, 0],
        ["Colar", 10, -1, 0, 0],
        ["Pulseira", 10, 1, -5, 0],
    )

    assert resultado.produtos == []
    assert resultado.erros == [
        "Linha 4: Informe um valor válido para o preço por peça.",
        "Linha 5: A quantidade de peças não pode ser negativa.",
        "Linha 6: O frete não pode ser negativo.",
    ]


def test_aceita_cabecalho_sem_o_r_cifrao():
    arquivo = _xlsx([
        ["Produto", "Preço por Peça", "Quantidade de Peças", "Frete Total"],
        ["Anel", 10, 1, 2],
    ])

    resultado = importacao.ler_produtos("custos.xlsx", arquivo, (), 2.5)

    assert resultado.erros == []
    assert resultado.produtos[0]["custo"] == Decimal("12.00")
