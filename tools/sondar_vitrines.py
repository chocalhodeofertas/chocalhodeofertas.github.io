"""Sonda (08/12): a vitrine pública de OUTROS afiliados do ML mostra vários produtos com preço?

Só leitura, deslogado, sem a sessão do Telegram e sem postar nada. Pega links meli.la de canais públicos de ofertas
pela página t.me/s/<canal>, abre cada um como navegador e mede quantos cartões ("polycards") a página traz, quantos
têm produto de catálogo e preço, e quantos são diferentes do produto divulgado. Depois tenta a vitrine "social" do
afiliado sem os parâmetros do link (e a página 2). Nunca abre link do Leonardo.
Uso: script=sondar_vitrines, args="canal canal" (opcional; padrão = fontes do espelho)
Saída: saida/vitrines.json (títulos e preços, sem links de afiliado)
"""
import json
import os
import re
import sys
import time
from urllib.parse import urlsplit

import requests

from bot.espelho import _UA

PADRAO = ("babypromokids,canalpromocoesdemamae,descontinhodemamae,boomdescontos,agirafinhababy,promodebebe,"
          "OfertasdaAdil,promobytebaby,mamaecomprapromo,economiadasmamaes,promohypebaby,OfertaKids")
canais = [c for c in (" ".join(sys.argv[1:]).replace(",", " ").split() or PADRAO.split(",")) if "chocalho" not in c.lower()]
H = {**_UA, "Accept-Language": "pt-BR,pt;q=0.9"}
s = requests.Session()


def cartoes(html):
    i = (html or "").find('"polycards":')
    if i < 0:
        return []
    try:
        lst, _ = json.JSONDecoder().raw_decode(html[i + len('"polycards":'):])
    except ValueError:
        return []
    out = []
    for c in lst if isinstance(lst, list) else []:
        md = c.get("metadata") or {}
        comps = {x.get("type"): x.get(x.get("type")) for x in c.get("components") or []}
        pr = comps.get("price") or {}
        out.append({"produto": md.get("product_id"), "item": md.get("id"),
                    "preco": (pr.get("current_price") or {}).get("value"),
                    "de": (pr.get("previous_price") or {}).get("value"),
                    "rotulo": (pr.get("discount_label") or {}).get("text"),
                    "titulo": ((comps.get("title") or {}).get("text") or "")[:90]})
    return out


def abrir(url):
    try:
        r = s.get(url, headers=H, timeout=25, allow_redirects=True)
        return r.status_code, r.url, r.text
    except requests.RequestException as e:
        return None, url, type(e).__name__


def resumo(cs):
    bons = [c for c in cs if c["produto"] and c["preco"]]
    return {"cartoes": len(cs), "com_preco_catalogo": len(bons),
            "com_preco": sum(1 for c in cs if c["preco"]), "com_de": sum(1 for c in bons if c["de"])}


relatorio = {"canais": {}, "vitrines": {}}
perfis = {}
for canal in canais:
    try:
        h = requests.get(f"https://t.me/s/{canal}", headers=_UA, timeout=20).text
    except requests.RequestException as e:
        print(f"@{canal}: erro no t.me ({type(e).__name__})")
        continue
    links = list(dict.fromkeys(re.findall(r"https?://meli\.la/[A-Za-z0-9]+", h)))[-3:]
    print(f"\n@{canal}: {len(links)} links meli.la testados")
    rc = relatorio["canais"][canal] = []
    for url in links:
        st, final, html = abrir(url)
        partes = urlsplit(final)
        m = re.match(r"/social/([^/?#]+)", partes.path)
        if m:
            perfis.setdefault(m.group(1), canal)
        partes = partes._replace(path=re.sub(r"/social/[^/?#]+", "/social/***", partes.path))
        verif = "account-verification" in final or "account-verification" in (html or "")[:5000]
        cs = cartoes(html) if st else []
        r = {"status": st, "caminho": partes.path[:80], "verificacao": verif, **resumo(cs),
             "primeiro": cs[0]["titulo"] if cs else None}
        rc.append(r)
        print(f"   {st} {partes.netloc}{partes.path[:60]} verif={verif} cartões={r['cartoes']} "
              f"com preço+catálogo={r['com_preco_catalogo']} | 1º: {(r['primeiro'] or '')[:50]}")
        time.sleep(1.5)

print(f"\n== vitrines sociais achadas: {len(perfis)}")
for nick, canal in list(perfis.items())[:10]:
    rv = relatorio["vitrines"][f"{canal}:{nick[:3]}***"] = {}
    for rotulo, u in (("pagina1", f"https://www.mercadolivre.com.br/social/{nick}"),
                      ("pagina2", f"https://www.mercadolivre.com.br/social/{nick}?page=2")):
        st, final, html = abrir(u)
        cs = cartoes(html) if st else []
        verif = "account-verification" in final or "account-verification" in (html or "")[:5000]
        rv[rotulo] = {"status": st, "verificacao": verif, **resumo(cs),
                      "exemplos": [{k: c[k] for k in ("titulo", "preco", "de", "rotulo")} for c in cs[:8]]}
        print(f"   @{canal} vitrine {rotulo}: {st} verif={verif} cartões={len(cs)} "
              f"com preço+catálogo={rv[rotulo]['com_preco_catalogo']} com 'de'={rv[rotulo]['com_de']}")
        for c in cs[:5]:
            print(f"      - {c['titulo'][:55]} | R$ {c['preco']} (de {c['de']}) {c['rotulo'] or ''}")
        time.sleep(1.5)

os.makedirs("saida", exist_ok=True)
with open("saida/vitrines.json", "w", encoding="utf-8") as f:
    json.dump(relatorio, f, ensure_ascii=False, indent=1)
print("\nsalvo em saida/vitrines.json")
