"""Mostra a ESTRUTURA (sem dados pessoais) dos webhooks da Kiwify guardados numa tabela antiga
e lista os produtos encontrados (id, nome, evento). Uso: python3 inspecionar-kiwify.py webook-kiwify"""
import json
import sys

import boto3

tabela = sys.argv[1] if len(sys.argv) > 1 else "webook-kiwify"
ddb = boto3.client("dynamodb", region_name="us-east-1")
itens, pagina = [], {}
while len(itens) < 500:
    r = ddb.scan(TableName=tabela, **pagina)
    itens += r["Items"]
    if "LastEvaluatedKey" not in r:
        break
    pagina = {"ExclusiveStartKey": r["LastEvaluatedKey"]}


def plano(v):
    t, x = next(iter(v.items()))
    if t == "M":
        return {k: plano(y) for k, y in x.items()}
    if t == "L":
        return [plano(y) for y in x]
    return x


def achar_json(o):
    """Alguns sistemas guardam o payload como texto JSON dentro de um campo."""
    if isinstance(o, str) and o.strip().startswith("{"):
        try:
            return json.loads(o)
        except json.JSONDecodeError:
            return o
    if isinstance(o, dict):
        return {k: achar_json(v) for k, v in o.items()}
    return o


def mascara(o):
    if isinstance(o, dict):
        return {k: mascara(v) for k, v in o.items()}
    if isinstance(o, list):
        return [mascara(v) for v in o[:1]]
    return type(o).__name__


def buscar(o, chave):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == chave and isinstance(v, (str, int)):
                yield v
            yield from buscar(v, chave)
    elif isinstance(o, list):
        for v in o:
            yield from buscar(v, chave)


dados = [achar_json(plano({"M": i})) for i in itens]
print(f"Itens: {len(itens)}")
if dados:
    print("Estrutura do primeiro item (tipos, sem valores):")
    print(json.dumps(mascara(dados[0]), indent=1, ensure_ascii=False)[:3000])
vistos = {}
for d in dados:
    chave = (next(buscar(d, "product_id"), "?"), next(buscar(d, "product_name"), "?"),
             next(buscar(d, "webhook_event_type"), next(buscar(d, "order_status"), "?")))
    vistos[chave] = vistos.get(chave, 0) + 1
print("\nProdutos e eventos encontrados:")
for (pid, nome, ev), n in sorted(vistos.items(), key=lambda x: -x[1]):
    print(f"  {n:3d}x  id={pid}  nome={nome}  evento={ev}")
