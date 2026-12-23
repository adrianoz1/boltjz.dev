"""Testes do site boltjz.dev (páginas estáticas do GitHub Pages).

Cobertura: toda página (todo index.html) precisa estar em PAGINAS, com os testes
estáticos e o teste no navegador. Página nova sem teste derruba a esteira.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PAGINAS = {
    "index.html": "Bolt",
    "consultoria/index.html": "Consultoria",
    "hack/index.html": "hacker",
    "recomecar/index.html": "recome",
    "cancelar/index.html": "inscrição",
}
IGNORAR = {".git", ".github", "tests", "node_modules", "_site"}


class Coletor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.refs, self.metas, self.titulo, self._no_titulo = [], [], [], "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        for chave in ("href", "src"):
            if a.get(chave):
                self.refs.append(a[chave])
        if tag == "meta":
            self.metas.append(a)
        self._no_titulo = tag == "title"

    def handle_data(self, data):
        if self._no_titulo:
            self.titulo += data

    def handle_endtag(self, tag):
        if tag == "title":
            self._no_titulo = False


def ler(pagina):
    c = Coletor()
    c.feed((RAIZ / pagina).read_text(encoding="utf-8"))
    return c


def test_toda_pagina_tem_teste():
    existentes = {str(p.relative_to(RAIZ)) for p in RAIZ.rglob("index.html") if not IGNORAR & set(p.relative_to(RAIZ).parts)}
    sem_teste = existentes - set(PAGINAS)
    assert not sem_teste, f"Páginas sem teste: {sorted(sem_teste)}. Adicione em PAGINAS."


@pytest.mark.parametrize("pagina", PAGINAS)
def test_estrutura_e_titulo(pagina):
    c = ler(pagina)
    texto = (RAIZ / pagina).read_text(encoding="utf-8")
    assert texto.lstrip().lower().startswith("<!doctype html>")
    assert re.search(r'<html[^>]+lang="pt-BR"', texto)
    assert PAGINAS[pagina].lower() in c.titulo.lower(), c.titulo
    assert any(m.get("name") == "viewport" for m in c.metas)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_tem_politica_de_seguranca(pagina):
    csp = [m.get("content", "") for m in ler(pagina).metas if m.get("http-equiv", "").lower() == "content-security-policy"]
    assert csp, "sem Content-Security-Policy"
    assert "default-src 'self'" in csp[0] or "default-src 'none'" in csp[0]
    assert "unsafe-eval" not in csp[0]


@pytest.mark.parametrize("pagina", PAGINAS)
def test_links_internos_existem(pagina):
    base = (RAIZ / pagina).parent
    for ref in ler(pagina).refs:
        if re.match(r"^(https?:|mailto:|tel:|#|data:)", ref):
            continue
        alvo = (base / ref.split("#")[0].split("?")[0]).resolve()
        if alvo.is_dir():
            alvo = alvo / "index.html"
        assert alvo.exists(), f"{pagina}: link quebrado para {ref}"


@pytest.mark.parametrize("pagina", PAGINAS)
def test_links_externos_seguros(pagina):
    for ref in ler(pagina).refs:
        assert not ref.startswith("http://"), f"{pagina}: use https em {ref}"


def test_nenhum_segredo_no_site():
    padroes = [r"AKIA[0-9A-Z]{16}", r"aws_secret_access_key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"ghp_[A-Za-z0-9]{30,}"]
    for arquivo in RAIZ.rglob("*"):
        if arquivo.is_file() and arquivo.suffix in {".html", ".js", ".css", ".json", ".txt"} and not IGNORAR & set(arquivo.relative_to(RAIZ).parts):
            texto = arquivo.read_text(encoding="utf-8", errors="ignore")
            for p in padroes:
                assert not re.search(p, texto), f"possível segredo em {arquivo}"


def test_dominio_e_checkout():
    assert (RAIZ / "CNAME").read_text().strip() == "boltjz.dev"
    consultoria = (RAIZ / "consultoria/index.html").read_text(encoding="utf-8")
    assert "data-checkout" in consultoria and "https://pay.kiwify.com.br/" in consultoria


def test_formularios_apontam_para_a_api():
    for pagina in ("hack/index.html", "recomecar/index.html"):
        texto = (RAIZ / pagina).read_text(encoding="utf-8")
        assert "https://srkcia818b.execute-api.us-east-1.amazonaws.com/inscrever" in texto
    assert "lista:'recomecar'" in (RAIZ / "recomecar/index.html").read_text(encoding="utf-8").replace(" ", "").replace('"', "'")
