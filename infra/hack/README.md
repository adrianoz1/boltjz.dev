# boltjz.dev/hack - infraestrutura

Lista de interesse do curso de hacker ético. Sobe na AWS (us-east-1):

- DynamoDB `boltjz-hack-inscritos` (um registro por email)
- Lambda `boltjz-hack-inscrever` atrás de uma API HTTP (`POST /inscrever`): grava e manda a confirmação pelo SES de `noreply@boltjz.dev`
- SES recebendo `noreply@boltjz.dev` → S3 → Lambda `boltjz-hack-redirecionar-email` → `contato@a2dev.com.br`

## Deploy
    ./deploy.sh

## Ver inscritos
    ./inscritos.sh
