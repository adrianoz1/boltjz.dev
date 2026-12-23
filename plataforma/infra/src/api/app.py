"""API da plataforma (app.boltjz.dev). Todas as rotas exigem login (autorizador JWT do Cognito).

GET   /me         perfil + produtos liberados
PATCH /me         atualiza o nome
GET   /mentoria   recursos da mentoria (só para quem tem o produto "mentoria")
"""
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.conditions import Key

log = logging.getLogger()
log.setLevel(logging.INFO)

TABELA = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
AQUI = os.path.dirname(__file__)
with open(os.path.join(AQUI, "conteudo.json"), encoding="utf-8") as f:
    CONTEUDO = json.load(f)

# produtos com prazo: dias de acesso contados a partir da compra
DURACAO_DIAS = {"mentoria": 30}


def resposta(status, corpo):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
            "body": json.dumps(corpo, ensure_ascii=False, default=str)}


def usuario(event):
    c = event["requestContext"]["authorizer"]["jwt"]["claims"]
    if c.get("token_use") not in (None, "id"):
        raise PermissionError("use o id token")
    return {"sub": c["sub"], "email": str(c.get("email", "")).lower(), "nome": c.get("name", "")}


def _data(txt):
    try:
        d = datetime.fromisoformat(str(txt).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def acessos(email):
    """Devolve (ativos, expirados). Mentoria vale DURACAO_DIAS a partir da compra (ou até expiraEm)."""
    r = TABELA.query(KeyConditionExpression=Key("PK").eq(f"EMAIL#{email}") & Key("SK").begins_with("ACESSO#"))
    agora = datetime.now(timezone.utc)
    ativos, expirados = [], []
    for i in r["Items"]:
        if i.get("status") != "ativo":
            continue
        expira = _data(i.get("expiraEm")) if i.get("expiraEm") else None
        dias = DURACAO_DIAS.get(i["produto"])
        if not expira and dias and _data(i.get("liberadoEm")):
            expira = _data(i["liberadoEm"]) + timedelta(days=dias)
        p = {"produto": i["produto"], "nome": i.get("produtoNome", i["produto"]), "liberadoEm": i.get("liberadoEm"),
             "expiraEm": expira.isoformat(timespec="seconds") if expira else None}
        (expirados if expira and expira <= agora else ativos).append(p)
    return ativos, expirados


def produtos_ativos(email):
    return acessos(email)[0]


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
        ativos, expirados = acessos(u["email"])
        oferta = CONTEUDO.get("oferta")
        if oferta and any(p["produto"] == oferta["produto"] for p in ativos):
            oferta = None  # já é aluno: não mostra a venda
        elif oferta:
            oferta = {**oferta, "expirou": any(p["produto"] == oferta["produto"] for p in expirados)}
        return resposta(200, {"perfil": perfil(u), "produtos": ativos, "oferta": oferta,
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
        ativos, expirados = acessos(u["email"])
        m = next((p for p in ativos if p["produto"] == "mentoria"), None)
        if not m:
            if any(p["produto"] == "mentoria" for p in expirados):
                return resposta(403, {"erro": "Seu mês de mentoria terminou. Compre de novo para continuar."})
            return resposta(403, {"erro": "Esta área é para alunos da mentoria."})
        return resposta(200, {**CONTEUDO["mentoria"], "expiraEm": m["expiraEm"]})

    return resposta(404, {"erro": "Rota não encontrada."})
