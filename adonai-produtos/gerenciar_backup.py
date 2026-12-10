"""Cria e restaura backups do ADONAI (banco SQLite + fotos).

Uso, dentro da pasta do projeto:
    python gerenciar_backup.py criar
    python gerenciar_backup.py criar --em OUTRA_PASTA
    python gerenciar_backup.py restaurar PASTA_DO_BACKUP PASTA_DE_DESTINO
"""

import argparse
from pathlib import Path

from flask import Flask

from adonai.config import caminho_das_fotos, caminho_do_banco
from adonai.dados import backup


def main():
    parser = argparse.ArgumentParser(description="Backup e restauração do ADONAI.")
    comandos = parser.add_subparsers(dest="comando", required=True)

    criar = comandos.add_parser("criar", help="cria um backup novo")
    criar.add_argument(
        "--em", help="pasta onde guardar (padrão: backup/ ao lado do banco)"
    )

    restaurar = comandos.add_parser(
        "restaurar", help="restaura um backup numa pasta nova"
    )
    restaurar.add_argument("pasta_backup")
    restaurar.add_argument("pasta_destino")

    args = parser.parse_args()

    # App mínimo: não usa create_app, que criaria um banco vazio se o
    # caminho estivesse errado.
    app = Flask(__name__)
    app.config["DB_PATH"] = caminho_do_banco()
    app.config["UPLOAD_FOLDER"] = caminho_das_fotos()

    with app.app_context():
        try:
            if args.comando == "criar":
                base = Path(args.em) if args.em else caminho_do_banco().parent / "backup"
                pasta = backup.criar_backup(base)
                print(f"Backup criado em: {pasta}")
            else:
                resumo = backup.restaurar_backup(args.pasta_backup, args.pasta_destino)
                print(f"Backup conferido e restaurado em: {args.pasta_destino}")
                print(f"Produtos no banco: {resumo['produtos']}")
                print(f"Fotos restauradas: {resumo['fotos']}")
                if resumo["fotos_faltando"]:
                    print("ATENÇÃO: produtos citam fotos que não estão no backup:")
                    for nome in resumo["fotos_faltando"]:
                        print(f"  - {nome}")
                else:
                    print("Todas as fotos citadas pelos produtos existem.")
        except (ValueError, OSError) as erro:
            raise SystemExit(f"Erro: {erro}")


if __name__ == "__main__":
    main()
