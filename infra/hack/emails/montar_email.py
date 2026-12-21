"""Monta o JSON de envio (sesv2 send-email) de um email da pasta emails/<nome>
para um destinatário, com link e cabeçalhos de cancelar inscrição assinados.

Uso: python3 montar_email.py <pasta> <para> <assunto> <chave> <url_api_cancelar>
"""
import base64
import hashlib
import hmac
import json
import sys
from urllib.parse import urlencode


def links_cancelar(email, chave, url_api):
    e = base64.urlsafe_b64encode(email.encode()).decode().rstrip("=")
    t = hmac.new(chave.encode(), email.encode(), hashlib.sha256).hexdigest()[:32]
    qs = urlencode({"e": e, "t": t})
    return f"https://boltjz.dev/cancelar/?{qs}", f"{url_api}?{qs}"


def montar(pasta, para, assunto, chave, url_api, base="."):
    pagina, um_clique = links_cancelar(para, chave, url_api)
    html = open(f"{base}/{pasta}/email.html", encoding="utf-8").read().replace("{{CANCELAR}}", pagina)
    txt = open(f"{base}/{pasta}/email.txt", encoding="utf-8").read().replace("{{CANCELAR}}", pagina)
    return {
        "FromEmailAddress": "Bolt <noreply@boltjz.dev>",
        "Destination": {"ToAddresses": [para]},
        "Content": {"Simple": {
            "Subject": {"Data": assunto, "Charset": "UTF-8"},
            "Body": {"Html": {"Data": html, "Charset": "UTF-8"}, "Text": {"Data": txt, "Charset": "UTF-8"}},
            "Headers": [
                {"Name": "List-Unsubscribe", "Value": f"<{um_clique}>, <mailto:noreply@boltjz.dev?subject=cancelar>"},
                {"Name": "List-Unsubscribe-Post", "Value": "List-Unsubscribe=One-Click"},
            ],
        }},
    }


if __name__ == "__main__":
    pasta, para, assunto, chave, url_api = sys.argv[1:6]
    print(json.dumps(montar(pasta, para, assunto, chave, url_api), ensure_ascii=False))
