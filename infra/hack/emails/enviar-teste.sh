#!/usr/bin/env bash
# Envia UMA cópia de um email da pasta emails/<nome> para um endereço, para revisar.
# Uso: ./enviar-teste.sh rauls voce@email.com "Assunto"
set -euo pipefail
cd "$(dirname "$0")"
export AWS_DEFAULT_REGION=us-east-1

PASTA="$1"; PARA="$2"; ASSUNTO="${3:-Teste}"
saida() { aws cloudformation describe-stacks --stack-name boltjz-hack \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
URL_CANCELAR=$(saida UnsubscribeUrl)
CHAVE=$(aws secretsmanager get-secret-value --secret-id "$(saida UnsubscribeSecretId)" --query SecretString --output text)

python3 montar_email.py "$PASTA" "$PARA" "$ASSUNTO" "$CHAVE" "$URL_CANCELAR" > .envio.json
aws sesv2 send-email --cli-input-json file://.envio.json --query MessageId --output text
rm -f .envio.json
echo "Enviado para $PARA"
