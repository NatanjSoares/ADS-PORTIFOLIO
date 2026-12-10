import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from adonai.config import RAIZ, caminho_das_fotos
from adonai.dados import backup, banco
from adonai.regras import backup as regras_backup


@pytest.fixture
def ambiente(app_flask):
    """App com duas fotos de mentira na pasta de uploads, dentro do app_context."""
    pasta_fotos = Path(app_flask.config["UPLOAD_FOLDER"])
    pasta_fotos.mkdir(parents=True, exist_ok=True)
    (pasta_fotos / "a.jpg").write_bytes(b"conteudo da foto a")
    (pasta_fotos / "b.png").write_bytes(b"conteudo da foto b")

    with app_flask.app_context():
        yield app_flask


def _contar_produtos(caminho):
    with closing(sqlite3.connect(caminho)) as conexao:
        return conexao.execute("SELECT COUNT(*) FROM produtos").fetchone()[0]


def test_backup_do_banco_tem_os_mesmos_produtos(ambiente, tmp_path):
    original = _contar_produtos(ambiente.config["DB_PATH"])

    pasta = backup.criar_backup(tmp_path / "backups")

    assert original > 0
    assert _contar_produtos(pasta / "produtos.db") == original


def test_backup_copia_as_fotos_sem_mexer_nos_originais(ambiente, tmp_path):
    pasta_fotos = Path(ambiente.config["UPLOAD_FOLDER"])
    banco_original = Path(ambiente.config["DB_PATH"])
    hash_foto = regras_backup.calcular_hash(pasta_fotos / "a.jpg")
    hash_banco = regras_backup.calcular_hash(banco_original)

    pasta = backup.criar_backup(tmp_path / "backups")

    assert (pasta / "fotos" / "a.jpg").read_bytes() == b"conteudo da foto a"
    assert (pasta / "fotos" / "b.png").read_bytes() == b"conteudo da foto b"
    assert regras_backup.calcular_hash(pasta_fotos / "a.jpg") == hash_foto
    assert regras_backup.calcular_hash(banco_original) == hash_banco


def test_manifesto_tem_os_hashes_e_a_conferencia_nao_acusa_problema(
    ambiente, tmp_path
):
    pasta = backup.criar_backup(tmp_path / "backups")

    manifesto = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))

    assert manifesto["fotos"]["quantidade"] == 2
    assert set(manifesto["fotos"]["sha256"]) == {"a.jpg", "b.png"}
    assert manifesto["banco"]["sha256"] == regras_backup.calcular_hash(
        pasta / "produtos.db"
    )
    assert regras_backup.conferir_backup(pasta) == []


def test_conferencia_acusa_foto_alterada(ambiente, tmp_path):
    pasta = backup.criar_backup(tmp_path / "backups")
    (pasta / "fotos" / "a.jpg").write_bytes(b"adulterada")

    problemas = regras_backup.conferir_backup(pasta)

    assert len(problemas) == 1
    assert "a.jpg" in problemas[0]


def test_integridade_aprova_banco_bom_e_reprova_arquivo_corrompido(tmp_path):
    bom = tmp_path / "bom.db"
    with closing(sqlite3.connect(bom)) as conexao, conexao:
        conexao.execute("CREATE TABLE t (x INTEGER)")

    ruim = tmp_path / "ruim.db"
    ruim.write_bytes(b"isto nao e um banco sqlite " * 100)

    assert backup.banco_esta_integro(bom) is True
    assert backup.banco_esta_integro(ruim) is False
    assert backup.banco_esta_integro(tmp_path / "nao-existe.db") is False


def test_restaurar_devolve_banco_e_fotos(ambiente, tmp_path):
    pasta = backup.criar_backup(tmp_path / "backups")
    destino = tmp_path / "restaurado"

    resumo = backup.restaurar_backup(pasta, destino)

    assert resumo["produtos"] > 0
    assert resumo["fotos"] == 2
    assert resumo["fotos_faltando"] == []
    assert (destino / "produtos.db").is_file()
    assert (destino / "fotos" / "b.png").read_bytes() == b"conteudo da foto b"


def test_restaurar_avisa_foto_citada_que_nao_existe(ambiente, tmp_path):
    with closing(banco.conectar()) as conexao, conexao:
        conexao.execute(
            "UPDATE produtos SET foto = 'sumiu.jpg' "
            "WHERE id = (SELECT MIN(id) FROM produtos)"
        )
    pasta = backup.criar_backup(tmp_path / "backups")

    resumo = backup.restaurar_backup(pasta, tmp_path / "restaurado")

    assert resumo["fotos_faltando"] == ["sumiu.jpg"]


def test_restaurar_recusa_destino_com_arquivos(ambiente, tmp_path):
    pasta = backup.criar_backup(tmp_path / "backups")
    destino = tmp_path / "ocupado"
    destino.mkdir()
    (destino / "algo.txt").write_text("importante", encoding="utf-8")

    with pytest.raises(ValueError):
        backup.restaurar_backup(pasta, destino)

    assert [p.name for p in destino.iterdir()] == ["algo.txt"]


def test_restaurar_recusa_backup_adulterado(ambiente, tmp_path):
    pasta = backup.criar_backup(tmp_path / "backups")
    (pasta / "fotos" / "a.jpg").write_bytes(b"adulterada")
    destino = tmp_path / "restaurado"

    with pytest.raises(ValueError):
        backup.restaurar_backup(pasta, destino)

    assert not destino.exists()


def test_caminho_das_fotos_le_a_variavel_de_ambiente(monkeypatch, tmp_path):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "minhas-fotos"))
    assert caminho_das_fotos() == tmp_path / "minhas-fotos"

    monkeypatch.delenv("UPLOAD_DIR")
    assert caminho_das_fotos() == RAIZ / "static" / "uploads"
