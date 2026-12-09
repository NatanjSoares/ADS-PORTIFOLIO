"""Confere as regras de segurança do compose de produção."""

from pathlib import Path

import pytest
import yaml

ARQUIVO = Path(__file__).resolve().parent.parent / "docker-compose.prod.yml"


@pytest.fixture(scope="module")
def compose():
    assert ARQUIVO.exists(), "docker-compose.prod.yml não existe"
    return yaml.safe_load(ARQUIVO.read_text(encoding="utf-8"))


def test_nome_do_projeto_fixo(compose):
    # Mudar o nome faria o servidor criar volumes novos e vazios.
    assert compose["name"] == "cruddeclientesflask"


def test_volumes_de_dados_e_fotos_mantidos(compose):
    assert "dados" in compose["volumes"]
    assert "fotos" in compose["volumes"]
    montagens = compose["services"]["web"]["volumes"]
    assert "dados:/data" in montagens
    assert "fotos:/app/static/uploads" in montagens


def test_web_nao_publica_porta(compose):
    # Só o proxy pode falar com o web; nada de porta aberta na internet.
    assert "ports" not in compose["services"]["web"]


def test_web_em_modo_seguro(compose):
    web = compose["services"]["web"]
    assert web["environment"]["COOKIE_SEGURO"] == "1"
    assert web["environment"]["FLASK_DEBUG"] == "0"
    assert web["restart"] == "unless-stopped"


def test_somente_o_proxy_publica_portas(compose):
    assert compose["services"]["caddy"]["ports"] == ["80:80", "443:443"]
def test_proxy_fix_configurado_para_um_proxy_confiavel(compose):
    web = compose["services"]["web"]

    assert web["environment"]["PROXY_FIX_X_FOR"] == "1"
