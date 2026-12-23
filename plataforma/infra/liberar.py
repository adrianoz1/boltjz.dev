"""Libera (ou revoga) um produto na mão, para vendas feitas antes do webhook existir.
Cria a conta se ainda não existir; o Cognito manda o convite com senha temporária.

Uso: python3 liberar.py email@aluno.com mentoria "Nome do Aluno" [--desde 2026-12-22]
     (--desde: data da compra; a mentoria vale 30 dias a partir dela. Sem ele, conta de hoje.)
     python3 liberar.py email@aluno.com mentoria --revogar
"""
import sys
from datetime import datetime, timedelta, timezone

import boto3

REGIAO = "us-east-1"
NOMES = {"mentoria": "Mentoria 1:1"}

email, produto = sys.argv[1].strip().lower(), sys.argv[2]
revogar = "--revogar" in sys.argv
args = sys.argv[3:]
desde = None
if "--desde" in args:
    i = args.index("--desde")
    desde = datetime.fromisoformat(args[i + 1]).replace(hour=12, tzinfo=timezone.utc)
    del args[i:i + 2]
nome = next((a for a in args if not a.startswith("--")), "")
DURACAO_DIAS = {"mentoria": 30}

cf = boto3.client("cloudformation", region_name=REGIAO)
outs = {o["OutputKey"]: o["OutputValue"] for o in cf.describe_stacks(StackName="boltjz-plataforma")["Stacks"][0]["Outputs"]}
tabela = boto3.resource("dynamodb", region_name=REGIAO).Table("boltjz-plataforma")
cognito = boto3.client("cognito-idp", region_name=REGIAO)
agora = datetime.now(timezone.utc).isoformat(timespec="seconds")

if revogar:
    tabela.update_item(Key={"PK": f"EMAIL#{email}", "SK": f"ACESSO#{produto}"},
                       UpdateExpression="SET #s = :r, revogadoEm = :a", ExpressionAttributeNames={"#s": "status"},
                       ExpressionAttributeValues={":r": "revogado", ":a": agora})
    print(f"Acesso a {produto} revogado para {email}")
    sys.exit()

tabela.put_item(Item={"PK": f"EMAIL#{email}", "SK": f"ACESSO#{produto}", "produto": produto,
                      "produtoNome": NOMES.get(produto, produto), "status": "ativo", "origem": "manual",
                      "liberadoEm": (desde.isoformat(timespec="seconds") if desde else agora),
                      **({"expiraEm": ((desde or datetime.now(timezone.utc)) + timedelta(days=DURACAO_DIAS[produto])).isoformat(timespec="seconds")}
                         if produto in DURACAO_DIAS else {})})
try:
    cognito.admin_get_user(UserPoolId=outs["UserPoolId"], Username=email)
    print(f"Acesso a {produto} liberado para {email} (conta já existia)")
except cognito.exceptions.UserNotFoundException:
    attrs = [{"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"}]
    if nome:
        attrs.append({"Name": "name", "Value": nome[:60]})
    cognito.admin_create_user(UserPoolId=outs["UserPoolId"], Username=email, UserAttributes=attrs,
                              DesiredDeliveryMediums=["EMAIL"])
    print(f"Acesso a {produto} liberado para {email}; conta criada e convite enviado por email")
