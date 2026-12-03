"""Lista de produtos em promoção na Shopee para montar um post (carrossel), SÓ para o admin.

Não posta nada no canal nem no grupo e não grava o estado do bot. Segue o nicho de NICHO (moraconche: palavras-chave,
filtros e etiqueta do Moraconchê). Usa as regras de sempre da Shopee (nota, vendas, comissão, NBCAL, regra do nicho)
e exige desconto da própria Shopee (priceDiscountRate) entre DESC_MIN e DESC_MAX (acima disso o "de" costuma ser inflado
pelo vendedor) e preço único (sem "a partir de"). Ordem pela pontuação do bot (vendas, nota, comissão). Um produto por
tipo e no máximo POR_CATEGORIA por cômodo, para a lista não virar só cozinha; produto sem cômodo reconhecido fica de fora.

Uso: python -m tools.lista_promocoes "N; termo, termo; vendas"   (padrão: 20 produtos, todas as palavras-chave do nicho,
vendas mínimas do bot; o 3º pedaço baixa o mínimo de vendas só nesta lista, para itens que vendem pouco, como cabeceira;
um 4º pedaço "variacao" aceita preço "a partir de", para itens vendidos em vários tamanhos;
a palavra "links" em qualquer pedaço manda os links de afiliado ao Telegram do admin: sem ela, nada vai ao Telegram
(pedido do Leonardo em 03/12: links só quando ele fechar os produtos do post))
Saída: saida/lista.json e saida/lista.md (sem links de afiliado; o repositório é público; vai a página comum do produto) e saida/fotos/NN.jpg.
Os links de afiliado (etiqueta "tiktok" do nicho, a mesma dos carrosséis) vão só para o Telegram do admin.
"""
import html
import json
import os
import sys
from pathlib import Path

import requests

from bot import nicho, shopee_ofertas
from bot.ofertas import tipo_produto
from bot.shopee import MAIS_VENDIDOS, Shopee, ShopeeErro
from bot.telegram import Telegram

DESC_MIN = 0.20
MANDAR_LINKS = False
DESC_MAX = 0.60
POR_CATEGORIA = 4


def brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def ler_args(texto):
    texto = texto.strip()
    partes_brutas = [x.strip() for x in texto.split(";")]
    global MANDAR_LINKS
    MANDAR_LINKS = "links" in [x.lower() for x in partes_brutas]
    texto = ";".join(x for x in partes_brutas if x.lower() != "links")
    partes = texto.split(";")
    vendas = int(partes[2]) if len(partes) > 2 and partes[2].strip().isdigit() else None
    variacao = len(partes) > 3 and partes[3].strip().lower() == "variacao"
    texto = ";".join(partes[:2])
    if ";" in texto:
        quantos, _, termos = texto.partition(";")
    elif texto.isdigit():
        quantos, termos = texto, ""
    else:
        quantos, termos = "", texto
    n = int(quantos) if quantos.strip().isdigit() else 20
    lista = [t.strip() for t in termos.split(",") if t.strip()]
    return n, lista, vendas, variacao


def escolher(produtos, n, desc_min=DESC_MIN, desc_max=DESC_MAX, por_categoria=POR_CATEGORIA, sem_comodo=False, por_tipo=1, variacao=False):
    """Melhor pontuação primeiro; até por_tipo por tipo de produto e no máximo por_categoria por cômodo."""
    tipos, cats, saida = {}, {}, []
    for p in sorted(produtos, key=shopee_ofertas.pontos, reverse=True):
        if not desc_min <= p.desconto <= desc_max or (not variacao and p.preco_max and p.preco_max > p.preco * 1.02):
            continue
        tp = tipo_produto(p.titulo)
        cat = shopee_ofertas.categoria_do_titulo(p.titulo) or ("outros" if sem_comodo else "")
        if not cat or tipos.get(tp, 0) >= por_tipo or cats.get(cat, 0) >= por_categoria:
            continue
        tipos[tp] = tipos.get(tp, 0) + 1
        cats[cat] = cats.get(cat, 0) + 1
        saida.append(p)
        if len(saida) == n:
            break
    return saida


def main():
    n, termos, vendas_min, variacao = ler_args(sys.argv[1] if len(sys.argv) > 1 else "")
    pedidos = bool(termos)  # termos pedidos: aceita produto sem cômodo reconhecido (móveis, por exemplo)
    termos = termos or shopee_ofertas._termos()
    shp = Shopee(os.environ.get("SHOPEE_APP_ID"), os.environ.get("SHOPEE_SECRET"))
    vistos, erros, fora = {}, [], {}
    for termo in termos:
        try:
            for p in shp.buscar(termo, ordem=MAIS_VENDIDOS, limite=50):
                vistos.setdefault(p.id, p)
        except ShopeeErro as e:
            print("ERRO", termo, e)
            erros.append(termo)
    if not vistos:
        return "a API não respondeu em nenhuma busca"
    bons = []
    for p in vistos.values():
        motivo = shopee_ofertas.aprovado(p, vendas_min) if vendas_min is not None else shopee_ofertas.aprovado(p)
        if motivo:
            fora[motivo] = fora.get(motivo, 0) + 1
        else:
            bons.append(p)
    # termos pedidos: o admin quer opções do que pediu (vários abajures), então até 6 por tipo e sem teto por cômodo
    lista = escolher(bons, n, sem_comodo=pedidos, por_tipo=6 if pedidos else 1, por_categoria=n if pedidos else POR_CATEGORIA,
                     variacao=variacao)
    print(f"{len(vistos)} vistos, {len(bons)} aprovados, {len(lista)} escolhidos; fora: {fora}; erros: {erros}")

    saida = Path("saida")
    (saida / "fotos").mkdir(parents=True, exist_ok=True)
    registros, md = [], [f"# {len(lista)} promoções da Shopee · {nicho.nome()}", ""]
    links = []
    for i, p in enumerate(lista, 1):
        foto = ""
        if p.imagem:
            try:
                r = requests.get(p.imagem, timeout=30)
                if r.ok:
                    foto = f"fotos/{i:02d}.jpg"
                    (saida / foto).write_bytes(r.content)
            except requests.RequestException as e:
                print("foto falhou", p.id, e)
        link = p.link
        if MANDAR_LINKS:
            try:
                link = shp.link_curto(p.link_produto or p.link, [nicho.etiqueta("tiktok")]) or p.link
            except ShopeeErro:
                pass
        links.append(link)
        cat = shopee_ofertas.categoria_do_titulo(p.titulo)
        registros.append({"n": i, "id": p.id, "titulo": p.titulo, "categoria": cat, "preco": p.preco,
                          "preco_de": p.preco_de, "desconto": round(p.desconto, 3), "a_partir": p.preco_max > p.preco * 1.02,
                          "nota": p.nota, "vendas": p.vendas, "comissao": p.comissao, "loja": p.loja,
                          "loja_oficial": p.loja_oficial, "foto": foto,
                          "pagina": p.link_produto})  # página do produto, sem afiliado: para o admin olhar
        md.append(f"{i}. **{p.titulo}** ({cat})  \n   de {brl(p.preco_de)} por **{brl(p.preco)}**"
                  f"{' (a partir de)' if registros[-1]['a_partir'] else ''} · {p.desconto * 100:.0f}% · ⭐ {p.nota:.1f} · "
                  f"{p.vendas} vendidos · comissão {p.comissao * 100:.0f}% · {p.loja}")
    (saida / "lista.json").write_text(json.dumps(registros, ensure_ascii=False, indent=1))
    (saida / "lista.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))

    if MANDAR_LINKS and os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_ADMIN_CHAT_ID"):
        linhas = [f"🛍️ <b>Lista de promoções · {nicho.nome()}</b> (nada foi postado)",
                  "Desconto informado pela Shopee; confira antes de publicar.", ""]
        for r, link in zip(registros, links):
            linhas.append(f"{r['n']}. {html.escape(r['titulo'][:60])}\n{brl(r['preco'])} · {link}")
        tg = Telegram(os.environ["TELEGRAM_BOT_TOKEN"])
        texto = "\n".join(linhas)
        for k in range(0, len(texto), 3900):
            tg.enviar_texto(os.environ["TELEGRAM_ADMIN_CHAT_ID"], texto[k:k + 3900], html=True)
    return None


if __name__ == "__main__":
    erro = main()
    if erro:
        print(erro)
    sys.exit(1 if erro else 0)
