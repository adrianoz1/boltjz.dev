"""Inscrição na lista do curso (boltjz.dev/hack).

Recebe {nome, email} pela Function URL, grava no DynamoDB (um registro por email)
e manda o email de confirmação pelo SES a partir de noreply@boltjz.dev.
"""
import json
import os
import re
import hashlib
import logging
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
SES = boto3.client("sesv2")
FROM = os.environ.get("FROM_ADDRESS", "Bolt <noreply@boltjz.dev>")
LISTA = os.environ.get("LIST_NAME", "hack")

FONTES = [  # domínio de onde a pessoa veio -> nome da fonte
    ("youtube", "youtube"), ("youtu.be", "youtube"), ("instagram", "instagram"),
    ("tiktok", "tiktok"), ("whatsapp", "whatsapp"), ("wa.me", "whatsapp"),
    ("t.co", "x"), ("twitter", "x"), ("x.com", "x"), ("linkedin", "linkedin"),
    ("facebook", "facebook"), ("fb.me", "facebook"), ("google", "google"),
    ("bing", "bing"), ("duckduckgo", "duckduckgo"), ("discord", "discord"),
    ("telegram", "telegram"), ("t.me", "telegram"), ("boltjz.dev", "site boltjz.dev"),
]


def descobrir_fonte(utm_source, referencia):
    if utm_source:
        return utm_source.strip().lower()[:50]
    host = re.sub(r"^https?://", "", referencia or "").split("/")[0].lower()
    if not host:
        return "direto"
    for trecho, nome in FONTES:
        # domínios curtos (t.co, x.com, wa.me...) só valem como domínio inteiro
        curto = "." in trecho and len(trecho) <= 8
        if (host == trecho or host.endswith("." + trecho)) if curto else trecho in host:
            return nome
    return host[:60]


EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


def resposta(status, corpo):
    # CORS fica por conta da configuração da Function URL
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(corpo, ensure_ascii=False),
    }


def ler_corpo(event):
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        body = base64.b64decode(body).decode("utf-8", "replace")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {}


def handler(event, context):
    metodo = event.get("requestContext", {}).get("http", {}).get("method", "POST")
    if metodo == "OPTIONS":
        return resposta(204, {})
    if metodo != "POST":
        return resposta(405, {"ok": False, "erro": "método não permitido"})

    dados = ler_corpo(event)

    # campo-isca: gente de verdade não preenche
    if dados.get("site"):
        return resposta(200, {"ok": True})

    email = str(dados.get("email", "")).strip().lower()[:254]
    nome = re.sub(r"\s+", " ", str(dados.get("nome", ""))).strip()[:80]
    if not EMAIL_RE.match(email):
        return resposta(400, {"ok": False, "erro": "Esse email não parece válido."})

    utm = {k: str(dados.get(k, ""))[:100] for k in ("utm_source", "utm_medium", "utm_campaign") if dados.get(k)}
    ip = event.get("requestContext", {}).get("http", {}).get("sourceIp", "")
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")

    item = {
        "email": email,
        "lista": LISTA,
        "criadoEm": agora,
        "origem": str(dados.get("origem", "boltjz.dev/hack"))[:200],
        # guarda só um hash do IP, para achar abuso sem guardar o dado pessoal
        "ipHash": hashlib.sha256(ip.encode()).hexdigest()[:16] if ip else "",
        "confirmacaoEnviada": False,
    }
    referencia = str(dados.get("ref", ""))[:300]
    item["fonte"] = descobrir_fonte(utm.get("utm_source"), referencia)
    if referencia:
        item["referencia"] = referencia
    if nome:
        item["nome"] = nome
    if utm:
        item["utm"] = utm

    try:
        TABLE.put_item(Item=item, ConditionExpression="attribute_not_exists(email)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            # já inscrito: responde igual e não manda email de novo
            return resposta(200, {"ok": True, "jaInscrito": True})
        log.exception("erro ao gravar")
        return resposta(500, {"ok": False, "erro": "Não foi possível fazer sua inscrição agora. Tente de novo em instantes."})

    try:
        enviar_confirmacao(email, nome)
        TABLE.update_item(
            Key={"email": email},
            UpdateExpression="SET confirmacaoEnviada = :t",
            ExpressionAttributeValues={":t": True},
        )
    except ClientError:
        # a inscrição vale mesmo se o email falhar (ex.: SES ainda em sandbox)
        log.exception("falha ao enviar confirmação para %s", email)

    return resposta(200, {"ok": True})


def enviar_confirmacao(email, nome):
    primeiro = nome.split(" ")[0] if nome else ""
    oi = f"Olá, {primeiro}!" if primeiro else "Olá!"
    texto = (
        f"{oi}\n\n"
        "Sua inscrição no curso gratuito de hacker ético do Bolt está confirmada.\n\n"
        "As aulas começam a sair em janeiro. Quando a primeira estiver no ar, "
        "você vai receber neste email o link para acessar a plataforma e assistir às aulas.\n\n"
        "Até lá, fique de olho no canal: https://www.youtube.com/@boltjz\n\n"
        "Valeu,\nBolt ⚡\n\n"
        "Você recebeu este email porque se inscreveu em boltjz.dev/hack. "
        "Se não foi você, basta ignorar esta mensagem."
    )
    html = f"""<!doctype html><html lang="pt-BR"><body style="margin:0;background:#0a011a;padding:32px 16px;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#170f26;border-radius:18px;padding:32px;color:#ffffff">
<tr><td style="font-size:22px;font-weight:800;letter-spacing:.02em">BOLT <span style="color:#ffd13d">⚡</span></td></tr>
<tr><td style="padding-top:24px;font-size:26px;font-weight:800;line-height:1.15">{oi}<br>Sua inscrição está <span style="color:#ffd13d">confirmada</span>.</td></tr>
<tr><td style="padding-top:18px;font-size:16px;line-height:1.6;color:#cfc6e6">Você está na lista do curso gratuito de <b style="color:#fff">hacker ético</b> do Bolt.<br><br>
As aulas começam a sair em <b style="color:#fff">janeiro</b>. Quando a primeira estiver no ar, você vai receber neste email o link para acessar a plataforma e assistir às aulas.</td></tr>
<tr><td style="padding-top:26px"><a href="https://www.youtube.com/@boltjz" style="display:inline-block;background:#ffd13d;color:#0a011a;text-decoration:none;font-weight:800;padding:14px 22px;border-radius:12px">Enquanto isso, veja o canal →</a></td></tr>
<tr><td style="padding-top:28px;font-size:16px;color:#cfc6e6">Valeu,<br><b style="color:#fff">Bolt ⚡</b></td></tr>
</table>
<p style="max-width:520px;font-size:12px;color:#8a80a6;line-height:1.5;margin:16px auto 0">Você recebeu este email porque se inscreveu em boltjz.dev/hack. Se não foi você, basta ignorar esta mensagem.</p>
</td></tr></table></body></html>"""

    SES.send_email(
        FromEmailAddress=FROM,
        Destination={"ToAddresses": [email]},
        Content={
            "Simple": {
                "Subject": {"Data": "Inscrição confirmada ⚡ curso de hacker ético", "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": texto, "Charset": "UTF-8"},
                    "Html": {"Data": html, "Charset": "UTF-8"},
                },
            }
        },
    )
