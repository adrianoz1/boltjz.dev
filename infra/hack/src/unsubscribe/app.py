"""Cancelar inscrição: remove o email de todas as listas (tabela nova e base antiga).

O link de cada email leva e (email em base64url) e t (assinatura HMAC), então
ninguém consegue descadastrar outra pessoa só sabendo o endereço.
Atende tanto o botão da página boltjz.dev/cancelar quanto o "cancelar inscrição"
de um clique do Gmail/Yahoo (POST com List-Unsubscribe=One-Click).
"""
import base64
import hashlib
import hmac
import json
import logging
import os
from urllib.parse import parse_qs

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)

DDB = boto3.client("dynamodb")
TABELAS = [t.strip() for t in os.environ["TABLES"].split(",") if t.strip()]
_CHAVE = None


def chave():
    global _CHAVE
    if _CHAVE is None:
        sm = boto3.client("secretsmanager")
        _CHAVE = sm.get_secret_value(SecretId=os.environ["SECRET_ID"])["SecretString"].encode()
    return _CHAVE


def assinatura(email):
    return hmac.new(chave(), email.encode(), hashlib.sha256).hexdigest()[:32]


def resposta(status, corpo):
    return {"statusCode": status, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(corpo, ensure_ascii=False)}


def ler_parametros(event):
    p = dict(event.get("queryStringParameters") or {})
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", "replace")
    if body:
        try:
            p.update({k: v for k, v in json.loads(body).items() if isinstance(v, str)})
        except (json.JSONDecodeError, AttributeError):
            p.update({k: v[0] for k, v in parse_qs(body).items()})
    return p


def handler(event, context):
    if len(event.get("body") or "") > 4096:
        return resposta(413, {"ok": False, "erro": "Dados grandes demais."})
    p = ler_parametros(event)
    try:
        e = p.get("e", "")
        email = base64.urlsafe_b64decode(e + "=" * (-len(e) % 4)).decode("utf-8").strip()
    except Exception:
        return resposta(400, {"ok": False, "erro": "Link inválido."})

    if not email or "@" not in email or not hmac.compare_digest(assinatura(email), p.get("t", "")):
        return resposta(403, {"ok": False, "erro": "Link inválido ou incompleto."})

    removidos = []
    for tabela in TABELAS:
        for chave_email in {email, email.lower()}:
            r = DDB.delete_item(TableName=tabela, Key={"email": {"S": chave_email}}, ReturnValues="ALL_OLD")
            if r.get("Attributes"):
                removidos.append(tabela)
    log.info("cancelado: %s (removido de %s)", hashlib.sha256(email.lower().encode()).hexdigest()[:12], removidos or "nenhuma")
    return resposta(200, {"ok": True})
