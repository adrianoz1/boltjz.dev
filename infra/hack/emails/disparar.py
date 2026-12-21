"""Dispara um email da pasta emails/<nome> para todos os endereços de uma tabela DynamoDB.

Uso (no CloudShell ou com AWS configurada):
  python3 disparar.py <pasta> <tabela> "<assunto>"            # mostra o que vai fazer
  python3 disparar.py <pasta> <tabela> "<assunto>" --enviar   # envia de verdade

Grava cada envio em envios-<pasta>.csv; rodar de novo pula quem já recebeu.
"""
import csv
import os
import re
import sys
import time

import boto3

from montar_email import montar

REGIAO = "us-east-1"
POR_SEGUNDO = 5
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")
DOMINIOS_ERRADOS = {"gmail.con", "gmail.co", "gmial.com", "gmai.com", "hotmial.com", "hotmail.con",
                    "outlook.con", "yahoo.con", "gmail.com.br", "hotmai.com", "gamil.com"}


def saida_stack(cf, chave):
    outs = cf.describe_stacks(StackName="boltjz-hack")["Stacks"][0]["Outputs"]
    return next(o["OutputValue"] for o in outs if o["OutputKey"] == chave)


def main():
    pasta, tabela, assunto = sys.argv[1:4]
    enviar = "--enviar" in sys.argv
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    ddb = boto3.client("dynamodb", region_name=REGIAO)
    emails, pagina = [], {}
    while True:
        r = ddb.scan(TableName=tabela, ProjectionExpression="email", **pagina)
        emails += [i["email"]["S"].strip() for i in r["Items"] if "email" in i]
        if "LastEvaluatedKey" not in r:
            break
        pagina = {"ExclusiveStartKey": r["LastEvaluatedKey"]}

    vistos, validos, ignorados = set(), [], []
    for e in emails:
        chave = e.lower()
        if chave in vistos:
            continue
        vistos.add(chave)
        if not EMAIL_RE.match(e) or chave.split("@")[1] in DOMINIOS_ERRADOS:
            ignorados.append(e)
        else:
            validos.append(e)

    log = f"envios-{pasta}.csv"
    ja = set()
    if os.path.exists(log):
        with open(log) as f:
            ja = {l["email"].lower() for l in csv.DictReader(f) if l["status"] == "enviado"}
    fila = [e for e in validos if e.lower() not in ja]

    print(f"Na tabela: {len(emails)} | válidos: {len(validos)} | ignorados: {len(ignorados)} | já enviados: {len(ja)} | a enviar: {len(fila)}")
    for e in ignorados:
        print(f"  ignorado: {e}")
    if not enviar:
        print("\nNada enviado. Rode de novo com --enviar para disparar.")
        return

    cf = boto3.client("cloudformation", region_name=REGIAO)
    sm = boto3.client("secretsmanager", region_name=REGIAO)
    ses = boto3.client("sesv2", region_name=REGIAO)
    url = saida_stack(cf, "UnsubscribeUrl")
    chave = sm.get_secret_value(SecretId=saida_stack(cf, "UnsubscribeSecretId"))["SecretString"]

    novo = not os.path.exists(log)
    ok = erro = 0
    with open(log, "a", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["email", "status", "detalhe", "quando"])
        for n, e in enumerate(fila, 1):
            inicio = time.time()
            try:
                msg = ses.send_email(**montar(pasta, e, assunto, chave, url))
                w.writerow([e, "enviado", msg["MessageId"], time.strftime("%Y-%m-%d %H:%M:%S")])
                ok += 1
            except Exception as ex:  # segue o disparo, registra o problema
                w.writerow([e, "erro", str(ex)[:200], time.strftime("%Y-%m-%d %H:%M:%S")])
                erro += 1
            f.flush()
            if n % 25 == 0:
                print(f"  {n}/{len(fila)} (ok {ok}, erro {erro})")
            time.sleep(max(0, 1 / POR_SEGUNDO - (time.time() - inicio)))
    print(f"\nPronto: {ok} enviados, {erro} com erro. Registro em {log}")


if __name__ == "__main__":
    main()
