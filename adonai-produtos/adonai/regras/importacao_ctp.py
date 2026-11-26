"""Conversão das linhas da planilha de custos (CTP) em produtos do ADONAI.

Recebe cada linha já como lista de textos e devolve o "formulário" de textos
que as regras de validação do cadastro entendem. Não lê arquivos, não acessa
o banco e não conhece rotas.

Regras (decididas com o dono do sistema):
- custo = Preço por Peça + Frete Total ÷ Quantidade de Peças (quantidade 0
  conta como 1 peça só para ratear o frete); o campo frete do produto fica 0;
- embalagem = Embalagem por Peça; estoque = Quantidade de Peças;
- categoria deduzida da primeira palavra do nome; descrição = nome;
- o multiplicador não vem da planilha: é escolhido na tela de importação.
"""

from decimal import Decimal

from adonai.regras import dinheiro

OBRIGATORIAS = ("produto", "preco por peca", "quantidade de pecas")
COLUNAS = OBRIGATORIAS + ("frete total", "embalagem por peca")

CATEGORIAS = {
    "anel": "Anéis",
    "brinco": "Brincos",
    "colar": "Colares",
    "pulseira": "Pulseiras",
    "conjunto": "Conjuntos",
    "kit": "Kits",
    "porta": "Porta-joias",
    "corrente": "Correntes",
}
CATEGORIA_PADRAO = "Outros"


def categoria_do_nome(nome):
    """Categoria pela primeira palavra do nome: 'Anel rubi' -> 'Anéis'."""
    palavras = nome.split()
    primeira = palavras[0].casefold() if palavras else ""
    return CATEGORIAS.get(primeira, CATEGORIA_PADRAO)


def _coluna(textos, colunas, nome):
    """Texto da coluna pelo nome do cabeçalho ('' se não existe ou está vazia)."""
    indice = colunas.get(nome)
    if indice is None or indice >= len(textos):
        return ""
    return textos[indice]


def _dinheiro(texto, rotulo):
    """Texto -> Decimal. Levanta ValueError com a mensagem pronta se não servir."""
    if not texto:
        return Decimal("0.00")

    try:
        valor = dinheiro.para_decimal(texto)
    except ValueError:
        raise ValueError(f"Informe um valor válido para {rotulo}.") from None

    if valor < 0:
        raise ValueError(f"{rotulo.capitalize()} não pode ser negativo.")

    return valor


def _quantidade(texto):
    if not texto:
        return 0

    try:
        quantidade = int(texto)
    except ValueError:
        raise ValueError("Informe uma quantidade de peças válida.") from None

    if quantidade < 0:
        raise ValueError("A quantidade de peças não pode ser negativa.")

    return quantidade


def converter_linha(textos, colunas, multiplicador):
    """Uma linha da planilha CTP -> (formulário, erro, aviso).

    Só um dos três vem preenchido. O aviso é para linhas que não são produtos
    (as notas do rodapé): ficam fora da importação, mas aparecem no relatório.
    """
    nome = _coluna(textos, colunas, "produto")
    preco_por_peca = _coluna(textos, colunas, "preco por peca")

    if not preco_por_peca:
        return None, None, f'"{nome}" ignorada: sem preço por peça.'

    try:
        preco = _dinheiro(preco_por_peca, "o preço por peça")
        frete = _dinheiro(_coluna(textos, colunas, "frete total"), "o frete")
        embalagem = _dinheiro(
            _coluna(textos, colunas, "embalagem por peca"), "a embalagem"
        )
        quantidade = _quantidade(_coluna(textos, colunas, "quantidade de pecas"))
    except ValueError as erro:
        return None, str(erro), None

    # o frete é dividido entre as peças; sem quantidade, conta como 1 peça
    custo = dinheiro.para_decimal(preco + frete / max(quantidade, 1))

    formulario = {
        "nome": nome,
        "categoria": categoria_do_nome(nome),
        "descricao": nome,
        "estoque": str(quantidade),
        "custo": str(custo),
        "embalagem": str(embalagem),
        "multiplicador": str(multiplicador),
    }
    return formulario, None, None
