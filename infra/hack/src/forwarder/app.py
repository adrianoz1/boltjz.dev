"""Redireciona emails recebidos em noreply@boltjz.dev para o email pessoal.

O SES recebe a mensagem, salva o original no S3 e chama esta Lambda.
Ela reenvia a mensagem a partir de noreply@boltjz.dev (o SES só envia de
endereços verificados), com Reply-To apontando para quem escreveu.
"""
import os
import logging
from datetime import datetime, timezone
from email import message_from_bytes, policy
from email.utils import parseaddr, formataddr

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)

S3 = boto3.client("s3")
SES = boto3.client("sesv2")
BUCKET = os.environ["MAIL_BUCKET"]
PREFIX = os.environ.get("MAIL_PREFIX", "inbound/")
FORWARD_TO = os.environ["FORWARD_TO"]
FROM_ADDRESS = os.environ.get("FROM_ADDRESS", "noreply@boltjz.dev")
LIMITES = os.environ.get("LIMITS_TABLE")
POR_HORA = int(os.environ.get("MAX_FORWARDS_HOUR", "60"))
DDB = boto3.client("dynamodb")


def acima_do_limite():
    """Teto de redirecionamentos por hora: ninguém consegue inundar a caixa pessoal
    (nem gastar SES) mandando milhares de emails para o noreply. O excedente fica no S3."""
    if not LIMITES:
        return False
    agora = datetime.now(timezone.utc)
    r = DDB.update_item(
        TableName=LIMITES, Key={"k": {"S": "forward#" + agora.strftime("%Y%m%d%H")}},
        UpdateExpression="ADD n :um SET expira = if_not_exists(expira, :e)",
        ExpressionAttributeValues={":um": {"N": "1"}, ":e": {"N": str(int(agora.timestamp()) + 7200)}},
        ReturnValues="UPDATED_NEW")
    return int(r["Attributes"]["n"]["N"]) > POR_HORA

# cabeçalhos que não podem ir adiante (assinatura e remetente originais)
REMOVER = ["DKIM-Signature", "Return-Path", "Sender", "Message-ID", "Reply-To",
           "From", "To", "Cc", "Bcc", "ARC-Seal", "ARC-Message-Signature",
           "ARC-Authentication-Results", "Authentication-Results"]


def handler(event, context):
    for record in event.get("Records", []):
        mail = record["ses"]["mail"]
        receipt = record["ses"]["receipt"]
        if receipt.get("spamVerdict", {}).get("status") == "FAIL" or \
           receipt.get("virusVerdict", {}).get("status") == "FAIL":
            log.info("descartado por spam/vírus: %s", mail["messageId"])
            continue
        if acima_do_limite():
            log.warning("limite de redirecionamentos por hora; mantido no S3: %s", mail["messageId"])
            continue

        raw = S3.get_object(Bucket=BUCKET, Key=PREFIX + mail["messageId"])["Body"].read()
        msg = message_from_bytes(raw, policy=policy.SMTP)

        remetente_nome, remetente_email = parseaddr(msg.get("From", ""))
        para_original = msg.get("To", "")
        assunto = msg.get("Subject", "(sem assunto)")

        for h in REMOVER:
            del msg[h]

        nome = f"{remetente_nome or remetente_email} via boltjz.dev"
        msg["From"] = formataddr((nome, FROM_ADDRESS))
        msg["To"] = FORWARD_TO
        if remetente_email:
            msg["Reply-To"] = remetente_email
        msg["X-Original-To"] = para_original
        if "Subject" not in msg:
            msg["Subject"] = assunto

        SES.send_email(
            FromEmailAddress=FROM_ADDRESS,
            Destination={"ToAddresses": [FORWARD_TO]},
            Content={"Raw": {"Data": msg.as_bytes()}},
        )
        log.info("redirecionado %s", mail["messageId"])
