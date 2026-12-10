"""Regras do backup: hashes, cópia das fotos e manifesto.

Só mexe com arquivos: sem Flask e sem banco de dados.
"""

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

NOME_BANCO = "produtos.db"
NOME_PASTA_FOTOS = "fotos"
NOME_MANIFESTO = "manifesto.json"


def calcular_hash(caminho):
    """Impressão digital (SHA-256) de um arquivo: muda se um byte mudar."""
    sha = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            sha.update(bloco)
    return sha.hexdigest()


def copiar_fotos(pasta_origem, pasta_destino):
    """Copia as fotos para a pasta de destino e devolve {nome: hash}."""
    pasta_origem = Path(pasta_origem)
    pasta_destino = Path(pasta_destino)
    pasta_destino.mkdir(parents=True, exist_ok=True)

    hashes = {}
    if not pasta_origem.is_dir():
        return hashes

    for foto in sorted(pasta_origem.iterdir()):
        if foto.is_file() and not foto.name.startswith("."):
            copia = pasta_destino / foto.name
            shutil.copy2(foto, copia)
            hashes[foto.name] = calcular_hash(copia)
    return hashes


def montar_manifesto(hash_banco, hashes_fotos):
    """Resumo do backup: quando foi feito e o hash de cada arquivo."""
    return {
        "criado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "banco": {"arquivo": NOME_BANCO, "sha256": hash_banco},
        "fotos": {"quantidade": len(hashes_fotos), "sha256": hashes_fotos},
    }


def gravar_manifesto(pasta, manifesto):
    texto = json.dumps(manifesto, indent=2, ensure_ascii=False)
    (Path(pasta) / NOME_MANIFESTO).write_text(texto + "\n", encoding="utf-8")


def conferir_backup(pasta):
    """Compara os arquivos da pasta com o manifesto.

    Devolve a lista de problemas encontrados (lista vazia = tudo certo).
    """
    pasta = Path(pasta)
    caminho_manifesto = pasta / NOME_MANIFESTO
    if not caminho_manifesto.is_file():
        return [f"{NOME_MANIFESTO} não encontrado"]

    try:
        manifesto = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
        hash_banco = manifesto["banco"]["sha256"]
        hashes_fotos = manifesto["fotos"]["sha256"]
    except (ValueError, KeyError, TypeError):
        return [f"{NOME_MANIFESTO} inválido"]

    problemas = []

    banco = pasta / NOME_BANCO
    if not banco.is_file():
        problemas.append(f"banco ausente: {NOME_BANCO}")
    elif calcular_hash(banco) != hash_banco:
        problemas.append(f"banco alterado: {NOME_BANCO}")

    pasta_fotos = pasta / NOME_PASTA_FOTOS
    for nome, hash_esperado in hashes_fotos.items():
        foto = pasta_fotos / nome
        if not foto.is_file():
            problemas.append(f"foto ausente: {nome}")
        elif calcular_hash(foto) != hash_esperado:
            problemas.append(f"foto alterada: {nome}")

    if pasta_fotos.is_dir():
        for foto in sorted(pasta_fotos.iterdir()):
            if foto.is_file() and foto.name not in hashes_fotos:
                problemas.append(f"foto fora do manifesto: {foto.name}")

    return problemas
