"""Economia do Bolt: XP (carreira, nunca é gasto) e Raios ⚡ ($RAIO, moeda que circula e queima).

Toda movimentação passa por `movimentar`, que numa única transação do DynamoDB:
  - grava uma chave de idempotência (o mesmo evento nunca paga duas vezes);
  - atualiza o saldo de cada pessoa envolvida (débito só se houver saldo);
  - registra o lançamento no extrato de cada um (livro-caixa);
  - atualiza o total emitido e queimado da economia.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.types import TypeSerializer

TABELA_NOME = os.environ["TABLE_NAME"]
DDB = boto3.client("dynamodb")
TABELA = boto3.resource("dynamodb").Table(TABELA_NOME)
_ser = TypeSerializer()

BRT = timezone(timedelta(hours=-3))

# ---------------- regras (ajuste os números aqui) ----------------
REGRAS = {
    "boas_vindas": {"raios": 20},
    "aula": {"raios": 10, "xp": 50},
    "curso": {"raios": 50, "xp": 200},
    "comentar": {"xp": 5, "limite_dia": 5},
    "responder": {"xp": 10, "limite_dia": 5},
    "dar_raio": {"custo": 2, "autor": 1, "queima": 1, "xp_autor": 15},
    "ajudou": {"raios": 20, "xp": 30},
    "sequencia": {"dias": 7, "raios": 15},
    "fixar": {"custo": 30, "dias": 7},
    "indicacao": {"raios": 50, "xp": 20, "limite_mes": 20},
    "conta_minima_horas": 24,
    "aula_minimo_assistido": 0.5,  # servidor exige ao menos 50% da duração entre começar e concluir
}

NIVEIS = [(0, "Estagiário"), (200, "Júnior"), (600, "Pleno"), (1500, "Sênior"), (3500, "Staff"), (7000, "Principal")]


def nivel(xp):
    xp = int(xp or 0)
    atual, prox = NIVEIS[0], None
    for i, (minimo, nome) in enumerate(NIVEIS):
        if xp >= minimo:
            atual = (minimo, nome)
            prox = NIVEIS[i + 1] if i + 1 < len(NIVEIS) else None
    return {"nome": atual[1], "minimo": atual[0], "proximo": ({"nome": prox[1], "xp": prox[0]} if prox else None)}


class SaldoInsuficiente(Exception):
    pass


def agora_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _s(v):
    return _ser.serialize(v)


def _chave(pk, sk):
    return {"PK": _s(pk), "SK": _s(sk)}


def movimentar(chave, lancamentos, emitidos=0, queimados=0, extras=None):
    """lancamentos: lista de dicts {sub, raios, xp, tipo, descricao}.
    Devolve True se aplicou, False se o evento já tinha sido pago. Levanta SaldoInsuficiente."""
    ts = agora_iso()
    ops = []
    if chave:
        ops.append({"Put": {"TableName": TABELA_NOME,
                            "Item": {**_chave(f"EVT#{chave}", "EVT"), "criadoEm": _s(ts)},
                            "ConditionExpression": "attribute_not_exists(PK)"}})
    for l in lancamentos:
        raios, xp = int(l.get("raios", 0)), int(l.get("xp", 0))
        valores = {":r": _s(raios), ":x": _s(xp)}
        cond = "attribute_exists(PK)"
        if raios < 0:
            cond += " AND raios >= :min"
            valores[":min"] = _s(-raios)
        expr = "ADD raios :r, xp :x"
        if l.get("cosmetico"):
            expr += ", cosmeticos :c"
            valores[":c"] = {"SS": [l["cosmetico"]]}
        ops.append({"Update": {"TableName": TABELA_NOME, "Key": _chave(f"USER#{l['sub']}", "PERFIL"),
                               "UpdateExpression": expr,
                               "ConditionExpression": cond, "ExpressionAttributeValues": valores}})
        ops.append({"Put": {"TableName": TABELA_NOME, "Item": {
            **_chave(f"USER#{l['sub']}", f"TX#{ts}#{secrets.token_hex(4)}"),
            "tipo": _s(l["tipo"]), "raios": _s(raios), "xp": _s(xp),
            "descricao": _s(l.get("descricao", "")), "criadoEm": _s(ts)}}})
    if emitidos or queimados:
        ops.append({"Update": {"TableName": TABELA_NOME, "Key": _chave("ECONOMIA", "TOTAL"),
                               "UpdateExpression": "ADD emitidos :e, queimados :q",
                               "ExpressionAttributeValues": {":e": _s(int(emitidos)), ":q": _s(int(queimados))}}})
    ops += extras or []
    try:
        DDB.transact_write_items(TransactItems=ops)
    except DDB.exceptions.TransactionCanceledException as e:
        motivos = [r.get("Code") for r in e.response.get("CancellationReasons", [])]
        if chave and motivos and motivos[0] == "ConditionalCheckFailed":
            return False
        if "ConditionalCheckFailed" in motivos:
            raise SaldoInsuficiente()
        raise
    for sub in {l["sub"] for l in lancamentos if int(l.get("xp", 0))}:
        atualizar_ranking(sub)
    return True


def atualizar_ranking(sub):
    p = TABELA.get_item(Key={"PK": f"USER#{sub}", "SK": "PERFIL"}).get("Item") or {}
    xp = max(0, int(p.get("xp", 0)))
    TABELA.update_item(Key={"PK": f"USER#{sub}", "SK": "PERFIL"},
                       UpdateExpression="SET GSI1PK = :r, GSI1SK = :s",
                       ExpressionAttributeValues={":r": "RANKING", ":s": f"{xp:010d}"})


def dentro_do_limite(sub, tipo, periodo, maximo):
    """Contador que expira sozinho. True se ainda cabe (e já conta)."""
    try:
        TABELA.update_item(Key={"PK": f"LIMITE#{tipo}#{sub}", "SK": periodo},
                           UpdateExpression="ADD n :um SET expira = :e",
                           ConditionExpression="attribute_not_exists(n) OR n < :max",
                           ExpressionAttributeValues={":um": 1, ":max": maximo,
                                                      ":e": int(datetime.now(timezone.utc).timestamp()) + 40 * 86400})
        return True
    except TABELA.meta.client.exceptions.ConditionalCheckFailedException:
        return False


def hoje():
    return datetime.now(BRT).strftime("%Y-%m-%d")


def registrar_atividade(sub):
    """Sequência de dias com atividade (aula concluída ou comentário). A cada 7 dias seguidos, +15 ⚡."""
    dia = hoje()
    ontem = (datetime.now(BRT) - timedelta(days=1)).strftime("%Y-%m-%d")
    p = TABELA.get_item(Key={"PK": f"USER#{sub}", "SK": "PERFIL"}).get("Item") or {}
    if p.get("ultimoDia") == dia:
        return None
    seq = int(p.get("sequencia", 0)) + 1 if p.get("ultimoDia") == ontem else 1
    try:
        TABELA.update_item(Key={"PK": f"USER#{sub}", "SK": "PERFIL"},
                           UpdateExpression="SET ultimoDia = :d, sequencia = :s",
                           ConditionExpression="attribute_not_exists(ultimoDia) OR ultimoDia <> :d",
                           ExpressionAttributeValues={":d": dia, ":s": seq})
    except TABELA.meta.client.exceptions.ConditionalCheckFailedException:
        return None
    r = REGRAS["sequencia"]
    if seq % r["dias"] == 0:
        movimentar(f"seq#{sub}#{dia}", [{"sub": sub, "raios": r["raios"], "tipo": "sequencia",
                                         "descricao": f"{seq} dias seguidos de estudo"}], emitidos=r["raios"])
        return {"raios": r["raios"], "motivo": f"{seq} dias seguidos"}
    return None
