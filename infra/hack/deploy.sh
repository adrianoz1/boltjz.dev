#!/usr/bin/env bash
# Sobe toda a infra do boltjz.dev/hack na conta AWS configurada no AWS CLI.
# Uso: ./deploy.sh            (usa o perfil padrão)
#      AWS_PROFILE=meu ./deploy.sh
set -euo pipefail
cd "$(dirname "$0")"

export AWS_REGION=us-east-1        # SES com recebimento de email
export AWS_DEFAULT_REGION=us-east-1
STACK=boltjz-hack

command -v aws >/dev/null || { echo "Instale o AWS CLI: brew install awscli"; exit 1; }
CONTA=$(aws sts get-caller-identity --query Account --output text)
echo "→ Conta AWS: $CONTA (região $AWS_REGION)"

BUCKET="boltjz-hack-deploy-$CONTA"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "→ Criando bucket de deploy $BUCKET"
  aws s3api create-bucket --bucket "$BUCKET" >/dev/null
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
fi

echo "→ Empacotando as Lambdas"
aws cloudformation package --template-file template.yaml --s3-bucket "$BUCKET" \
  --output-template-file .packaged.yaml >/dev/null

echo "→ Subindo a stack $STACK (leva 1-3 min)"
aws cloudformation deploy --template-file .packaged.yaml --stack-name "$STACK" \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset

saida() { aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

# Só pode haver um conjunto de regras de recebimento ativo por região.
ATIVO=$(aws ses describe-active-receipt-rule-set --query Metadata.Name --output text 2>/dev/null || echo None)
NOSSO=$(saida ReceiptRuleSetName)
if [ "$ATIVO" = "None" ] || [ -z "$ATIVO" ]; then
  aws ses set-active-receipt-rule-set --rule-set-name "$NOSSO"
  echo "→ Regra de recebimento '$NOSSO' ativada"
elif [ "$ATIVO" != "$NOSSO" ]; then
  echo "!! Já existe outro conjunto de regras ativo ('$ATIVO'). Não troquei para não quebrar nada."
  echo "   Ative '$NOSSO' no console do SES se puder substituir."
fi

API=$(saida ApiUrl)
echo "$API" > .api-url

cat <<EOF

==================== PRONTO ====================
URL da API (vai na página):  $API

Registros DNS para criar na Cloudflare (todos "DNS only", nuvem cinza):

  CNAME  $(saida Dkim1Name)  ->  $(saida Dkim1Value)
  CNAME  $(saida Dkim2Name)  ->  $(saida Dkim2Value)
  CNAME  $(saida Dkim3Name)  ->  $(saida Dkim3Value)
  MX     boltjz.dev           ->  inbound-smtp.us-east-1.amazonaws.com   (prioridade 10)
  MX     mail.boltjz.dev      ->  feedback-smtp.us-east-1.amazonses.com  (prioridade 10)
  TXT    mail.boltjz.dev      ->  "v=spf1 include:amazonses.com ~all"
  TXT    _dmarc.boltjz.dev    ->  "v=DMARC1; p=none;"

Confira o email de verificação da AWS em $(aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Parameters[?ParameterKey=='ForwardTo'].ParameterValue" --output text) e clique no link.
================================================
EOF
