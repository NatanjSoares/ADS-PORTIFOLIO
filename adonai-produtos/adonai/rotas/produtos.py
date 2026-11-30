"""Rotas de produtos: página inicial, lista, cadastro, edição, exclusão e exportação."""

from datetime import date

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from adonai.dados import multiplicadores, produtos
from adonai.regras import exportacao, fotos, importacao
from adonai.regras.validacao import campos_do_produto, validar_formulario

bp = Blueprint("produtos", __name__)

# formato -> (função que gera o arquivo, tipo do arquivo)
FORMATOS_EXPORTACAO = {
    "xlsx": (
        exportacao.gerar_xlsx,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    "csv": (exportacao.gerar_csv, "text/csv; charset=utf-8"),
}


@bp.route("/")
def home():
    return render_template("home.html")


@bp.route("/produtos")
def listar():
    """READ — lista todos os produtos, com busca opcional por nome."""

    termo = request.args.get("q", "").strip()

    dados = (
        produtos.buscar_por_nome(termo)
        if termo
        else produtos.listar_todos()
    )

    return render_template(
        "listar.html",
        produtos=dados,
        termo=termo
    )


@bp.route("/novo", methods=["GET", "POST"])
def novo():
    """CREATE — cadastra um novo produto (a foto é opcional)."""

    if request.method == "POST":

        erro = validar_formulario(request.form)
        foto = request.files.get("foto")

        if not erro:
            erro = fotos.validar_foto(foto)

        if erro:
            flash(erro, "erro")

            return render_template(
                "form.html",
                produto=request.form,
                titulo="Novo produto"
            )

        pasta = current_app.config["UPLOAD_FOLDER"]
        nome_foto = None

        if fotos.tem_foto(foto):
            nome_foto = fotos.salvar_foto(foto, pasta)

        try:
            produtos.criar(**campos_do_produto(request.form), foto=nome_foto)
        except Exception:
            fotos.remover_foto(nome_foto, pasta)
            raise

        flash("Produto cadastrado com sucesso.", "sucesso")

        return redirect(url_for("produtos.listar"))

    return render_template(
        "form.html",
        produto=None,
        titulo="Novo produto"
    )


@bp.route("/editar/<int:produto_id>", methods=["GET", "POST"])
def editar(produto_id):
    """UPDATE — edita um produto existente (e a foto, se for o caso)."""

    produto = produtos.buscar_por_id(produto_id)

    if produto is None:
        flash("Produto não encontrado.", "erro")

        return redirect(url_for("produtos.listar"))

    if request.method == "POST":

        erro = validar_formulario(request.form)
        foto = request.files.get("foto")

        if not erro:
            erro = fotos.validar_foto(foto)

        if erro:
            flash(erro, "erro")

            return render_template(
                "form.html",
                produto={**request.form, "id": produto_id, "foto": produto["foto"]},
                titulo="Editar produto"
            )

        pasta = current_app.config["UPLOAD_FOLDER"]
        foto_antiga = produto["foto"]
        trocar = fotos.tem_foto(foto)
        remover = bool(request.form.get("remover_foto"))
        nova_foto = fotos.salvar_foto(foto, pasta) if trocar else None

        try:
            produtos.atualizar(produto_id, **campos_do_produto(request.form))

            if nova_foto:
                produtos.definir_foto(produto_id, nova_foto)
            elif remover:
                produtos.definir_foto(produto_id, None)
        except Exception:
            fotos.remover_foto(nova_foto, pasta)
            raise

        # só depois que o banco deu certo é seguro apagar a foto antiga
        if nova_foto or remover:
            fotos.remover_foto(foto_antiga, pasta)

        flash("Produto atualizado com sucesso.", "sucesso")

        return redirect(url_for("produtos.listar"))

    return render_template(
        "form.html",
        produto=produto,
        titulo="Editar produto"
    )


@bp.route("/excluir/<int:produto_id>", methods=["POST"])
def excluir(produto_id):
    """DELETE — remove um produto e a foto dele."""

    produto = produtos.buscar_por_id(produto_id)

    if produto and produtos.excluir(produto_id):
        fotos.remover_foto(produto["foto"], current_app.config["UPLOAD_FOLDER"])
        flash("Produto excluído.", "sucesso")
    else:
        flash("Produto não encontrado.", "erro")

    return redirect(url_for("produtos.listar"))

@bp.route("/produtos/exportar/<formato>")
def exportar(formato):
    """EXPORTAR — baixa os produtos da lista (respeitando a busca) em xlsx ou csv."""

    if formato not in FORMATOS_EXPORTACAO:
        abort(404)

    gerar, tipo = FORMATOS_EXPORTACAO[formato]
    termo = request.args.get("q", "").strip()

    dados = (
        produtos.buscar_por_nome(termo)
        if termo
        else produtos.listar_todos()
    )

    nome_arquivo = f"produtos-{date.today().isoformat()}.{formato}"

    return Response(
        gerar(dados),
        content_type=tipo,
        headers={
            "Content-Disposition": f'attachment; filename="{nome_arquivo}"',
            "Cache-Control": "no-store",
        },
    )
@bp.route("/produtos/importar", methods=["GET", "POST"])
def importar():
    """IMPORTAR — cadastra produtos de uma planilha (.xlsx) ou CSV, tudo ou nada."""

    contexto = {
        "multiplicadores": multiplicadores.listar_multiplicadores(),
        "resultado": None,
        "importados": 0,
    }

    if request.method == "POST":
        arquivo = request.files.get("arquivo")

        if arquivo is None or not arquivo.filename:
            flash("Escolha um arquivo para importar.", "erro")
            return render_template("importar.html", **contexto)

        try:
            resultado = importacao.ler_produtos(
                arquivo.filename,
                arquivo.read(),
                produtos.nomes_cadastrados(),
                request.form.get("multiplicador") or None,
            )
        except importacao.ErroDeImportacao as erro:
            flash(str(erro), "erro")
            return render_template("importar.html", **contexto)

        contexto["resultado"] = resultado

        if resultado.erros:
            flash(
                "Nada foi importado. Corrija as linhas abaixo e envie de novo.",
                "erro",
            )
        elif not resultado.produtos:
            flash("Nenhum produto novo para importar.", "erro")
        else:
            contexto["importados"] = produtos.criar_varios(resultado.produtos)
            flash(
                f"{contexto['importados']} produto(s) importado(s) com sucesso.",
                "sucesso",
            )

    return render_template("importar.html", **contexto)
