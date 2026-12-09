"""Sonda (09/12, só API, só leitura): quais rotas da API do ML ainda respondem e o que cada uma traz de útil.

Usa o token do app (client_credentials; não mexe no refresh token do ciclo). Não abre link de afiliado nem página.
Uso: script=sondar_rotas_ml, args="MLB.." (opcional: um produto de catálogo; padrão: o último postado)
"""
import json
import os
import sys

import requests

from bot.mercadolivre import token_do_app

API = "https://api.mercadolibre.com"
estado = json.load(open("data/estado.json", encoding="utf-8"))
pid = (" ".join(sys.argv[1:]).split() or list((estado.get("postados") or {}).keys())[-1:])[0]
tok = token_do_app(os.environ.get("ML_CLIENT_ID"), os.environ.get("ML_CLIENT_SECRET"))
H = {"Authorization": f"Bearer {tok}"}
item = next((i for i in reversed(list((estado.get("links_item") or {}).values())) if isinstance(i, str) and i.startswith("MLB")), "")
CAT = "MLB1384"  # Bebês

rotas = [
    ("ficha do produto", f"/products/{pid}"),
    ("busca de catálogo", "/products/search?status=active&site_id=MLB&q=triciclo infantil&limit=3"),
    ("mais vendidos da categoria", f"/highlights/MLB/category/{CAT}"),
    ("mais vendidos do produto", f"/highlights/MLB/product/{pid}"),
    ("tendências (buscas em alta) geral", "/trends/MLB"),
    ("tendências de Bebês", f"/trends/MLB/{CAT}"),
    ("categoria", f"/categories/{CAT}"),
    ("atributos da categoria", f"/categories/{CAT}/attributes"),
    ("preditor de categoria", "/sites/MLB/domain_discovery/search?q=fralda pampers g&limit=1"),
    ("avaliações do produto", f"/reviews/item/{item}") if item else None,
    ("avaliações do catálogo", f"/reviews/product/{pid}"),
    ("perguntas do anúncio", f"/questions/search?item={item}&limit=1") if item else None,
    ("preço de venda do anúncio", f"/items/{item}/sale_price") if item else None,
    ("preços do anúncio", f"/items/{item}/prices") if item else None,
    ("promoções do anúncio", f"/seller-promotions/items/{item}?app_version=v2") if item else None,
    ("ofertas do dia", "/sites/MLB/deals"),
    ("busca de anúncios", "/sites/MLB/search?q=triciclo&limit=2"),
    ("anúncios do catálogo", f"/products/{pid}/items?limit=2"),
    ("anúncio", f"/items/{item}") if item else None,
    ("moedas", "/currencies/BRL"),
    ("site", "/sites/MLB"),
]


def resumo(d):
    if isinstance(d, list):
        return f"lista com {len(d)}: " + json.dumps(d[:2], ensure_ascii=False)[:300]
    if isinstance(d, dict):
        partes = []
        for k in ("name", "buy_box_winner", "price", "amount", "regular_amount", "prices", "content", "results",
                  "paging", "rating_average", "reviews", "total", "pickers", "children_ids", "settings"):
            if k in d:
                v = d[k]
                partes.append(f"{k}={json.dumps(v, ensure_ascii=False)[:160]}")
        return " | ".join(partes) or "chaves: " + ", ".join(list(d)[:20])
    return str(d)[:200]


for r in filter(None, rotas):
    nome, caminho = r
    for rotulo, cab in (("token", H), ("sem token", {})):
        try:
            resp = requests.get(API + caminho, headers=cab, timeout=20)
        except requests.RequestException as e:
            print(f"ERRO {nome} ({rotulo}): {type(e).__name__}")
            continue
        try:
            corpo = resp.json()
        except ValueError:
            corpo = resp.text[:200]
        texto = resumo(corpo) if resp.ok else json.dumps(corpo, ensure_ascii=False)[:160]
        print(f"{resp.status_code} {nome} ({rotulo}) {caminho.split('?')[0]}\n      {texto}")
        if resp.ok:
            break  # com token deu: não precisa testar sem
