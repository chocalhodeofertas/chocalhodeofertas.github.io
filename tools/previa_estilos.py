"""Prévia dos estilos de copy (29/11) SÓ para o admin, com as ofertas que já saíram hoje no canal.

Não posta nada, não grava estado e não abre link nenhum (o link do exemplo vira "(link da oferta)").
Para cada oferta: as frases de cada estilo que vale para ela + o post completo do WhatsApp com um estilo sorteado.
Uso: python -m tools.previa_estilos [quantas] [ia|modelos]   (padrão 8; com "ia", mostra também a frase da IA de cada estilo)
"""
import os
import random
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from bot import estado as est
from bot import ia_copy, mensagens, nicho
from bot.ofertas import Oferta, tipo_produto
from bot.telegram import Telegram

os.environ["COPY_ESTILOS"] = "1"
agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
estado = est.carregar(nicho.caminho("estado.json"))
args = " ".join(sys.argv[1:]).split()
quantas = next((int(a) for a in args if a.isdigit()), 8)
com_ia = "ia" in args or "modelos" in args
tres = "modelos" in args  # os três modelos grátis lado a lado
CURTO = {"openai/gpt-oss-120b": "gpt-oss-120b", "qwen/qwen3.8-27b": "qwen3.8-27b", "openai/gpt-oss-20b": "gpt-oss-20b"}
if com_ia:
    os.environ["COPY_IA"] = "1"
    if not os.environ.get("GROQ_API_KEY"):
        sys.exit("Sem o segredo GROQ_API_KEY no GitHub: a prévia da IA não tem como rodar.")
    for modelo, status, resposta in ia_copy.diagnostico():
        print(f"IA teste {modelo}: {status} {resposta}")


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
tg.enviar_texto(admin, f"✍️ PRÉVIA DOS ESTILOS DE COPY{' · 3 MODELOS DE IA' if tres else ' COM IA' if com_ia else ''} · {len(escolhidas)} ofertas de hoje "
                "(nada foi postado)\n\n"
                "Cada estilo só aparece quando o dado é verdadeiro para aquela oferta. "
                "Embaixo de cada uma, um post completo do WhatsApp com um estilo sorteado.")
for o in escolhidas:
    linhas = [f"🛒 {mensagens._titulo_curto(o.titulo, 80)}", ""]
    for e in mensagens.estilos_possiveis(o, agora):
        frases = mensagens.frases_estilo(o, e, agora) if e != "padrao" else [mensagens._abertura_padrao(o, rng)]
        linhas.append(f"• {mensagens.NOME_ESTILO[e]}: {frases[0]}")
        if tres and e in ia_copy.NOMES_ESTILO:
            for modelo, frase, ok in ia_copy.comparar(o, e, mensagens.brl):
                linhas.append(f"   🤖 {CURTO.get(modelo, modelo)}: {frase[:110]}{'' if ok else '  ❌ reprovada'}")
                time.sleep(3)  # o plano grátis limita pedidos por minuto
        elif tres:
            linhas.append("   🤖 IA não usa neste estilo")
        elif com_ia:
            if e in ia_copy.NOMES_ESTILO:
                time.sleep(4)  # o plano grátis limita pedidos por minuto
            ia = ia_copy.chamada(o, e, mensagens.brl, forcar=True) if e in ia_copy.NOMES_ESTILO else None
            if ia:
                linhas.append(f"   🤖 IA: {ia}")
            elif e not in ia_copy.NOMES_ESTILO:
                linhas.append("   🤖 IA: não usa neste estilo")
            else:
                try:
                    time.sleep(4)
                    bruta = ia_copy._pedir(e, ia_copy.fatos(o, e, mensagens.brl), ia_copy._modelos()[0])
                except Exception as erro:  # só diagnóstico da prévia
                    bruta = f"erro {type(erro).__name__}: {str(erro)[:150]}"
                linhas.append(f"   🤖 IA (reprovada, fica o modelo): {bruta[:120]}")
        else:
            linhas += [f"   ou: {f}" for f in frases[1:3]]
    if not tres:
        linhas += ["", "— Post completo (WhatsApp) —", "", mensagens.montar_whatsapp(o, rng)]
    texto = "\n".join(linhas)
    print(texto, "\n=====")
    tg.enviar_texto(admin, texto)
