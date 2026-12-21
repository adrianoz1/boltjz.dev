#!/usr/bin/env bash
# Mostra quantas pessoas se inscreveram e exporta a lista para inscritos.csv
set -euo pipefail
cd "$(dirname "$0")"
export AWS_DEFAULT_REGION=us-east-1

aws dynamodb scan --table-name boltjz-hack-inscritos \
  --projection-expression "email, nome, criadoEm, fonte, referencia, utm" --output json > .scan.json

python3 - <<'PY'
import json, csv
itens = json.load(open(".scan.json"))["Items"]
val = lambda i, k: i.get(k, {}).get("S", "")
utm = lambda i, k: i.get("utm", {}).get("M", {}).get(k, {}).get("S", "")
linhas = sorted(({"email": val(i, "email"), "nome": val(i, "nome"), "criadoEm": val(i, "criadoEm"),
                  "fonte": val(i, "fonte") or utm(i, "utm_source") or "direto",
                  "campanha": utm(i, "utm_campaign"), "referencia": val(i, "referencia")}
                 for i in itens), key=lambda r: r["criadoEm"])
with open("inscritos.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(linhas[0]) if linhas else ["email"])
    w.writeheader(); w.writerows(linhas)
print(f"Total de inscritos: {len(linhas)}")
print("\nPor fonte:")
por_fonte = {}
for r in linhas: por_fonte[r["fonte"]] = por_fonte.get(r["fonte"], 0) + 1
for f, n in sorted(por_fonte.items(), key=lambda x: -x[1]): print(f"  {f}: {n}")
print("\nPor dia:")
por_dia = {}
for r in linhas: por_dia[r["criadoEm"][:10]] = por_dia.get(r["criadoEm"][:10], 0) + 1
for d, n in sorted(por_dia.items()): print(f"  {d}: {n}")
print("Lista salva em inscritos.csv")
PY
rm -f .scan.json
