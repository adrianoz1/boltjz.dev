#!/usr/bin/env bash
# Mostra quantas pessoas se inscreveram e exporta a lista para inscritos.csv
set -euo pipefail
cd "$(dirname "$0")"
export AWS_DEFAULT_REGION=us-east-1

aws dynamodb scan --table-name boltjz-hack-inscritos \
  --projection-expression "email, nome, criadoEm, origem, utm" --output json > .scan.json

python3 - <<'PY'
import json, csv
itens = json.load(open(".scan.json"))["Items"]
val = lambda i, k: i.get(k, {}).get("S", "")
linhas = sorted(({"email": val(i, "email"), "nome": val(i, "nome"), "criadoEm": val(i, "criadoEm"),
                  "origem": val(i, "origem"),
                  "utm_source": i.get("utm", {}).get("M", {}).get("utm_source", {}).get("S", "")}
                 for i in itens), key=lambda r: r["criadoEm"])
with open("inscritos.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(linhas[0]) if linhas else ["email"])
    w.writeheader(); w.writerows(linhas)
print(f"Total de inscritos: {len(linhas)}")
por_dia = {}
for r in linhas: por_dia[r["criadoEm"][:10]] = por_dia.get(r["criadoEm"][:10], 0) + 1
for d, n in sorted(por_dia.items()): print(f"  {d}: {n}")
print("Lista salva em inscritos.csv")
PY
rm -f .scan.json
