"""Redireciona emails recebidos em noreply@boltjz.dev para o email pessoal.

O SES recebe a mensagem, salva o original no S3 e chama esta Lambda.
Ela reenvia a mensagem a partir de noreply@boltjz.dev (o SES só envia de
endereços verificados), com Reply-To apontando para quem escreveu.
"""
import os
import logging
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
        log.info("redirecionado %s de %s", mail["messageId"], remetente_email)
