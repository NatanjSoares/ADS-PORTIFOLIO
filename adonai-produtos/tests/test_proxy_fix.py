from flask import request

from adonai import create_app


def criar_cliente(tmp_path, monkeypatch, proxy_fix_x_for):
    monkeypatch.setenv("SECRET_KEY", "chave-de-teste")
    monkeypatch.setenv("ADMIN_USER", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "senha-de-teste")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PROXY_FIX_X_FOR", str(proxy_fix_x_for))

    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
    })

    def mostrar_ip():
        return request.remote_addr or ""

    app.add_url_rule("/teste-ip", view_func=mostrar_ip)

    cliente = app.test_client()

    # Autentica somente o cliente utilizado neste teste.
    with cliente.session_transaction() as sessao:
        sessao["usuario"] = "admin"

    return cliente


def test_proxy_fix_reconhece_ip_encaminhado(tmp_path, monkeypatch):
    cliente = criar_cliente(tmp_path, monkeypatch, 1)

    resposta = cliente.get(
        "/teste-ip",
        headers={"X-Forwarded-For": "203.0.113.10"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.10"},
    )

    assert resposta.status_code == 200
    assert resposta.get_data(as_text=True) == "203.0.113.10"


def test_proxy_fix_desativado_usa_ip_da_conexao(tmp_path, monkeypatch):
    cliente = criar_cliente(tmp_path, monkeypatch, 0)

    resposta = cliente.get(
        "/teste-ip",
        headers={"X-Forwarded-For": "203.0.113.10"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.10"},
    )

    assert resposta.status_code == 200
    assert resposta.get_data(as_text=True) == "192.0.2.10"
