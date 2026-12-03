"""Testes do link de importação na lista de produtos."""


def test_lista_mostra_o_link_de_importacao(client):
    html = client.get("/produtos").get_data(as_text=True)

    assert 'href="/produtos/importar"' in html


def test_link_de_importacao_continua_com_busca(client):
    html = client.get("/produtos?q=anel").get_data(as_text=True)

    assert 'href="/produtos/importar"' in html
