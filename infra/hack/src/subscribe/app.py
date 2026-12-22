"""Inscrição nas listas do Bolt (boltjz.dev/hack, boltjz.dev/recomecar).

Recebe {nome, email, lista} pela API, grava no DynamoDB (um registro por email)
e manda o email de confirmação pelo SES a partir de noreply@boltjz.dev.

Proteções: só aceita o site boltjz.dev, corpo pequeno, campo-isca, limite de
inscrições por IP por hora e teto diário de emails de confirmação.
"""
import hmac
import html as html_lib
import json
import os
import re
import hashlib
import logging
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger()
log.setLevel(logging.INFO)

DDB = boto3.resource("dynamodb")
SES = boto3.client("sesv2")
FROM = os.environ.get("FROM_ADDRESS", "Bolt <noreply@boltjz.dev>")
# lista -> tabela, ex.: {"hack": "boltjz-hack-inscritos", "recomecar": "boltjz-recomecar-inscritos"}
LISTAS = json.loads(os.environ.get("LISTS") or json.dumps({"hack": os.environ.get("TABLE_NAME", "")}))
ORIGENS = {o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "https://boltjz.dev").split(",") if o.strip()}
LIMITES = os.environ.get("LIMITS_TABLE")
POR_IP_HORA = int(os.environ.get("MAX_PER_IP_HOUR", "10"))
CONFIRMACOES_DIA = int(os.environ.get("MAX_CONFIRMATIONS_DAY", "300"))
MAX_CORPO = 4096
_CHAVE = None


def chave():
    global _CHAVE
    if _CHAVE is None and os.environ.get("SECRET_ID"):
        sm = boto3.client("secretsmanager")
        _CHAVE = sm.get_secret_value(SecretId=os.environ["SECRET_ID"])["SecretString"].encode()
    return _CHAVE or b"sem-chave"


def hash_privado(valor, tipo):
    """HMAC com chave secreta: não dá para voltar ao IP/email testando todos os valores."""
    return hmac.new(chave(), f"{tipo}:{valor}".encode(), hashlib.sha256).hexdigest()[:16]


def contar(chave_limite, segundos):
    """Soma 1 no contador e devolve o total da janela. Sem tabela de limites, não limita."""
    if not LIMITES:
        return 0
    expira = int(datetime.now(timezone.utc).timestamp()) + segundos
    r = DDB.Table(LIMITES).update_item(
        Key={"k": chave_limite},
        UpdateExpression="ADD n :um SET expira = if_not_exists(expira, :e)",
        ExpressionAttributeValues={":um": 1, ":e": expira},
        ReturnValues="UPDATED_NEW",
    )
    return int(r["Attributes"]["n"])


def primeiro_nome(nome):
    """Só usa o primeiro nome se for um nome de verdade (letras), nunca link ou HTML."""
    p = (nome or "").split(" ")[0][:30]
    return p if re.fullmatch(r"[^\W\d_]+(?:[-'][^\W\d_]+)*", p) else ""

FONTES = [  # domínio de onde a pessoa veio -> nome da fonte
    ("youtube", "youtube"), ("youtu.be", "youtube"), ("instagram", "instagram"),
    ("tiktok", "tiktok"), ("whatsapp", "whatsapp"), ("wa.me", "whatsapp"),
    ("t.co", "x"), ("twitter", "x"), ("x.com", "x"), ("linkedin", "linkedin"),
    ("facebook", "facebook"), ("fb.me", "facebook"), ("google", "google"),
    ("bing", "bing"), ("duckduckgo", "duckduckgo"), ("discord", "discord"),
    ("telegram", "telegram"), ("t.me", "telegram"), ("boltjz.dev", "site boltjz.dev"),
]


def descobrir_fonte(utm_source, referencia):
    if utm_source:
        return utm_source.strip().lower()[:50]
    host = re.sub(r"^https?://", "", referencia or "").split("/")[0].lower()
    if not host:
        return "direto"
    for trecho, nome in FONTES:
        # domínios curtos (t.co, x.com, wa.me...) só valem como domínio inteiro
        curto = "." in trecho and len(trecho) <= 8
        if (host == trecho or host.endswith("." + trecho)) if curto else trecho in host:
            return nome
    return host[:60]


EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


def resposta(status, corpo):
    # CORS fica por conta da configuração da Function URL
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(corpo, ensure_ascii=False),
    }


def ler_corpo(event):
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        body = base64.b64decode(body).decode("utf-8", "replace")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {}


def reenviar_pendentes():
    """Manda a confirmação para quem ficou sem (chamada manual: {"reenviar": true})."""
    total = 0
    for lista, nome_tabela in LISTAS.items():
        tabela, pagina = DDB.Table(nome_tabela), {}
        while True:
            r = tabela.scan(**pagina)
            for item in r["Items"]:
                if item.get("confirmacaoEnviada") is False:
                    try:
                        enviar_confirmacao(lista, item["email"], item.get("nome", ""))
                        tabela.update_item(Key={"email": item["email"]}, UpdateExpression="SET confirmacaoEnviada = :t",
                                           ExpressionAttributeValues={":t": True})
                        total += 1
                    except ClientError:
                        log.exception("reenvio falhou")
            if "LastEvaluatedKey" not in r:
                break
            pagina = {"ExclusiveStartKey": r["LastEvaluatedKey"]}
    return {"reenviados": total}


def handler(event, context):
    if event.get("reenviar") is True:
        return reenviar_pendentes()
    metodo = event.get("requestContext", {}).get("http", {}).get("method", "POST")
    if metodo == "OPTIONS":
        return resposta(204, {})
    if metodo != "POST":
        return resposta(405, {"ok": False, "erro": "método não permitido"})

    cabecalhos = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if cabecalhos.get("origin", "") not in ORIGENS:
        return resposta(403, {"ok": False, "erro": "Use o formulário em boltjz.dev."})
    if len(event.get("body") or "") > MAX_CORPO:
        return resposta(413, {"ok": False, "erro": "Dados grandes demais."})

    ip = event.get("requestContext", {}).get("http", {}).get("sourceIp", "")
    hora = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    if ip and contar(f"ip#{hash_privado(ip, 'ip')}#{hora}", 7200) > POR_IP_HORA:
        return resposta(429, {"ok": False, "erro": "Muitas tentativas. Tente de novo mais tarde."})

    dados = ler_corpo(event)
    if not isinstance(dados, dict):
        return resposta(400, {"ok": False, "erro": "Dados inválidos."})

    # campo-isca: gente de verdade não preenche
    if dados.get("site"):
        return resposta(200, {"ok": True})

    lista = str(dados.get("lista", "hack")).strip().lower()
    if lista not in LISTAS:
        return resposta(400, {"ok": False, "erro": "Lista desconhecida."})
    tabela = DDB.Table(LISTAS[lista])

    email = str(dados.get("email", "")).strip().lower()[:254]
    nome = re.sub(r"\s+", " ", re.sub(r"[<>]", "", str(dados.get("nome", "")))).strip()[:80]
    if not EMAIL_RE.match(email):
        return resposta(400, {"ok": False, "erro": "Esse email não parece válido."})

    utm = {k: str(dados.get(k, ""))[:100] for k in ("utm_source", "utm_medium", "utm_campaign") if dados.get(k)}
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")

    item = {
        "email": email,
        "lista": lista,
        "criadoEm": agora,
        "origem": str(dados.get("origem", f"boltjz.dev/{lista}"))[:200],
        # guarda só um hash do IP (com chave secreta), para achar abuso sem guardar o dado pessoal
        "ipHash": hash_privado(ip, "ip") if ip else "",
        "confirmacaoEnviada": False,
    }
    referencia = str(dados.get("ref", ""))[:300]
    item["fonte"] = descobrir_fonte(utm.get("utm_source"), referencia)
    if referencia:
        item["referencia"] = referencia
    if nome:
        item["nome"] = nome
    if utm:
        item["utm"] = utm

    try:
        tabela.put_item(Item=item, ConditionExpression="attribute_not_exists(email)")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            # já inscrito: responde igual (não revela quem está na lista) e não manda email de novo
            return resposta(200, {"ok": True})
        log.exception("erro ao gravar")
        return resposta(500, {"ok": False, "erro": "Não foi possível fazer sua inscrição agora. Tente de novo em instantes."})

    # teto diário de confirmações: protege a reputação do domínio contra robôs.
    # Acima dele a inscrição vale, e o email sai depois com {"reenviar": true}.
    dia = datetime.now(timezone.utc).strftime("%Y%m%d")
    if contar(f"confirmacoes#{dia}", 172800) > CONFIRMACOES_DIA:
        log.warning("teto diário de confirmações atingido; inscrição salva sem email")
        return resposta(200, {"ok": True})

    try:
        enviar_confirmacao(lista, email, nome)
        tabela.update_item(
            Key={"email": email},
            UpdateExpression="SET confirmacaoEnviada = :t",
            ExpressionAttributeValues={":t": True},
        )
    except ClientError:
        # a inscrição vale mesmo se o email falhar (ex.: SES ainda em sandbox)
        log.exception("falha ao enviar confirmação (%s)", hash_privado(email, "email"))

    return resposta(200, {"ok": True})


CONTEUDO = {
    "hack": {
        "assunto": "Inscrição confirmada ⚡ curso de hacker ético",
        "o_que": "o curso gratuito de <b style=\"color:#fff\">hacker ético</b> do Bolt",
        "o_que_txt": "o curso gratuito de hacker ético do Bolt",
        "quando": "As aulas começam a sair em <b style=\"color:#fff\">janeiro</b>. Quando a primeira estiver no ar, você vai receber neste email o link para acessar a plataforma e assistir às aulas.",
        "quando_txt": "As aulas começam a sair em janeiro. Quando a primeira estiver no ar, você vai receber neste email o link para acessar a plataforma e assistir às aulas.",
        "botao": ("Enquanto isso, veja o canal →", "https://www.youtube.com/@boltjz"),
        "pagina": "boltjz.dev/hack",
    },
    "recomecar": {
        "assunto": "Inscrição confirmada ⚡ A programação morreu",
        "o_que": "a série <b style=\"color:#fff\">A programação morreu, bora recomeçar</b>, com os conhecimentos que todo dev precisa ter na era da IA",
        "o_que_txt": "a série A programação morreu, bora recomeçar, com os conhecimentos que todo dev precisa ter na era da IA",
        "quando": "As aulas novas começam a sair em <b style=\"color:#fff\">janeiro</b>, fora do YouTube e de graça. A cada aula nova, você recebe o link aqui neste email.",
        "quando_txt": "As aulas novas começam a sair em janeiro, fora do YouTube e de graça. A cada aula nova, você recebe o link aqui neste email.",
        "botao": ("Enquanto isso, veja os episódios →", "https://www.youtube.com/playlist?list=PLGlJtWpYYlOA"),
        "pagina": "boltjz.dev/recomecar",
    },
}


def enviar_confirmacao(lista, email, nome):
    c = CONTEUDO[lista]
    primeiro = primeiro_nome(nome)
    oi_txt = f"Olá, {primeiro}!" if primeiro else "Olá!"
    oi = html_lib.escape(oi_txt)
    rotulo, link = c["botao"]
    texto = (
        f"{oi_txt}\n\n"
        f"Sua inscrição está confirmada: você está na lista de {c['o_que_txt']}.\n\n"
        f"{c['quando_txt']}\n\n"
        f"{rotulo.rstrip(' →')}: {link}\n\n"
        "Valeu,\nBolt ⚡\n\n"
        f"Você recebeu este email porque se inscreveu em {c['pagina']}. "
        "Se não foi você, basta ignorar esta mensagem."
    )
    # fundos em linear-gradient e camadas gs/gd: mantêm o visual escuro no Gmail do iPhone
    t = '<div class="gs"><div class="gd">{}</div></div>'.format
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="color-scheme" content="dark">
<style>u + .body .gs{{background:#000;mix-blend-mode:screen}} u + .body .gd{{background:#000;mix-blend-mode:difference}}</style></head>
<body class="body" style="margin:0;background:#0a011a;background-image:linear-gradient(#0a011a,#0a011a);padding:32px 16px;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-image:linear-gradient(#0a011a,#0a011a)"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#170f26;background-image:linear-gradient(#170f26,#170f26);border-radius:18px;padding:32px;color:#ffffff">
<tr><td style="font-size:22px;font-weight:800;letter-spacing:.02em;color:#fff">{t('BOLT <span style="color:#ffd13d">⚡</span>')}</td></tr>
<tr><td style="padding-top:24px;font-size:26px;font-weight:800;line-height:1.15;color:#fff">{t(oi + '<br>Sua inscrição está <span style="color:#ffd13d">confirmada</span>.')}</td></tr>
<tr><td style="padding-top:18px;font-size:16px;line-height:1.6;color:#cfc6e6">{t('Você está na lista de ' + c['o_que'] + '.<br><br>' + c['quando'])}</td></tr>
<tr><td style="padding-top:26px"><a href="{link}" style="display:inline-block;background:#ffd13d;background-image:linear-gradient(#ffd13d,#ffd13d);color:#0a011a;text-decoration:none;font-weight:800;padding:14px 22px;border-radius:12px">{rotulo}</a></td></tr>
<tr><td style="padding-top:28px;font-size:16px;color:#cfc6e6">{t('Valeu,<br><b style="color:#fff">Bolt ⚡</b>')}</td></tr>
</table>
<p style="max-width:520px;font-size:12px;color:#8a80a6;line-height:1.5;margin:16px auto 0">{t('Você recebeu este email porque se inscreveu em ' + c['pagina'] + '. Se não foi você, basta ignorar esta mensagem.')}</p>
</td></tr></table></body></html>"""

    SES.send_email(
        FromEmailAddress=FROM,
        Destination={"ToAddresses": [email]},
        Content={"Simple": {
            "Subject": {"Data": c["assunto"], "Charset": "UTF-8"},
            "Body": {"Text": {"Data": texto, "Charset": "UTF-8"}, "Html": {"Data": html, "Charset": "UTF-8"}},
        }},
    )
