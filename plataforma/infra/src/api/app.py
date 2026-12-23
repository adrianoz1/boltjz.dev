"""API da plataforma (app.boltjz.dev). Todas as rotas exigem login (autorizador JWT do Cognito).

GET   /me         perfil + produtos liberados
PATCH /me         atualiza o nome
GET   /mentoria   recursos da mentoria (só para quem tem o produto "mentoria")
"""
import json
import logging
import os
import re
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Key

log = logging.getLogger()
log.setLevel(logging.INFO)

TABELA = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
AQUI = os.path.dirname(__file__)
with open(os.path.join(AQUI, "conteudo.json"), encoding="utf-8") as f:
    CONTEUDO = json.load(f)


def resposta(status, corpo):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
            "body": json.dumps(corpo, ensure_ascii=False, default=str)}


def usuario(event):
    c = event["requestContext"]["authorizer"]["jwt"]["claims"]
    if c.get("token_use") not in (None, "id"):
        raise PermissionError("use o id token")
    return {"sub": c["sub"], "email": str(c.get("email", "")).lower(), "nome": c.get("name", "")}


def produtos_ativos(email):
    r = TABELA.query(KeyConditionExpression=Key("PK").eq(f"EMAIL#{email}") & Key("SK").begins_with("ACESSO#"))
    return [{"produto": i["produto"], "nome": i.get("produtoNome", i["produto"]), "liberadoEm": i.get("liberadoEm")}
            for i in r["Items"] if i.get("status") == "ativo"]


def perfil(u):
    """Lê o perfil; cria na primeira visita."""
    chave = {"PK": f"USER#{u['sub']}", "SK": "PERFIL"}
    item = TABELA.get_item(Key=chave).get("Item")
    if not item:
        item = {**chave, "email": u["email"], "nome": u["nome"] or u["email"].split("@")[0], "pontos": 0,
                "criadoEm": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "GSI1PK": "RANKING", "GSI1SK": "0000000000"}
        TABELA.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
    return {"email": item["email"], "nome": item["nome"], "pontos": int(item.get("pontos", 0)), "criadoEm": item.get("criadoEm")}


def handler(event, context):
    try:
        u = usuario(event)
    except (KeyError, PermissionError):
        return resposta(401, {"erro": "Faça login de novo."})
    rota = event.get("routeKey", "")

    if rota == "GET /me":
        return resposta(200, {"perfil": perfil(u), "produtos": produtos_ativos(u["email"]),
                              "gratuitos": CONTEUDO.get("gratuitos", [])})

    if rota == "PATCH /me":
        try:
            dados = json.loads(event.get("body") or "{}")
        except json.JSONDecodeError:
            dados = {}
        nome = re.sub(r"\s+", " ", re.sub(r"[<>]", "", str(dados.get("nome", "")))).strip()[:60]
        if len(nome) < 2:
            return resposta(400, {"erro": "Informe um nome com pelo menos 2 letras."})
        perfil(u)
        TABELA.update_item(Key={"PK": f"USER#{u['sub']}", "SK": "PERFIL"}, UpdateExpression="SET nome = :n",
                           ExpressionAttributeValues={":n": nome})
        return resposta(200, {"ok": True, "nome": nome})

    if rota == "GET /mentoria":
        if not any(p["produto"] == "mentoria" for p in produtos_ativos(u["email"])):
            return resposta(403, {"erro": "Esta área é para alunos da mentoria."})
        return resposta(200, CONTEUDO["mentoria"])

    return resposta(404, {"erro": "Rota não encontrada."})
