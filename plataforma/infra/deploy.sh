#!/usr/bin/env bash
# Sobe a plataforma (app.boltjz.dev): certificado, backend e site.
# Uso: ./deploy.sh          (tudo)
#      ./deploy.sh site     (só recompila e publica o site)
set -euo pipefail
cd "$(dirname "$0")"
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1
STACK=boltjz-plataforma
DOMINIO=app.boltjz.dev
CONTA=$(aws sts get-caller-identity --query Account --output text)
saida() { aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

if [ "${1:-}" != "site" ]; then
  # 1) certificado HTTPS do app (validação por DNS na Cloudflare)
  CERT=$(aws acm list-certificates --query "CertificateSummaryList[?DomainName=='$DOMINIO'].CertificateArn | [0]" --output text)
  if [ "$CERT" = "None" ] || [ -z "$CERT" ]; then
    CERT=$(aws acm request-certificate --domain-name "$DOMINIO" --validation-method DNS --query CertificateArn --output text)
    sleep 8
  fi
  STATUS=$(aws acm describe-certificate --certificate-arn "$CERT" --query Certificate.Status --output text)
  if [ "$STATUS" != "ISSUED" ]; then
    aws acm describe-certificate --certificate-arn "$CERT" \
      --query 'Certificate.DomainValidationOptions[0].ResourceRecord.[Type,Name,Value]' --output text \
      | awk '{print "\n>> Crie na Cloudflare (DNS only): "$1"  "$2"  ->  "$3"\n"}'
    echo "Aguardando o certificado ser emitido (rode de novo se cair)..."
    aws acm wait certificate-validated --certificate-arn "$CERT"
  fi
  echo "→ Certificado ok"

  # 2) backend
  BUCKET="boltjz-hack-deploy-$CONTA"
  aws cloudformation package --template-file template.yaml --s3-bucket "$BUCKET" --s3-prefix plataforma \
    --output-template-file .packaged.yaml >/dev/null
  PRODUTOS=$(cat produtos-kiwify.json 2>/dev/null | tr -d '\n' || echo '{}')
  aws cloudformation deploy --template-file .packaged.yaml --stack-name "$STACK" --capabilities CAPABILITY_IAM \
    --no-fail-on-empty-changeset --parameter-overrides CertificateArn="$CERT" KiwifyProducts="$PRODUTOS"
  echo "→ Backend ok"
fi

# 3) site
cd ../web
cat > .env.production <<EOF
VITE_API_URL=$(saida ApiUrl)
VITE_USER_POOL_CLIENT_ID=$(saida UserPoolClientId)
VITE_REGION=us-east-1
EOF
npm ci --no-audit --no-fund --loglevel=error
npm run build
aws s3 sync dist/ "s3://$(saida SiteBucketName)/" --delete --exclude index.html \
  --cache-control "public,max-age=31536000,immutable"
aws s3 cp dist/index.html "s3://$(saida SiteBucketName)/index.html" --cache-control "no-cache"
aws cloudfront create-invalidation --distribution-id "$(saida DistributionId)" --paths "/index.html" "/" >/dev/null
echo "→ Site publicado"

cat <<EOF

==================== PRONTO ====================
Site:      https://$DOMINIO
CloudFront (CNAME na Cloudflare, DNS only):  $DOMINIO  ->  $(saida DistributionDomain)
Webhook da Kiwify:  $(saida WebhookUrl)
Token do webhook:   Secrets Manager -> $(saida KiwifyTokenSecretId)
================================================
EOF
