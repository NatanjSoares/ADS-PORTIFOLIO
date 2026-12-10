"""Backup e restauração do banco SQLite e das fotos.

`criar_backup` precisa de um app ativo (usa DB_PATH e UPLOAD_FOLDER).
`restaurar_backup` e `banco_esta_integro` só usam caminhos de arquivo.
"""

import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from flask import current_app

from adonai.dados import banco
from adonai.regras import backup as regras


def _abrir_somente_leitura(caminho):
    """Abre o banco só para leitura, sem risco de alterar o arquivo."""
    uri = Path(caminho).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def banco_esta_integro(caminho):
    """True se o arquivo é um banco SQLite que passa no integrity_check."""
    caminho = Path(caminho)
    if not caminho.is_file():
        return False

    try:
        with closing(_abrir_somente_leitura(caminho)) as conexao:
            resultado = conexao.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.DatabaseError:
        return False

    return resultado == [("ok",)]


def copiar_banco(destino):
    """Copia o banco em uso com a função de backup do SQLite.

    É seguro mesmo com o sistema funcionando: a cópia sai consistente.
    """
    origem = Path(current_app.config["DB_PATH"])
    if not origem.is_file():
        raise FileNotFoundError(f"Banco não encontrado: {origem}")
    with (
        closing(banco.conectar()) as conexao_origem,
        closing(sqlite3.connect(destino)) as conexao_destino,
    ):
        conexao_origem.backup(conexao_destino)


def criar_backup(pasta_base):
    """Cria uma pasta nova em `pasta_base` com o banco, as fotos e o manifesto.

    Nunca sobrescreve: se a pasta já existir, dá erro. Devolve o caminho dela.
    """
    agora = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    pasta = Path(pasta_base) / f"backup-{agora}"
    pasta.mkdir(parents=True, exist_ok=False)

    copia_banco = pasta / regras.NOME_BANCO
    copiar_banco(copia_banco)
    if not banco_esta_integro(copia_banco):
        raise ValueError(
            f"A cópia do banco falhou na verificação de integridade: {pasta}"
        )

    # Primeiro o banco, depois as fotos.
    fotos = regras.copiar_fotos(
        current_app.config["UPLOAD_FOLDER"], pasta / regras.NOME_PASTA_FOTOS
    )

    manifesto = regras.montar_manifesto(regras.calcular_hash(copia_banco), fotos)
    regras.gravar_manifesto(pasta, manifesto)
    return pasta


def _produtos_e_fotos_citadas(caminho):
    with closing(_abrir_somente_leitura(caminho)) as conexao:
        total = conexao.execute("SELECT COUNT(*) FROM produtos").fetchone()[0]
        citadas = [
            linha[0]
            for linha in conexao.execute(
                "SELECT foto FROM produtos WHERE foto IS NOT NULL AND foto != ''"
            )
        ]
    return total, citadas


def restaurar_backup(pasta_backup, destino):
    """Restaura um backup numa pasta NOVA (nunca mexe nos dados em uso).

    Confere os hashes antes e depois de copiar, e roda o integrity_check.
    Devolve um resumo com os produtos, as fotos e as fotos que faltam.
    """
    pasta_backup = Path(pasta_backup)
    destino = Path(destino)

    problemas = regras.conferir_backup(pasta_backup)
    if problemas:
        raise ValueError("Backup inválido: " + "; ".join(problemas))

    if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
        raise ValueError(
            f"A pasta de destino precisa estar vazia ou não existir: {destino}"
        )

    destino.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pasta_backup / regras.NOME_BANCO, destino / regras.NOME_BANCO)
    shutil.copy2(
        pasta_backup / regras.NOME_MANIFESTO, destino / regras.NOME_MANIFESTO
    )
    fotos = regras.copiar_fotos(
        pasta_backup / regras.NOME_PASTA_FOTOS, destino / regras.NOME_PASTA_FOTOS
    )

    problemas = regras.conferir_backup(destino)
    if not problemas and not banco_esta_integro(destino / regras.NOME_BANCO):
        problemas = ["o banco restaurado falhou na verificação de integridade"]
    if problemas:
        raise ValueError(
            f"A restauração em {destino} não passou na conferência: "
            + "; ".join(problemas)
        )

    total, citadas = _produtos_e_fotos_citadas(destino / regras.NOME_BANCO)
    faltando = sorted({nome for nome in citadas if nome not in fotos})
    return {"produtos": total, "fotos": len(fotos), "fotos_faltando": faltando}
