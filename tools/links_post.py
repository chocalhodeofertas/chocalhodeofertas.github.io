"""Links de afiliado dos produtos de um post fechado (carrossel), SÓ para o Telegram do admin.

Uso: "título do post; itemId itemId itemId" (itemIds da Shopee, na ordem dos slides). Segue `NICHO`:
etiqueta "tiktok" do nicho (Moraconchê = mctiktok). Pega o preço de agora pela API (avisa quando é "a partir de")
e manda nome, preço e link curto oficial ao admin. Não posta nada e não grava estado. Nada em saida/ (repo público).
Com a palavra "fotos": só imprime a foto de cada produto (para gerar as cenas), sem link e sem Telegram.
"""
import html
import os
import sys

from bot import nicho
from bot.shopee import Shopee, ShopeeErro
from bot.telegram import Telegram


def brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def ler_args(texto):
    if ";" in texto:
        titulo, ids = texto.split(";", 1)
    else:
        titulo, ids = "", texto
    return titulo.strip(), [i for i in ids.replace(",", " ").split() if i.isdigit()]


def main():
    texto = " ".join(sys.argv[1:])
    so_fotos = "fotos" in texto.lower().replace(";", " ").split()  # "fotos": só mostra a foto de cada um no log, sem link e sem Telegram
    titulo, ids = ler_args(texto.replace("fotos", ""))
    shp = Shopee(os.environ.get("SHOPEE_APP_ID"), os.environ.get("SHOPEE_SECRET"))
    linhas = [f"🔗 <b>Links do post · {nicho.nome()}</b>" + (f" · {html.escape(titulo)}" if titulo else ""),
              "Na ordem dos slides. Nada foi postado.", ""]
    for n, item in enumerate(ids, 1):
        try:
            p = shp.item(int(item))
        except ShopeeErro as e:
            print("falhou", item, e)
            p = None
        if not p:
            linhas.append(f"{n}. {item}: não achei na API")
            print(n, item, "sem produto")
            continue
        if so_fotos:
            print("FOTO", n, item, p.imagem)
            continue
        try:
            link = shp.link_curto(p.link_produto or p.link, [nicho.etiqueta("tiktok")]) or p.link
        except ShopeeErro:
            link = p.link
        a_partir = p.preco_max > p.preco * 1.02
        preco = ("a partir de " if a_partir else "") + brl(p.preco)
        linhas.append(f"{n}. {html.escape(p.titulo[:60])}\n{preco} · {link}")
        print(n, item, p.titulo[:60], preco)  # sem o link: o log do Actions é público
    if not so_fotos and os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_ADMIN_CHAT_ID"):
        texto = "\n".join(linhas)
        tg = Telegram(os.environ["TELEGRAM_BOT_TOKEN"])
        for k in range(0, len(texto), 3900):
            tg.enviar_texto(os.environ["TELEGRAM_ADMIN_CHAT_ID"], texto[k:k + 3900], html=True)


if __name__ == "__main__":
    main()
