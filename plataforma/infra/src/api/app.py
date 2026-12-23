"""API da plataforma (app.boltjz.dev). Todas as rotas exigem login (autorizador JWT do Cognito).

GET   /me         perfil + produtos liberados
PATCH /me         atualiza o nome
GET   /mentoria   recursos da mentoria (só para quem tem o produto "mentoria")
"""
import json
import logging
import os
import re
import secrets
import time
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
    grupos = c.get("cognito:groups") or ""
    if isinstance(grupos, str):
        grupos = [g for g in re.split(r"[\[\],\s]+", grupos) if g]
    return {"sub": c["sub"], "email": str(c.get("email", "")).lower(), "nome": c.get("name", ""),
            "equipe": "equipe" in grupos}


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

    if rota.startswith(("GET /cursos/", "GET /aulas/", "POST /aulas/", "DELETE /aulas/")):
        return cursos_e_comentarios(event, rota, u)

    return resposta(404, {"erro": "Rota não encontrada."})


# ---------------- cursos e comentários ----------------
MAX_TEXTO = 2000
LIMITE_HORA = 20  # comentários por pessoa por hora


def aula_valida(curso, aula=None):
    c = CONTEUDO.get("cursos", {}).get(curso)
    if not c:
        return None
    if aula is None:
        return c
    return c if any(a["id"] == aula for a in c["aulas"]) else None


def limpar_texto(txt):
    txt = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e]", "", str(txt or "")).replace("\r\n", "\n")
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt[:MAX_TEXTO]


def publico(item, u):
    removido = bool(item.get("removido"))
    return {"id": item["SK"][4:], "pai": item.get("pai"), "criadoEm": item["criadoEm"],
            "autor": {"nome": "" if removido else item.get("autorNome", ""), "equipe": bool(item.get("autorEquipe"))},
            "texto": "" if removido else item["texto"], "removido": removido,
            "meu": item.get("autorSub") == u["sub"]}


def cursos_e_comentarios(event, rota, u):
    pp = event.get("pathParameters") or {}
    curso, aula = pp.get("curso", ""), pp.get("aula")

    if rota == "GET /cursos/{curso}":
        c = aula_valida(curso)
        return resposta(200, {"id": curso, **c}) if c else resposta(404, {"erro": "Curso não encontrado."})

    if not aula_valida(curso, aula):
        return resposta(404, {"erro": "Aula não encontrada."})
    pk = f"AULA#{curso}#{aula}"

    if rota == "GET /aulas/{curso}/{aula}/comentarios":
        itens, kw = [], {"KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("COM#")}
        while len(itens) < 2000:
            r = TABELA.query(**kw)
            itens += r["Items"]
            if "LastEvaluatedKey" not in r:
                break
            kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
        return resposta(200, {"comentarios": [publico(i, u) for i in itens], "equipe": u["equipe"]})

    if rota == "POST /aulas/{curso}/{aula}/comentarios":
        try:
            dados = json.loads(event.get("body") or "{}")
        except json.JSONDecodeError:
            dados = {}
        texto = limpar_texto(dados.get("texto"))
        if len(texto) < 2:
            return resposta(400, {"erro": "Escreva alguma coisa antes de enviar."})
        pai = dados.get("pai")
        nivel = 0
        if pai:
            if not re.fullmatch(r"[0-9T:\-]+_[0-9a-f]{12}", str(pai)):
                return resposta(400, {"erro": "Comentário original não encontrado."})
            p = TABELA.get_item(Key={"PK": pk, "SK": f"COM#{pai}"}).get("Item")
            if not p:
                return resposta(400, {"erro": "Comentário original não encontrado."})
            nivel = int(p.get("nivel", 0)) + 1

        # limite por hora (contador que expira sozinho)
        hora = int(time.time() // 3600)
        try:
            TABELA.update_item(Key={"PK": f"LIMITE#COM#{u['sub']}", "SK": str(hora)},
                               UpdateExpression="ADD n :um SET expira = :e",
                               ConditionExpression="attribute_not_exists(n) OR n < :max",
                               ExpressionAttributeValues={":um": 1, ":max": LIMITE_HORA, ":e": (hora + 2) * 3600})
        except TABELA.meta.client.exceptions.ConditionalCheckFailedException:
            return resposta(429, {"erro": "Muitos comentários em pouco tempo. Tente de novo daqui a pouco."})

        eu = perfil(u)
        agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        cid = f"{agora}_{secrets.token_hex(6)}"
        item = {"PK": pk, "SK": f"COM#{cid}", "texto": texto, "autorSub": u["sub"], "autorNome": eu["nome"],
                "autorEquipe": u["equipe"], "criadoEm": agora + "Z", "nivel": nivel}
        if pai:
            item["pai"] = pai
        TABELA.put_item(Item=item)
        return resposta(201, {"comentario": publico(item, u)})

    if rota == "DELETE /aulas/{curso}/{aula}/comentarios/{id}":
        cid = pp.get("id", "")
        if not re.fullmatch(r"[0-9T:\-]+_[0-9a-f]{12}", cid):
            return resposta(404, {"erro": "Comentário não encontrado."})
        item = TABELA.get_item(Key={"PK": pk, "SK": f"COM#{cid}"}).get("Item")
        if not item:
            return resposta(404, {"erro": "Comentário não encontrado."})
        if item.get("autorSub") != u["sub"] and not u["equipe"]:
            return resposta(403, {"erro": "Você só pode remover os seus comentários."})
        # mantém o item (as respostas continuam no lugar), mas apaga o conteúdo
        TABELA.update_item(Key={"PK": pk, "SK": f"COM#{cid}"},
                           UpdateExpression="SET removido = :t, texto = :v, removidoPor = :p",
                           ExpressionAttributeValues={":t": True, ":v": "", ":p": u["sub"]})
        return resposta(200, {"ok": True})

    return resposta(404, {"erro": "Rota não encontrada."})
