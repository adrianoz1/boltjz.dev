#!/usr/bin/env bash
# Envia UMA cópia de um email da pasta emails/<nome> para um endereço, para revisar.
# Uso: ./enviar-teste.sh rauls voce@email.com "Assunto"
set -euo pipefail
cd "$(dirname "$0")"
export AWS_DEFAULT_REGION=us-east-1

PASTA="$1"; PARA="$2"; ASSUNTO="${3:-Teste}"
CANCELAR="mailto:noreply@boltjz.dev?subject=cancelar"

python3 - "$PASTA" "$PARA" "$ASSUNTO" "$CANCELAR" > .envio.json <<'PY'
import json, sys
pasta, para, assunto, cancelar = sys.argv[1:]
html = open(f"{pasta}/email.html", encoding="utf-8").read().replace("{{CANCELAR}}", cancelar)
txt = open(f"{pasta}/email.txt", encoding="utf-8").read().replace("{{CANCELAR}}", cancelar)
print(json.dumps({
  "FromEmailAddress": "Bolt <noreply@boltjz.dev>",
  "Destination": {"ToAddresses": [para]},
  "Content": {"Simple": {
    "Subject": {"Data": assunto, "Charset": "UTF-8"},
    "Body": {"Html": {"Data": html, "Charset": "UTF-8"}, "Text": {"Data": txt, "Charset": "UTF-8"}},
  }},
}, ensure_ascii=False))
PY

aws sesv2 send-email --cli-input-json file://.envio.json --query MessageId --output text
rm -f .envio.json
echo "Enviado para $PARA"
