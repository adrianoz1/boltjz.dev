"""API da plataforma (app.boltjz.dev). Todas as rotas exigem login (autorizador JWT do Cognito).

GET    /me                    perfil, saldo, nível, produtos e conteúdos (?ref=CODIGO na primeira visita)
PATCH  /me                    atualiza o nome
GET    /me/extrato            últimos lançamentos de XP e Raios
GET    /mentoria              recursos da mentoria (só para quem tem o produto)
GET    /cursos/{curso}        aulas do curso + aulas concluídas
POST   /aulas/{curso}/{aula}/iniciar      marca o início (o servidor exige tempo mínimo até concluir)
POST   /aulas/{curso}/{aula}/concluir     conclui a aula (+XP, +Raios, bônus de curso e de indicação)
GET    /aulas/{curso}/{aula}/comentarios
POST   /aulas/{curso}/{aula}/comentarios                  {texto, pai?}
DELETE /aulas/{curso}/{aula}/comentarios/{id}
POST   /aulas/{curso}/{aula}/comentarios/{id}/raio        dá 1 ⚡ (custa 2, 1 queima)
POST   /aulas/{curso}/{aula}/comentarios/{id}/ajudou      autor da pergunta marca a resposta que ajudou
POST   /aulas/{curso}/{aula}/comentarios/{id}/fixar       fixa o próprio comentário no topo (30 ⚡ queimados)
GET    /loja                  itens e cupons
POST   /loja/{item}/resgatar
GET    /ranking               top por XP
GET    /economia              total emitido, queimado e circulando
"""
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.conditions import Attr, Key

import economia as eco
from economia import REGRAS, SaldoInsuficiente, _chave, _s, movimentar, nivel

log = logging.getLogger()
log.setLevel(logging.INFO)

TABELA = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
TN = os.environ["TABLE_NAME"]
AQUI = os.path.dirname(__file__)
with open(os.path.join(AQUI, "conteudo.json"), encoding="utf-8") as f:
    CONTEUDO = json.load(f)

DURACAO_DIAS = {"mentoria": 30}
ID_COM = re.compile(r"[0-9T:\-]+_[0-9a-f]{12}")
CODIGO = re.compile(r"[a-z0-9]{6,10}")


def resposta(status, corpo):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
            "body": json.dumps(corpo, ensure_ascii=False, default=lambda o: int(o) if hasattr(o, "to_integral") else str(o))}


def corpo(event):
    try:
        d = json.loads(event.get("body") or "{}")
        return d if isinstance(d, dict) else {}
    except json.JSONDecodeError:
        return {}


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
    except (ValueError, TypeError):
        return None


# ---------------- produtos ----------------
def acessos(email):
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


# ---------------- perfil ----------------
def _novo_codigo(sub):
    for _ in range(5):
        cod = secrets.token_hex(4)[:7]
        try:
            TABELA.put_item(Item={"PK": f"INDICA#{cod}", "SK": "INDICA", "sub": sub},
                            ConditionExpression="attribute_not_exists(PK)")
            return cod
        except TABELA.meta.client.exceptions.ConditionalCheckFailedException:
            continue
    return None


def perfil_item(u, ref=None):
    """Lê o perfil; cria na primeira visita (com bônus de boas-vindas e quem indicou)."""
    chave = {"PK": f"USER#{u['sub']}", "SK": "PERFIL"}
    item = TABELA.get_item(Key=chave).get("Item")
    if not item:
        item = {**chave, "email": u["email"], "nome": u["nome"] or u["email"].split("@")[0], "xp": 0, "raios": 0,
                "criadoEm": eco.agora_iso(), "GSI1PK": "RANKING", "GSI1SK": "0000000000"}
        if ref and CODIGO.fullmatch(ref):
            dono = TABELA.get_item(Key={"PK": f"INDICA#{ref}", "SK": "INDICA"}).get("Item")
            if dono and dono["sub"] != u["sub"]:
                item["indicadoPor"] = dono["sub"]
        try:
            TABELA.put_item(Item=item, ConditionExpression="attribute_not_exists(PK)")
        except TABELA.meta.client.exceptions.ConditionalCheckFailedException:
            item = TABELA.get_item(Key=chave)["Item"]
    mudou = False
    if not item.get("codigo"):
        cod = _novo_codigo(u["sub"])
        if cod:
            TABELA.update_item(Key=chave, UpdateExpression="SET codigo = :c", ExpressionAttributeValues={":c": cod})
            mudou = True
    if not item.get("boasVindas"):
        r = REGRAS["boas_vindas"]["raios"]
        movimentar(f"boas-vindas#{u['sub']}", [{"sub": u["sub"], "raios": r, "tipo": "boas-vindas",
                                                 "descricao": "Bem-vindo à plataforma do Bolt"}], emitidos=r)
        TABELA.update_item(Key=chave, UpdateExpression="SET boasVindas = :t", ExpressionAttributeValues={":t": True})
        mudou = True
    if mudou:
        item = TABELA.get_item(Key=chave)["Item"]
    return item


def perfil_publico(item):
    xp = int(item.get("xp", 0))
    return {"email": item["email"], "nome": item["nome"], "xp": xp, "raios": int(item.get("raios", 0)),
            "nivel": nivel(xp), "sequencia": int(item.get("sequencia", 0)), "codigo": item.get("codigo"),
            "cosmeticos": sorted(item.get("cosmeticos", set())), "criadoEm": item.get("criadoEm")}


def perfil(u):
    return perfil_publico(perfil_item(u))


def perfis(subs):
    """Lê vários perfis de uma vez (nome atual, nível e cosméticos dos autores)."""
    saida, subs = {}, list(dict.fromkeys(subs))
    for i in range(0, len(subs), 100):
        chaves = [{"PK": {"S": f"USER#{s}"}, "SK": {"S": "PERFIL"}} for s in subs[i:i + 100]]
        r = eco.DDB.batch_get_item(RequestItems={TN: {"Keys": chaves, "ProjectionExpression": "PK, nome, xp, cosmeticos"}})
        for it in r["Responses"].get(TN, []):
            saida[it["PK"]["S"][5:]] = {"nome": it.get("nome", {}).get("S", ""),
                                        "xp": int(it.get("xp", {}).get("N", "0")),
                                        "cosmeticos": it.get("cosmeticos", {}).get("SS", [])}
    return saida


# ---------------- cursos ----------------
def curso_cfg(curso):
    return CONTEUDO.get("cursos", {}).get(curso)


def aula_cfg(curso, aula):
    c = curso_cfg(curso)
    return next((a for a in c["aulas"] if a["id"] == aula), None) if c else None


def concluidas(sub, curso):
    r = TABELA.query(KeyConditionExpression=Key("PK").eq(f"USER#{sub}") & Key("SK").begins_with(f"PROG#{curso}#"))
    return [i["SK"].split("#", 2)[2] for i in r["Items"]]


def concluir_aula(u, curso, aula):
    a = aula_cfg(curso, aula)
    ini = TABELA.get_item(Key={"PK": f"USER#{u['sub']}", "SK": f"INICIO#{curso}#{aula}"}).get("Item")
    minimo = int(a.get("segundos", 60) * REGRAS["aula_minimo_assistido"])
    if not ini or time.time() - float(ini["inicio"]) < minimo:
        return resposta(400, {"erro": "Assista à aula antes de concluir."})
    perfil_item(u)
    ganhos = []
    r = REGRAS["aula"]
    ok = movimentar(f"aula#{curso}#{aula}#{u['sub']}",
                    [{"sub": u["sub"], "raios": r["raios"], "xp": r["xp"], "tipo": "aula",
                      "descricao": f"Concluiu: {a['titulo']}"}], emitidos=r["raios"],
                    extras=[{"Put": {"TableName": TN, "Item": {**_chave(f"USER#{u['sub']}", f"PROG#{curso}#{aula}"),
                                                                "em": _s(eco.agora_iso())}}}])
    if not ok:
        return resposta(200, {"ok": True, "jaConcluida": True, "ganhos": []})
    ganhos.append({"raios": r["raios"], "xp": r["xp"], "motivo": "aula concluída"})

    c = curso_cfg(curso)
    feitas = set(concluidas(u["sub"], curso)) | {aula}
    if all(x["id"] in feitas for x in c["aulas"]):
        rc = REGRAS["curso"]
        if movimentar(f"curso#{curso}#{u['sub']}", [{"sub": u["sub"], "raios": rc["raios"], "xp": rc["xp"],
                      "tipo": "curso", "descricao": f"Concluiu o curso: {c['titulo']}"}], emitidos=rc["raios"]):
            ganhos.append({"raios": rc["raios"], "xp": rc["xp"], "motivo": "curso concluído"})

    # indicação: paga quando a pessoa indicada conclui a primeira aula
    p = TABELA.get_item(Key={"PK": f"USER#{u['sub']}", "SK": "PERFIL"}).get("Item") or {}
    quem = p.get("indicadoPor")
    if quem and quem != u["sub"]:
        ri = REGRAS["indicacao"]
        mes = datetime.now(eco.BRT).strftime("%Y-%m")
        if not TABELA.get_item(Key={"PK": f"EVT#indica#{u['sub']}", "SK": "EVT"}).get("Item") \
                and eco.dentro_do_limite(quem, "IND", mes, ri["limite_mes"]):
            movimentar(f"indica#{u['sub']}", [{"sub": quem, "raios": ri["raios"], "xp": ri["xp"], "tipo": "indicacao",
                                               "descricao": f"Sua indicação {p.get('nome', '')} concluiu a primeira aula"}],
                       emitidos=ri["raios"])
            TABELA.update_item(Key={"PK": f"USER#{quem}", "SK": "PERFIL"}, UpdateExpression="ADD indicados :um",
                               ExpressionAttributeValues={":um": 1})

    seq = eco.registrar_atividade(u["sub"])
    if seq:
        ganhos.append({**seq, "xp": 0})
    return resposta(200, {"ok": True, "ganhos": ganhos, "perfil": perfil(u)})


# ---------------- comentários ----------------
MAX_TEXTO = 2000
LIMITE_HORA = 20


def limpar_texto(txt):
    txt = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e]", "", str(txt or "")).replace("\r\n", "\n")
    return re.sub(r"\n{3,}", "\n\n", txt).strip()[:MAX_TEXTO]


def publico(item, u, autores, meus_raios):
    removido = bool(item.get("removido"))
    cid = item["SK"][4:]
    a = autores.get(item.get("autorSub"), {})
    xp = a.get("xp", 0)
    fix = _data(item.get("fixadoAte"))
    return {"id": cid, "pai": item.get("pai"), "criadoEm": item["criadoEm"],
            "autor": {"nome": "" if removido else (a.get("nome") or item.get("autorNome", "")),
                      "equipe": bool(item.get("autorEquipe")), "nivel": nivel(xp)["nome"],
                      "cosmeticos": [] if removido else a.get("cosmeticos", [])},
            "texto": "" if removido else item["texto"], "removido": removido,
            "meu": item.get("autorSub") == u["sub"], "raios": int(item.get("raios", 0)),
            "deiRaio": cid in meus_raios, "ajudou": bool(item.get("ajudou")),
            "fixadoAte": fix.isoformat() if fix and fix > datetime.now(timezone.utc) else None}


def comentario(pk, cid):
    if not ID_COM.fullmatch(cid or ""):
        return None
    return TABELA.get_item(Key={"PK": pk, "SK": f"COM#{cid}"}).get("Item")


def listar_comentarios(u, pk):
    itens, kw = [], {"KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("COM#")}
    while len(itens) < 2000:
        r = TABELA.query(**kw)
        itens += r["Items"]
        if "LastEvaluatedKey" not in r:
            break
        kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]
    autores = perfis([i["autorSub"] for i in itens if i.get("autorSub")])
    # quais comentários eu já dei raio
    meus, ids = set(), [i["SK"][4:] for i in itens if int(i.get("raios", 0)) > 0]
    for k in range(0, len(ids), 100):
        chaves = [{"PK": {"S": f"EVT#raio#{c}#{u['sub']}"}, "SK": {"S": "EVT"}} for c in ids[k:k + 100]]
        r = eco.DDB.batch_get_item(RequestItems={TN: {"Keys": chaves, "ProjectionExpression": "PK"}})
        for it in r["Responses"].get(TN, []):
            meus.add(it["PK"]["S"].split("#")[2])
    return [publico(i, u, autores, meus) for i in itens]


def novo_comentario(event, u, pk):
    dados = corpo(event)
    texto = limpar_texto(dados.get("texto"))
    if len(texto) < 2:
        return resposta(400, {"erro": "Escreva alguma coisa antes de enviar."})
    pai, nivel_c, autor_pai = dados.get("pai"), 0, None
    if pai:
        p = comentario(pk, str(pai))
        if not p:
            return resposta(400, {"erro": "Comentário original não encontrado."})
        nivel_c, autor_pai = int(p.get("nivel", 0)) + 1, p.get("autorSub")
    hora = int(time.time() // 3600)
    if not eco.dentro_do_limite(u["sub"], "COM", str(hora), LIMITE_HORA):
        return resposta(429, {"erro": "Muitos comentários em pouco tempo. Tente de novo daqui a pouco."})

    eu = perfil_item(u)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    cid = f"{agora}_{secrets.token_hex(6)}"
    item = {"PK": pk, "SK": f"COM#{cid}", "texto": texto, "autorSub": u["sub"], "autorNome": eu["nome"],
            "autorEquipe": u["equipe"], "criadoEm": agora + "Z", "nivel": nivel_c, "raios": 0}
    if pai:
        item["pai"] = pai

    # XP: responder outra pessoa vale mais que comentar; limite diário
    tipo = "responder" if pai and autor_pai != u["sub"] else "comentar"
    regra, ganhos = REGRAS[tipo], []
    if eco.dentro_do_limite(u["sub"], "XP" + tipo, eco.hoje(), regra["limite_dia"]):
        item["xpGanho"] = regra["xp"]
    TABELA.put_item(Item=item)
    if item.get("xpGanho"):
        movimentar(f"com#{cid}", [{"sub": u["sub"], "xp": regra["xp"], "tipo": tipo,
                                   "descricao": "Respondeu alguém" if tipo == "responder" else "Comentou numa aula"}])
        ganhos.append({"xp": regra["xp"], "raios": 0, "motivo": "resposta" if tipo == "responder" else "comentário"})
    seq = eco.registrar_atividade(u["sub"])
    if seq:
        ganhos.append({**seq, "xp": 0})
    autores = {u["sub"]: {"nome": eu["nome"], "xp": int(eu.get("xp", 0)) + (item.get("xpGanho") or 0),
                          "cosmeticos": list(eu.get("cosmeticos", []))}}
    return resposta(201, {"comentario": publico(item, u, autores, set()), "ganhos": ganhos})


def remover_comentario(u, pk, cid):
    item = comentario(pk, cid)
    if not item:
        return resposta(404, {"erro": "Comentário não encontrado."})
    if item.get("autorSub") != u["sub"] and not u["equipe"]:
        return resposta(403, {"erro": "Você só pode remover os seus comentários."})
    if item.get("removido"):
        return resposta(200, {"ok": True})
    TABELA.update_item(Key={"PK": pk, "SK": f"COM#{cid}"},
                       UpdateExpression="SET removido = :t, texto = :v, removidoPor = :p",
                       ExpressionAttributeValues={":t": True, ":v": "", ":p": u["sub"]})
    # desfaz o que o comentário rendeu (XP sempre; raios até o saldo que a pessoa tem)
    autor = item["autorSub"]
    rd = REGRAS["dar_raio"]
    xp = int(item.get("xpGanho", 0)) + int(item.get("raios", 0)) * rd["xp_autor"] + (REGRAS["ajudou"]["xp"] if item.get("ajudou") else 0)
    raios = int(item.get("raios", 0)) * rd["autor"] + (REGRAS["ajudou"]["raios"] if item.get("ajudou") else 0)
    if xp or raios:
        saldo = int((TABELA.get_item(Key={"PK": f"USER#{autor}", "SK": "PERFIL"}).get("Item") or {}).get("raios", 0))
        tirar = min(raios, max(saldo, 0))
        try:
            movimentar(f"com-del#{cid}", [{"sub": autor, "xp": -xp, "raios": -tirar, "tipo": "estorno",
                                           "descricao": "Comentário removido"}], queimados=tirar)
        except SaldoInsuficiente:
            movimentar(f"com-del#{cid}", [{"sub": autor, "xp": -xp, "tipo": "estorno", "descricao": "Comentário removido"}])
    return resposta(200, {"ok": True})


def dar_raio(u, pk, cid):
    item = comentario(pk, cid)
    if not item or item.get("removido"):
        return resposta(404, {"erro": "Comentário não encontrado."})
    if item.get("autorSub") == u["sub"]:
        return resposta(400, {"erro": "Você não pode dar raio no próprio comentário."})
    eu = perfil_item(u)
    criado = _data(eu.get("criadoEm"))
    if criado and datetime.now(timezone.utc) - criado < timedelta(hours=REGRAS["conta_minima_horas"]):
        return resposta(403, {"erro": "Contas novas podem dar raios depois de 24 horas."})
    r = REGRAS["dar_raio"]
    try:
        ok = movimentar(f"raio#{cid}#{u['sub']}", [
            {"sub": u["sub"], "raios": -r["custo"], "tipo": "deu-raio", "descricao": "Deu um raio num comentário"},
            {"sub": item["autorSub"], "raios": r["autor"], "xp": r["xp_autor"], "tipo": "recebeu-raio",
             "descricao": f"{eu['nome']} deu um raio no seu comentário"},
        ], queimados=r["queima"], extras=[{"Update": {"TableName": TN, "Key": _chave(pk, f"COM#{cid}"),
                                                      "UpdateExpression": "ADD raios :um",
                                                      "ExpressionAttributeValues": {":um": _s(1)}}}])
    except SaldoInsuficiente:
        return resposta(402, {"erro": f"Você precisa de {r['custo']} ⚡ para dar um raio."})
    if not ok:
        return resposta(409, {"erro": "Você já deu raio neste comentário."})
    return resposta(200, {"ok": True, "raios": int(item.get("raios", 0)) + 1, "perfil": perfil(u)})


def marcar_ajudou(u, pk, cid):
    item = comentario(pk, cid)
    if not item or item.get("removido") or not item.get("pai"):
        return resposta(404, {"erro": "Resposta não encontrada."})
    pai = comentario(pk, item["pai"])
    if not pai or pai.get("autorSub") != u["sub"]:
        return resposta(403, {"erro": "Só quem fez a pergunta pode marcar a resposta que ajudou."})
    if item.get("autorSub") == u["sub"]:
        return resposta(400, {"erro": "Não dá para marcar a própria resposta."})
    if pai.get("ajudouId"):
        return resposta(409, {"erro": "Você já marcou uma resposta que ajudou nesta pergunta."})
    r = REGRAS["ajudou"]
    try:
        ok = movimentar(f"ajudou#{item['pai']}", [{"sub": item["autorSub"], "raios": r["raios"], "xp": r["xp"],
                        "tipo": "ajudou", "descricao": "Sua resposta ajudou alguém"}], emitidos=r["raios"], extras=[
            {"Update": {"TableName": TN, "Key": _chave(pk, f"COM#{item['pai']}"), "UpdateExpression": "SET ajudouId = :c",
                        "ConditionExpression": "attribute_not_exists(ajudouId)", "ExpressionAttributeValues": {":c": _s(cid)}}},
            {"Update": {"TableName": TN, "Key": _chave(pk, f"COM#{cid}"), "UpdateExpression": "SET ajudou = :t",
                        "ExpressionAttributeValues": {":t": _s(True)}}}])
    except SaldoInsuficiente:
        ok = False
    if not ok:
        return resposta(409, {"erro": "Você já marcou uma resposta que ajudou nesta pergunta."})
    return resposta(200, {"ok": True})


def fixar(u, pk, cid):
    item = comentario(pk, cid)
    if not item or item.get("removido"):
        return resposta(404, {"erro": "Comentário não encontrado."})
    if item.get("autorSub") != u["sub"] or item.get("pai"):
        return resposta(403, {"erro": "Você pode fixar só os seus comentários principais."})
    agora = datetime.now(timezone.utc)
    atual = _data(item.get("fixadoAte"))
    if atual and atual > agora:
        return resposta(409, {"erro": "Este comentário já está fixado."})
    r = REGRAS["fixar"]
    ate = (agora + timedelta(days=r["dias"])).isoformat(timespec="seconds")
    perfil_item(u)
    try:
        movimentar(f"fixar#{cid}#{int(agora.timestamp() // 60)}", [{"sub": u["sub"], "raios": -r["custo"], "tipo": "fixar",
                   "descricao": "Fixou um comentário no topo da aula"}], queimados=r["custo"], extras=[
            {"Update": {"TableName": TN, "Key": _chave(pk, f"COM#{cid}"), "UpdateExpression": "SET fixadoAte = :a",
                        "ExpressionAttributeValues": {":a": _s(ate)}}}])
    except SaldoInsuficiente:
        return resposta(402, {"erro": f"Você precisa de {r['custo']} ⚡ para fixar."})
    return resposta(200, {"ok": True, "fixadoAte": ate, "perfil": perfil(u)})


def rotas_aula(event, rota, u):
    pp = event.get("pathParameters") or {}
    curso, aula, cid = pp.get("curso", ""), pp.get("aula"), pp.get("id", "")

    if rota == "GET /cursos/{curso}":
        c = curso_cfg(curso)
        if not c:
            return resposta(404, {"erro": "Curso não encontrado."})
        return resposta(200, {"id": curso, **c, "concluidas": concluidas(u["sub"], curso),
                              "recompensas": {"aula": REGRAS["aula"], "curso": REGRAS["curso"]}})

    if not aula_cfg(curso, aula):
        return resposta(404, {"erro": "Aula não encontrada."})
    pk = f"AULA#{curso}#{aula}"

    if rota.endswith("/iniciar"):
        TABELA.update_item(Key={"PK": f"USER#{u['sub']}", "SK": f"INICIO#{curso}#{aula}"},
                           UpdateExpression="SET inicio = if_not_exists(inicio, :t)",
                           ExpressionAttributeValues={":t": str(time.time())})
        return resposta(200, {"ok": True})
    if rota.endswith("/concluir"):
        return concluir_aula(u, curso, aula)
    if rota == "GET /aulas/{curso}/{aula}/comentarios":
        return resposta(200, {"comentarios": listar_comentarios(u, pk), "equipe": u["equipe"],
                              "regras": {"darRaio": REGRAS["dar_raio"]["custo"], "fixar": REGRAS["fixar"]["custo"]}})
    if rota == "POST /aulas/{curso}/{aula}/comentarios":
        return novo_comentario(event, u, pk)
    if rota.startswith("DELETE "):
        return remover_comentario(u, pk, cid)
    if rota.endswith("/raio"):
        return dar_raio(u, pk, cid)
    if rota.endswith("/ajudou"):
        return marcar_ajudou(u, pk, cid)
    if rota.endswith("/fixar"):
        return fixar(u, pk, cid)
    return resposta(404, {"erro": "Rota não encontrada."})


# ---------------- loja ----------------
def loja_itens():
    return CONTEUDO.get("loja", [])


def cupons_livres(item_id):
    r = TABELA.query(KeyConditionExpression=Key("PK").eq(f"CUPOM#{item_id}"),
                     FilterExpression=Attr("status").eq("livre"), ProjectionExpression="SK")
    return [i["SK"] for i in r["Items"]]


def loja(u):
    eu = perfil_item(u)
    meus = set(eu.get("cosmeticos", set()))
    resgatados = TABELA.query(KeyConditionExpression=Key("PK").eq(f"USER#{u['sub']}") & Key("SK").begins_with("CUPOM#"))["Items"]
    cupons = {i["SK"][6:]: i["codigo"] for i in resgatados}
    itens = []
    for it in loja_itens():
        x = dict(it)
        if it["tipo"] == "visual":
            x["comprado"] = it["id"] in meus
        else:
            x["codigo"] = cupons.get(it["id"])
            x["disponivel"] = len(cupons_livres(it["id"])) if not x["codigo"] else 0
        itens.append(x)
    return resposta(200, {"itens": itens, "raios": int(eu.get("raios", 0))})


def resgatar(u, item_id):
    it = next((i for i in loja_itens() if i["id"] == item_id), None)
    if not it:
        return resposta(404, {"erro": "Item não encontrado."})
    perfil_item(u)
    preco = int(it["preco"])
    lanc = [{"sub": u["sub"], "raios": -preco, "tipo": "loja", "descricao": f"Resgatou: {it['titulo']}"}]
    try:
        if it["tipo"] == "visual":
            ok = movimentar(f"loja#{item_id}#{u['sub']}", [{**lanc[0], "cosmetico": item_id}], queimados=preco)
            if not ok:
                return resposta(409, {"erro": "Você já tem este item."})
            return resposta(200, {"ok": True, "perfil": perfil(u)})
        for codigo in cupons_livres(item_id)[:3]:
            try:
                ok = movimentar(f"loja#{item_id}#{u['sub']}", lanc, queimados=preco, extras=[
                    {"Update": {"TableName": TN, "Key": _chave(f"CUPOM#{item_id}", codigo),
                                "UpdateExpression": "SET #s = :u, dono = :sub, usadoEm = :t",
                                "ConditionExpression": "#s = :l", "ExpressionAttributeNames": {"#s": "status"},
                                "ExpressionAttributeValues": {":u": _s("usado"), ":l": _s("livre"),
                                                              ":sub": _s(u["sub"]), ":t": _s(eco.agora_iso())}}},
                    {"Put": {"TableName": TN, "Item": {**_chave(f"USER#{u['sub']}", f"CUPOM#{item_id}"),
                                                        "codigo": _s(codigo), "em": _s(eco.agora_iso())}}}])
            except SaldoInsuficiente:
                # pode ter sido saldo ou o cupom que outra pessoa pegou no mesmo instante
                saldo = int(TABELA.get_item(Key={"PK": f"USER#{u['sub']}", "SK": "PERFIL"})["Item"].get("raios", 0))
                if saldo < preco:
                    raise
                continue
            if not ok:
                return resposta(409, {"erro": "Você já resgatou este cupom."})
            return resposta(200, {"ok": True, "codigo": codigo, "perfil": perfil(u)})
        return resposta(409, {"erro": "Os cupons deste item acabaram. Volte em breve."})
    except SaldoInsuficiente:
        return resposta(402, {"erro": f"Você precisa de {preco} ⚡ para este item."})


# ---------------- ranking, economia, extrato ----------------
def ranking(u):
    r = TABELA.query(IndexName="GSI1", KeyConditionExpression=Key("GSI1PK").eq("RANKING"),
                     ScanIndexForward=False, Limit=50)
    lista = [{"nome": i.get("nome", ""), "xp": int(i.get("xp", 0)), "nivel": nivel(i.get("xp", 0))["nome"],
              "cosmeticos": sorted(i.get("cosmeticos", set())), "eu": i["PK"] == f"USER#{u['sub']}"}
             for i in r["Items"] if int(i.get("xp", 0)) > 0][:20]
    return resposta(200, {"ranking": lista})


def economia_total():
    t = TABELA.get_item(Key={"PK": "ECONOMIA", "SK": "TOTAL"}).get("Item") or {}
    e, q = int(t.get("emitidos", 0)), int(t.get("queimados", 0))
    return resposta(200, {"emitidos": e, "queimados": q, "circulando": e - q})


def extrato(u):
    r = TABELA.query(KeyConditionExpression=Key("PK").eq(f"USER#{u['sub']}") & Key("SK").begins_with("TX#"),
                     ScanIndexForward=False, Limit=40)
    return resposta(200, {"lancamentos": [{"tipo": i["tipo"], "raios": int(i["raios"]), "xp": int(i["xp"]),
                                           "descricao": i.get("descricao", ""), "criadoEm": i["criadoEm"]}
                                          for i in r["Items"]]})


def como_ganhar():
    R = REGRAS
    return {"aula": R["aula"], "curso": R["curso"], "comentar": R["comentar"], "responder": R["responder"],
            "darRaio": R["dar_raio"], "ajudou": R["ajudou"], "sequencia": R["sequencia"], "fixar": R["fixar"],
            "indicacao": R["indicacao"], "boasVindas": R["boas_vindas"], "niveis": [{"xp": x, "nome": n} for x, n in eco.NIVEIS]}


# ---------------- roteador ----------------
def handler(event, context):
    try:
        u = usuario(event)
    except (KeyError, PermissionError):
        return resposta(401, {"erro": "Faça login de novo."})
    rota = event.get("routeKey", "")

    if rota == "GET /me":
        ref = ((event.get("queryStringParameters") or {}).get("ref") or "").lower()[:12]
        item = perfil_item(u, ref)
        ativos, expirados = acessos(u["email"])
        oferta = CONTEUDO.get("oferta")
        if oferta and any(p["produto"] == oferta["produto"] for p in ativos):
            oferta = None
        elif oferta:
            oferta = {**oferta, "expirou": any(p["produto"] == oferta["produto"] for p in expirados)}
        return resposta(200, {"perfil": {**perfil_publico(item), "indicados": int(item.get("indicados", 0))},
                              "produtos": ativos, "oferta": oferta, "gratuitos": CONTEUDO.get("gratuitos", []),
                              "regras": como_ganhar()})

    if rota == "PATCH /me":
        nome = re.sub(r"\s+", " ", re.sub(r"[<>]", "", str(corpo(event).get("nome", "")))).strip()[:60]
        if len(nome) < 2:
            return resposta(400, {"erro": "Informe um nome com pelo menos 2 letras."})
        perfil_item(u)
        TABELA.update_item(Key={"PK": f"USER#{u['sub']}", "SK": "PERFIL"}, UpdateExpression="SET nome = :n",
                           ExpressionAttributeValues={":n": nome})
        return resposta(200, {"ok": True, "nome": nome})

    if rota == "GET /me/extrato":
        return extrato(u)

    if rota == "GET /mentoria":
        ativos, expirados = acessos(u["email"])
        m = next((p for p in ativos if p["produto"] == "mentoria"), None)
        if not m:
            if any(p["produto"] == "mentoria" for p in expirados):
                return resposta(403, {"erro": "Seu mês de mentoria terminou. Compre de novo para continuar."})
            return resposta(403, {"erro": "Esta área é para alunos da mentoria."})
        return resposta(200, {**CONTEUDO["mentoria"], "expiraEm": m["expiraEm"]})

    if rota.startswith(("GET /cursos/", "GET /aulas/", "POST /aulas/", "DELETE /aulas/")):
        return rotas_aula(event, rota, u)
    if rota == "GET /loja":
        return loja(u)
    if rota == "POST /loja/{item}/resgatar":
        return resgatar(u, (event.get("pathParameters") or {}).get("item", ""))
    if rota == "GET /ranking":
        return ranking(u)
    if rota == "GET /economia":
        return economia_total()
    return resposta(404, {"erro": "Rota não encontrada."})
