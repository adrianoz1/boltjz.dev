"""Abre cada página num Chromium de verdade: sem erro de JavaScript e com o conteúdo principal na tela."""
import http.server
import threading
from functools import partial
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from test_site import PAGINAS, RAIZ


@pytest.fixture(scope="module")
def servidor():
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(RAIZ))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("pagina", PAGINAS)
def test_abre_sem_erro(servidor, navegador, pagina):
    erros = []
    pg = navegador.new_page()
    pg.on("pageerror", lambda e: erros.append(str(e)))
    # chamadas externas (API, fontes, imagens) não saem do teste
    pg.route("**/*", lambda rota: rota.continue_() if rota.request.url.startswith(servidor) else rota.abort())
    caminho = "/" + pagina.removesuffix("index.html")
    pg.goto(servidor + caminho, wait_until="load")
    pg.wait_for_timeout(300)
    assert not erros, erros
    assert pg.locator("h1:visible").count() >= 1
    pg.close()


def test_contador_da_consultoria(servidor, navegador):
    pg = navegador.new_page()
    pg.route("**/*", lambda rota: rota.continue_() if rota.request.url.startswith(servidor) else rota.abort())
    pg.goto(servidor + "/consultoria/?utm_source=teste")
    pg.wait_for_timeout(1200)
    corpo = pg.inner_text("body").lower()
    assert ("fecha em" in corpo) or ("fechad" in corpo) or ("encerrad" in corpo)
    links = pg.eval_on_selector_all("[data-checkout]", "els => els.map(e => e.href)")
    assert links
    if "fecha em" in corpo:  # inscrições abertas: o checkout leva a UTM junto
        assert all("utm_source=teste" in l for l in links)
    pg.close()
