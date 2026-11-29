"""Prévia dos estilos de copy (29/11) SÓ para o admin, com as ofertas que já saíram hoje no canal.

Não posta nada, não grava estado e não abre link nenhum (o link do exemplo vira "(link da oferta)").
Para cada oferta: as frases de cada estilo que vale para ela + o post completo do WhatsApp com um estilo sorteado.
Uso: python -m tools.previa_estilos [quantas]   (padrão 8)
"""
import os
import random
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from bot import estado as est
from bot import mensagens, nicho
from bot.ofertas import Oferta, tipo_produto
from bot.telegram import Telegram

os.environ["COPY_ESTILOS"] = "1"
agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
estado = est.carregar(nicho.caminho("estado.json"))
quantas = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].strip().isdigit() else 8


def para_oferta(p):
    de = p.get("de")
    o = Oferta(id=p["id"], titulo=p.get("titulo") or "", preco=float(p["preco"]), preco_de=de,
               desconto=(1 - p["preco"] / de) if de else 0.0, abaixo_do_habitual=None, menor_preco_historico=False,
               link="(link da oferta)", imagem=None, categoria=p.get("categoria") or "")
    o.loja = p.get("loja") or "ml"
    o.nota, o.vendas = p.get("nota") or 0, p.get("vendas") or 0
    o.selo_dias = p.get("selo")
    o.preco_normal = p.get("normal")
    o.a_partir = bool(p.get("a_partir"))
    o.cupom = None
    o.link_wa = o.link
    return o


itens = (estado.get("posts_dia") or {}).get("itens") or []
ofertas = [para_oferta(p) for p in reversed(itens) if p.get("preco")]
# Mais estilos possíveis primeiro, um por tipo de produto, para a prévia mostrar a variedade
ofertas.sort(key=lambda o: -len(mensagens.estilos_possiveis(o, agora)))
escolhidas, tipos = [], set()
for o in ofertas:
    tp = tipo_produto(o.titulo) or o.titulo.split()[0].lower()
    if tp not in tipos:
        escolhidas.append(o)
        tipos.add(tp)
    if len(escolhidas) == quantas:
        break

tg = Telegram(os.environ["TELEGRAM_BOT_TOKEN"])
admin = os.environ["TELEGRAM_ADMIN_CHAT_ID"]
rng = random.Random()
tg.enviar_texto(admin, f"✍️ PRÉVIA DOS ESTILOS DE COPY · {len(escolhidas)} ofertas de hoje (nada foi postado)\n\n"
                "Cada estilo só aparece quando o dado é verdadeiro para aquela oferta. "
                "Embaixo de cada uma, um post completo do WhatsApp com um estilo sorteado.")
for o in escolhidas:
    linhas = [f"🛒 {mensagens._titulo_curto(o.titulo, 80)}", ""]
    for e in mensagens.estilos_possiveis(o, agora):
        frases = mensagens.frases_estilo(o, e, agora) if e != "padrao" else [mensagens._abertura_padrao(o, rng)]
        linhas.append(f"• {mensagens.NOME_ESTILO[e]}: {frases[0]}")
        linhas += [f"   ou: {f}" for f in frases[1:3]]
    linhas += ["", "— Post completo (WhatsApp) —", "", mensagens.montar_whatsapp(o, rng)]
    texto = "\n".join(linhas)
    print(texto, "\n=====")
    tg.enviar_texto(admin, texto)
