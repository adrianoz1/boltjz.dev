"""Webhook da Kiwify: libera ou revoga o acesso aos produtos da plataforma.

- Valida a assinatura: HMAC-SHA1(token do webhook, corpo bruto) em hex, no parâmetro ?signature=
- order_approved  -> libera o produto para o email do comprador (cria a conta se não existir)
- order_refunded / chargeback -> revoga o acesso
- Duplicados (a Kiwify reenvia) são ignorados por pedido + evento.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

DDB = boto3.resource("dynamodb")
TABELA = DDB.Table(os.environ["TABLE_NAME"])
COGNITO = boto3.client("cognito-idp")
POOL = os.environ["USER_POOL_ID"]
# id do produto na Kiwify -> chave na plataforma. Ex.: {"0b6c...": "mentoria"}
PRODUTOS = json.loads(os.environ.get("PRODUCTS") or "{}")
# se o id ainda não estiver mapeado, o nome do produto também serve
POR_NOME = {"mentoria": "mentoria", "consultoria": "mentoria"}
NOMES = {"mentoria": "Mentoria 1:1"}

LIBERAR = {"order_approved", "paid", "compra_aprovada"}
REVOGAR = {"order_refunded", "refunded", "chargeback", "chargedback", "compra_reembolsada"}
_TOKEN = {"valor": None, "lido": 0.0}


def token():
    """Lê o token do Secrets Manager e guarda por 5 minutos (nunca guarda o valor provisório)."""
    import time
    if _TOKEN["valor"] is None or time.time() - _TOKEN["lido"] > 300:
        sm = boto3.client("secretsmanager")
        bruto = sm.get_secret_value(SecretId=os.environ["TOKEN_SECRET_ID"])["SecretString"].strip()
        if bruto.startswith("{"):  # aceita também {"token": "..."}
            bruto = str(json.loads(bruto).get("token", "")).strip()
        if bruto and bruto != "TROCAR":
            _TOKEN.update(valor=bruto, lido=time.time())
        return bruto
    return _TOKEN["valor"]


DURACAO_DIAS = {"mentoria": 30}


def nova_expiracao(email, chave):
    """Compra nova: 30 dias a partir de agora; se ainda tem dias sobrando, soma a partir do fim atual."""
    dias = DURACAO_DIAS.get(chave)
    if not dias:
        return None
    base = datetime.now(timezone.utc)
    atual = TABELA.get_item(Key={"PK": f"EMAIL#{email}", "SK": f"ACESSO#{chave}"}).get("Item") or {}
    if atual.get("status") == "ativo" and atual.get("expiraEm"):
        try:
            fim = datetime.fromisoformat(atual["expiraEm"])
            if fim > base:
                base = fim
        except ValueError:
            pass
    return (base + timedelta(days=dias)).isoformat(timespec="seconds")


def resposta(status, corpo):
    return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": json.dumps(corpo)}


def pegar(d, *caminhos):
    """Primeiro valor encontrado entre caminhos como 'Customer.email'."""
    for c in caminhos:
        v = d
        for parte in c.split("."):
            v = v.get(parte) if isinstance(v, dict) else None
        if v not in (None, ""):
            return v
    return None


def chave_produto(produto_id, produto_nome):
    if produto_id and produto_id in PRODUTOS:
        return PRODUTOS[produto_id]
    nome = (produto_nome or "").lower()
    for trecho, chave in POR_NOME.items():
        if trecho in nome:
            return chave
    return None


def garantir_conta(email, nome):
    """Cria a conta no Cognito se ainda não existir. O Cognito manda o convite com senha temporária."""
    try:
        COGNITO.admin_get_user(UserPoolId=POOL, Username=email)
        return False
    except COGNITO.exceptions.UserNotFoundException:
        pass
    attrs = [{"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"}]
    if nome:
        attrs.append({"Name": "name", "Value": nome[:60]})
    COGNITO.admin_create_user(UserPoolId=POOL, Username=email, UserAttributes=attrs, DesiredDeliveryMediums=["EMAIL"])
    return True


def handler(event, context):
    corpo = event.get("body") or ""
    if event.get("isBase64Encoded"):
        corpo = base64.b64decode(corpo).decode("utf-8")
    if len(corpo) > 200_000:
        return resposta(413, {"ok": False})

    assinatura = (event.get("queryStringParameters") or {}).get("signature", "")
    t = token()
    if not t or t == "TROCAR":
        log.error("token do webhook ainda não configurado no Secrets Manager")
        return resposta(503, {"ok": False})
    esperado = hmac.new(t.encode(), corpo.encode("utf-8"), hashlib.sha1).hexdigest()
    if not hmac.compare_digest(esperado, assinatura.lower()):
        log.warning("assinatura inválida")
        return resposta(401, {"ok": False})

    dados = json.loads(corpo)
    tipo = str(pegar(dados, "webhook_event_type", "order_status") or "").lower()
    pedido = str(pegar(dados, "order_id", "id") or "")
    email = str(pegar(dados, "Customer.email", "customer.email", "email") or "").strip().lower()
    nome = str(pegar(dados, "Customer.full_name", "customer.full_name", "Customer.first_name") or "").strip()
    produto_id = pegar(dados, "Product.product_id", "product.product_id", "product_id")
    produto_nome = pegar(dados, "Product.product_name", "product.product_name", "product_name")
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if tipo not in LIBERAR | REVOGAR:
        log.info("evento ignorado: %s", tipo)
        return resposta(200, {"ok": True, "ignorado": tipo})
    if not pedido or "@" not in email:
        log.warning("evento sem pedido/email: %s", tipo)
        return resposta(200, {"ok": True})

    # deduplicação: o mesmo pedido + evento só é processado uma vez
    try:
        TABELA.put_item(
            Item={"PK": f"PEDIDO#{pedido}", "SK": f"EVENTO#{tipo}", "email": email, "produtoId": str(produto_id or ""),
                  "produtoNome": str(produto_nome or ""), "recebidoEm": agora},
            ConditionExpression="attribute_not_exists(PK)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return resposta(200, {"ok": True, "duplicado": True})
        raise

    chave = chave_produto(produto_id, produto_nome)
    if not chave:
        # produto ainda não mapeado: fica registrado para conferir e mapear depois
        TABELA.put_item(Item={"PK": "KIWIFY#NAO_MAPEADO", "SK": f"{agora}#{pedido}", "produtoId": str(produto_id or ""),
                              "produtoNome": str(produto_nome or ""), "evento": tipo})
        log.warning("produto não mapeado: %s (%s)", produto_id, produto_nome)
        return resposta(200, {"ok": True, "naoMapeado": True})

    if tipo in LIBERAR:
        item = {"PK": f"EMAIL#{email}", "SK": f"ACESSO#{chave}", "produto": chave,
                "produtoNome": NOMES.get(chave, chave), "status": "ativo", "origem": "kiwify",
                "pedido": pedido, "liberadoEm": agora}
        expira = nova_expiracao(email, chave)
        if expira:
            item["expiraEm"] = expira
        TABELA.put_item(Item=item)
        criada = garantir_conta(email, nome)
        log.info("acesso liberado: %s (conta nova: %s)", chave, criada)
    else:
        TABELA.update_item(Key={"PK": f"EMAIL#{email}", "SK": f"ACESSO#{chave}"},
                           UpdateExpression="SET #s = :r, revogadoEm = :a, motivo = :m",
                           ExpressionAttributeNames={"#s": "status"},
                           ExpressionAttributeValues={":r": "revogado", ":a": agora, ":m": tipo})
        log.info("acesso revogado: %s (%s)", chave, tipo)
    return resposta(200, {"ok": True})
