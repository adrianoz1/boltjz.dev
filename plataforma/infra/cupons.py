"""Carrega cupons de uso único para a loja de Raios (crie os códigos antes na Kiwify).

Uso: python3 cupons.py cupom-mentoria-10 CODIGO1 CODIGO2 ...
     python3 cupons.py cupom-mentoria-10 --listar
"""
import sys
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Key

item = sys.argv[1]
tabela = boto3.resource("dynamodb", region_name="us-east-1").Table("boltjz-plataforma")

if "--listar" in sys.argv:
    for c in tabela.query(KeyConditionExpression=Key("PK").eq(f"CUPOM#{item}"))["Items"]:
        print(c["SK"], c["status"], c.get("usadoEm", ""))
    sys.exit()

for codigo in sys.argv[2:]:
    try:
        tabela.put_item(Item={"PK": f"CUPOM#{item}", "SK": codigo.strip().upper(), "status": "livre",
                              "criadoEm": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                        ConditionExpression="attribute_not_exists(PK)")
        print("adicionado:", codigo)
    except tabela.meta.client.exceptions.ConditionalCheckFailedException:
        print("já existia:", codigo)
