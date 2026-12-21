"""Limpa das listas quem deu bounce permanente ou marcou o email como spam.

Dois gatilhos:
- SNS (na hora): eventos de bounce/complaint do configuration set do SES.
- Agendado (1x por dia): lê a lista de supressão da conta no SES, que também
  guarda bounces/reclamações de envios antigos, e remove esses endereços.
"""
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta, timezone

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)

DDB = boto3.client("dynamodb")
SES = boto3.client("sesv2")
TABELAS = [t.strip() for t in os.environ["TABLES"].split(",") if t.strip()]


_CHAVES = {}


def variantes(tabela, email):
    """Chaves gravadas na tabela que batem com o email, ignorando maiúsculas."""
    alvo = email.lower()
    if tabela not in _CHAVES:  # tabelas pequenas: lê as chaves uma vez por execução
        chaves, pagina = [], {}
        while True:
            r = DDB.scan(TableName=tabela, ProjectionExpression="email", **pagina)
            chaves += [i["email"]["S"] for i in r["Items"] if "email" in i]
            if "LastEvaluatedKey" not in r:
                break
            pagina = {"ExclusiveStartKey": r["LastEvaluatedKey"]}
        _CHAVES[tabela] = chaves
    return {email, alvo} | {c for c in _CHAVES[tabela] if c.lower() == alvo}


def remover(email, motivo):
    removido = []
    for tabela in TABELAS:
        for chave in variantes(tabela, email):
            r = DDB.delete_item(TableName=tabela, Key={"email": {"S": chave}}, ReturnValues="ALL_OLD")
            if r.get("Attributes"):
                removido.append(tabela)
    if removido:
        log.info("removido (%s): %s de %s", motivo, hashlib.sha256(email.lower().encode()).hexdigest()[:12], removido)
    return bool(removido)


def tratar_evento_ses(msg):
    tipo = msg.get("eventType") or msg.get("notificationType")
    if tipo == "Bounce":
        b = msg["bounce"]
        if b.get("bounceType") != "Permanent":
            return 0  # temporário (caixa cheia etc.): não remove
        return sum(remover(r["emailAddress"], "bounce") for r in b.get("bouncedRecipients", []))
    if tipo == "Complaint":
        return sum(remover(r["emailAddress"], "spam") for r in msg["complaint"].get("complainedRecipients", []))
    return 0


def sincronizar_supressao(dias):
    inicio = datetime.now(timezone.utc) - timedelta(days=dias)
    total, token = 0, None
    while True:
        args = {"StartDate": inicio, "PageSize": 100}
        if token:
            args["NextToken"] = token
        r = SES.list_suppressed_destinations(**args)
        for d in r.get("SuppressedDestinationSummaries", []):
            total += remover(d["EmailAddress"], "supressao-" + d["Reason"].lower())
        token = r.get("NextToken")
        if not token:
            return total


def handler(event, context):
    _CHAVES.clear()
    if "Records" in event:
        n = 0
        for rec in event["Records"]:
            n += tratar_evento_ses(json.loads(rec["Sns"]["Message"]))
        return {"removidos": n}
    # chamada agendada (ou manual com {"dias": N})
    n = sincronizar_supressao(int(event.get("dias", 3)) if isinstance(event, dict) else 3)
    log.info("sincronização da supressão: %d removidos", n)
    return {"removidos": n}
