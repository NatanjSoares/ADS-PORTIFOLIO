"""Testes da página de importação de produtos."""

import io
from decimal import Decimal

from openpyxl import Workbook

CABECALHO = ["Nome", "Categoria", "Estoque", "Descrição", "Preço"]
CABECALHO_CTP = [
    "Produto",
    "Preço por Peça (R$)",
    "Quantidade de Peças",
    "Frete Total (R$)",
    "Embalagem por Peça (R$)",
]


def _xlsx(linhas):
    pasta = Workbook()
    planilha = pasta.active
    for linha in linhas:
        planilha.append(linha)
    saida = io.BytesIO()
    pasta.save(saida)
    return saida.getvalue()


def _enviar(client, conteudo, nome="lista.xlsx", **campos):
    dados = {"arquivo": (io.BytesIO(conteudo), nome), **campos}
    resposta = client.post("/produtos/importar", data=dados)
    return resposta, resposta.get_data(as_text=True)


def test_pagina_mostra_o_formulario_e_os_multiplicadores(client):
    resposta = client.get("/produtos/importar")
    html = resposta.get_data(as_text=True)

    assert resposta.status_code == 200
    assert 'name="arquivo"' in html
    assert "Básico" in html
    assert "Exclusivo" in html


def test_importa_planilha_no_formato_do_adonai(client, produtos):
    arquivo = _xlsx([
        CABECALHO,
        ["Anel teste", "Anéis", "3", "Dourado", "29,90"],
        ["Colar teste", "Colares", "2", "Prata", "49,90"],
    ])

    resposta, html = _enviar(client, arquivo)

    assert resposta.status_code == 200
    assert "2 produto(s) importado(s)" in html
    assert produtos.buscar_por_nome("Anel teste")[0]["preco"] == Decimal("29.90")
    assert len(produtos.buscar_por_nome("Colar teste")) == 1


def test_importa_planilha_ctp_com_o_multiplicador_escolhido(client, produtos):
    arquivo = _xlsx([CABECALHO_CTP, ["Anel ctp", 10, 1, 2, 0]])

    _resposta, html = _enviar(client, arquivo, multiplicador="3.0")

    anel = produtos.buscar_por_nome("Anel ctp")[0]

    assert "1 produto(s) importado(s)" in html
    assert anel["preco"] == Decimal("36.00")
    assert anel["multiplicador"] == 3.0


def test_erro_em_uma_linha_nao_grava_nada(client, produtos):
    antes = len(produtos.listar_todos())
    arquivo = _xlsx([
        CABECALHO,
        ["Anel teste", "Anéis", "3", "Dourado", "29,90"],
        ["Colar teste", "Colares", "abc", "Prata", "49,90"],
    ])

    _resposta, html = _enviar(client, arquivo)

    assert "Nada foi importado" in html
    assert "Linha 3:" in html
    assert len(produtos.listar_todos()) == antes


def test_nome_que_ja_existe_e_ignorado_e_aparece_no_relatorio(client, produtos):
    arquivo = _xlsx([
        CABECALHO,
        ["Mouse Logitech", "Periféricos", "1", "Repetido", "10"],
        ["Anel novo", "Anéis", "3", "Dourado", "29,90"],
    ])

    _resposta, html = _enviar(client, arquivo)

    assert "1 produto(s) importado(s)" in html
    assert "já existe no sistema" in html
    assert len(produtos.buscar_por_nome("Mouse Logitech")) == 1


def test_sem_arquivo_mostra_erro(client):
    resposta = client.post("/produtos/importar", data={"multiplicador": "2.5"})
    html = resposta.get_data(as_text=True)

    assert resposta.status_code == 200
    assert "Escolha um arquivo" in html


def test_extensao_errada_mostra_erro(client):
    _resposta, html = _enviar(client, b"conteudo", nome="lista.pdf")

    assert "Envie um arquivo .xlsx ou .csv" in html


def test_ctp_sem_multiplicador_mostra_erro_e_nao_grava(client, produtos):
    antes = len(produtos.listar_todos())
    arquivo = _xlsx([CABECALHO_CTP, ["Anel ctp", 10, 1, 2, 0]])

    _resposta, html = _enviar(client, arquivo)

    assert "escolha um multiplicador" in html
    assert len(produtos.listar_todos()) == antes


def test_importar_exige_login(client_anonimo):
    pagina = client_anonimo.get("/produtos/importar")
    envio = client_anonimo.post("/produtos/importar", data={})

    assert pagina.status_code == 302
    assert envio.status_code == 302
    assert "login" in pagina.headers["Location"]


def test_arquivo_grande_demais_usa_a_mensagem_da_planilha(client, app_flask):
    app_flask.config["MAX_CONTENT_LENGTH"] = 1024
    dados = {"arquivo": (io.BytesIO(b"x" * 5000), "lista.xlsx")}

    resposta = client.post(
        "/produtos/importar", data=dados, follow_redirects=True
    )

    assert "A planilha deve ter no máximo 2 MB." in resposta.get_data(as_text=True)
