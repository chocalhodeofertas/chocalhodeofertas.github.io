"""Sonda (09/12, só API): formato de /highlights/MLB/product/{id} e /trends/MLB/{categoria}. Só leitura."""
import json
import os

import requests

from bot.mercadolivre import token_do_app

API = "https://api.mercadolibre.com"
estado = json.load(open("data/estado.json", encoding="utf-8"))
H = {"Authorization": "Bearer " + token_do_app(os.environ.get("ML_CLIENT_ID"), os.environ.get("ML_CLIENT_SECRET"))}
pids = list((estado.get("postados") or {}).keys())[-8:]
pids += [x["id"] for x in requests.get(f"{API}/highlights/MLB/category/MLB1384", headers=H, timeout=20).json()["content"][:3]]
for p in pids:
    r = requests.get(f"{API}/highlights/MLB/product/{p}", headers=H, timeout=20)
    print(r.status_code, p, r.text[:300])
for c in ("MLB1384", "MLB1132", "MLB40629", "MLB1574"):
    r = requests.get(f"{API}/trends/MLB/{c}", headers=H, timeout=20)
    print(r.status_code, "trends", c, [x.get("keyword") for x in r.json()][:50] if r.ok else r.text[:200])
