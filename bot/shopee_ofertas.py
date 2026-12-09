"""Ofertas da Shopee: escolhe, monta e posta (por cima das do Mercado Livre).

Regras combinadas:
- só a API oficial; link de afiliado gerado pela própria Shopee, sem alteração,
  com uma etiqueta por canal (telegram / whatsapp) para medir as vendas;
- só o preço final ("Por R$ X" ou "A partir de R$ X" quando há opções de preço).
  O "de" da Shopee é o vendedor que define, então não é usado. O bot guarda o
  histórico de preços e só mostra "de/por" quando ele mesmo viu o preço cair;
- nota a partir de 4,7, mais de 500 vendidos, comissão a partir de 5%;
- mesmos filtros do Mercado Livre (NBCAL, idade, fora do nicho etc.).
"""
import math
import os
import random
import re
from datetime import datetime, timedelta

from . import estado as est
from . import foto
from . import grafico, horario, mensagens, nicho, resumos, sazonal, tendencias, vitrine, whatsapp
from .filtros import fora_da_faixa, motivo_bloqueio, normalizar
from .ofertas import (Oferta, tipo_produto, tipos_do_dia, priorizar_tipos_novos, equilibrar_categorias, vagas_da_rodada,
                      contar_tipos_do_dia, cabe_no_dia, tipo_chave)
from .shopee import MAIS_VENDIDOS, Shopee, ShopeeErro
from .telegram import TelegramErro

TERMOS = [
    "bebê", "infantil", "brinquedo educativo", "brinquedo montessori", "body bebê", "roupa infantil",
    "mochila infantil", "lancheira infantil", "banheira bebê", "kit higiene bebê", "fralda",
    "lenço umedecido", "tapete atividades bebê", "mordedor bebê", "babador", "naninha", "enxoval bebê",
    "pijama infantil", "tênis infantil", "sandália infantil", "kit escolar infantil", "livro infantil",
    "fantasia infantil", "quebra cabeça infantil", "blocos de montar", "boneca", "carrinho brinquedo",
    "massinha de modelar", "piscina de bolinhas", "cadeirinha alimentação", "copo transição",
    "pratinho infantil", "toalha de banho infantil", "protetor de berço", "ninho redutor",
]
TERMOS_POR_RODADA = 3
# Categorias infantis da Shopee (mais vendidos de cada uma, sem palavra-chave). Uma dupla por rodada,
# passando pelas 3 primeiras páginas: dá a volta completa em ~6 horas.
CATEGORIAS = [
    (100683, "fraldas e troca"), (100684, "brinquedos"), (100678, "banho e higiene"), (100692, "calçados infantis"),
    (100689, "acessórios infantis"), (100690, "roupa infantil"), (100632, "mãe e bebê"), (100691, "roupa infantil"),
    (100112, "bonecas"), (100693, "calçados infantis"), (100633, "moda infantil"), (100777, "livros"),
]
CATEGORIAS_POR_RODADA = 2
PAGINAS_CATEGORIA = 3
NOTA_MIN, VENDAS_MIN, COMISSAO_MIN = 4.7, 500, 0.03  # 3%: a base da Shopee (decisão do Leonardo, 17/11)
VENDAS_MIN_ESPELHO = 200  # produto que veio de um canal de ofertas (alguém já escolheu)
QUEDA_MIN = 0.10  # "de/por" só se o próprio bot viu o preço 10% mais alto nos últimos 30 dias

_CATEGORIAS = [
    ("fralda", r"\b(fralda|lenco umedecido|lencos umedecidos)"),
    ("higiene", r"\b(banheira|higiene|escova|shampoo|sabonete|toalha|cortador de unha|aparador de unha|fio dental)"),
    ("escola", r"\b(mochila|lancheira|estojo|escolar|caderno|lapis)"),
    ("livro", r"\b(livro|historinhas?)\b"),
    ("festa", r"\b(fantasia|festa|aniversario|lembrancinha)"),
    ("alimentacao", r"\b(prato|pratinho|copo|talher|babador|cadeirinha de alimentacao|cadeira de alimentacao)"),
    ("quarto", r"\b(berco|ninho|naninha|travesseiro|lencol|protetor de berco|abajur|mosquiteiro)"),
    ("passeio", r"\b(carrinho de bebe|canguru|sling|bolsa maternidade|cadeirinha auto)"),
    # brinquedo "forte" antes de roupa: "conjunto de peças para montar" não é conjunto de roupa (30/11)
    ("brinquedo", r"\b(brinquedo|para montar|de montar|blocos? de montar|lego|quebra.?cabeca)"),
    ("roupa", r"\b(body|bodies|pijama|camiseta|calca|vestido|conjunto|meias?\b|tenis|sandalia|sapato|macacao|roupas?\b)"),
    ("brinquedo", r"\b(brinquedo|boneca|blocos?|quebra.?cabeca|massinha|pelucia|carrinho|jogo|montessori|"
                  r"educativo|chocalho|mordedor|tapete)"),
]
_CATEGORIAS = [(c, re.compile(p)) for c, p in _CATEGORIAS]


def _termos():
    return nicho.config("termos_shopee") or TERMOS


def _categorias():
    cats = nicho.config("categorias_shopee")
    return CATEGORIAS if cats is None else cats


_CATS_NICHO = {}


def _categorias_titulo():
    """Padrões de categoria pelo título: os do Chocalho, ou os do nicho (compilados uma vez)."""
    lista = nicho.config("categorias_titulo")
    if not lista:
        return _CATEGORIAS
    n = nicho.atual()
    if n not in _CATS_NICHO:
        _CATS_NICHO[n] = [(c, re.compile(p)) for c, p in lista]
    return _CATS_NICHO[n]


def categoria_do_titulo(titulo):
    """Categoria pelo que o produto é (núcleo do título) e, se ele não disser, pelo título inteiro."""
    from .filtros import NAO_E_ROUPA, nucleo, primeiro_no_nucleo
    t = normalizar(titulo)
    n = nucleo(titulo)
    # no núcleo vale a palavra que aparece primeiro ("Sapatilha Infantil ... Boneca" é calçado, não brinquedo)
    achados = [(m, cat) for cat, padrao in _categorias_titulo() for m in [padrao.search(n)]
               if m and not (cat == "roupa" and re.search(NAO_E_ROUPA, t))]
    if achados:
        return primeiro_no_nucleo(achados)
    for cat, padrao in _categorias_titulo():
        if padrao.search(t) and not (cat == "roupa" and re.search(NAO_E_ROUPA, t)):
            return cat
    return ""


def _estado(estado):
    s = estado.setdefault("shopee", {})
    s.setdefault("postados", {})
    s.setdefault("termo", 0)
    s.setdefault("hora", [])
    return s


def posts_hoje(estado, agora, copias=False):
    """Posts da Shopee hoje. copias=False: só as NOSSAS (a cota de 50); copias=True: só as copiadas dos canais.
    "shopee" no histórico do dia é o total (página de números); "copias" é a parte copiada."""
    h = estado.get("hist_dia", {}).get(agora.date().isoformat(), {})
    return h.get("copias", 0) if copias else h.get("shopee", 0) - h.get("copias", 0)


def posts_ultima_hora(estado, agora, copias=False):
    lista = _estado(estado).setdefault("hora_copias", []) if copias else _estado(estado)["hora"]
    return sum(1 for q in lista if (agora - datetime.fromisoformat(q)).total_seconds() < 3600)


# Cópias dos canais de ofertas (decisão do Leonardo, 25/11): cota PRÓPRIA, fora das 50 ofertas da Shopee do bot,
# para não competirem. ESPELHO_MAX_DIA no ciclo.yml: 100 enquanto o ML está bloqueado (todas da Shopee, porque
# oferta copiada do ML também depende do preço da API do ML), 50 quando o ML voltar.
def vagas_copias(cfg, estado, agora):
    max_dia = int(os.environ.get("ESPELHO_MAX_DIA") or 50)
    max_hora = int(os.environ.get("ESPELHO_MAX_HORA") or 8)
    max_rodada = int(os.environ.get("ESPELHO_MAX_RODADA") or 3)
    return vagas_da_rodada(agora, max_rodada, max_hora, max_dia, posts_ultima_hora(estado, agora, True),
                           posts_hoje(estado, agora, True), cfg.hora_inicio, cfg.hora_fim)


def preco_de_pelo_historico(estado, pid, preco, agora):
    """Maior preço que o próprio bot viu nos últimos 30 dias, se for bem acima do atual."""
    hist = (estado.get("precos", {}).get(pid) or {}).get("historico") or []
    corte = (agora.date() - timedelta(days=30)).isoformat()
    vistos = [p for d, p in hist if d >= corte]
    if not vistos:
        return None
    maior = max(vistos)
    return maior if preco <= maior * (1 - QUEDA_MIN) else None


def aprovado(p, vendas_min=VENDAS_MIN):
    """Motivo para não usar o produto (ou None)."""
    if p.nota < NOTA_MIN:
        return "nota baixa"
    if p.vendas < vendas_min:
        return "poucas vendas"
    if p.comissao < COMISSAO_MIN:
        return "comissão baixa"
    if not p.preco or not p.link:
        return "sem preço ou link"
    return motivo_bloqueio(p.titulo) or fora_da_faixa(p.titulo, "", nicho.config("regra", "infantil"))


def pontos(p, estado=None, agora=None):
    base = math.log10(max(p.vendas, 1)) * p.nota * (1.2 if p.loja_oficial else 1.0) * (1 + p.comissao)
    if estado is not None and agora is not None:
        from .ofertas import DIAS_HIST_MIN
        tipico, dias = est.preco_tipico(estado, p.id, agora)
        if tipico and dias >= DIAS_HIST_MIN:
            queda = 1 - p.preco / tipico
            base *= 1.3 if queda >= 0.10 else 1.0
    if agora is not None:
        if nicho.config("sazonal", True):
            base *= sazonal.peso(p.titulo, agora, categoria_do_titulo(p.titulo))  # produto da época sobe um pouco
    return base


ACOMPANHAR_POR_RODADA = 15
DIAS_ACOMPANHAR = 30


def acompanhar(shp, estado, agora, log=print, limite=ACOMPANHAR_POR_RODADA):
    """Confere o preço dos produtos bons já vistos (os que demoram mais sem conferir vão primeiro),
    para o histórico não depender de o produto cair de novo na busca."""
    s = _estado(estado)
    acomp = s.setdefault("acompanhados", {})
    hoje = agora.date().isoformat()
    for pid in [k for k, v in acomp.items() if v.get("ate", "") < hoje]:
        del acomp[pid]
    fila = sorted(acomp, key=lambda k: acomp[k].get("visto", ""))[:limite]
    from .ofertas import DIAS_HIST_MIN
    caiu = []
    for pid in fila:
        try:
            p = shp.item(pid[3:])
        except ShopeeErro as e:
            log(f"Shopee: não consegui conferir {pid}: {e}")
            break
        acomp[pid]["visto"] = agora.isoformat(timespec="minutes")
        if p is None:
            del acomp[pid]
            continue
        est.registrar_preco(estado, p.id, p.preco, agora)
        tipico, dias = est.preco_tipico(estado, p.id, agora)
        if tipico and dias >= DIAS_HIST_MIN and p.preco <= tipico * 0.90 and not aprovado(p):
            caiu.append(p)  # caiu de verdade: vira candidato mesmo fora da busca desta rodada
    return caiu


ESPELHO_POR_RODADA = 15
ESPELHO_APROVADOS_RODADA = 10  # cópias já aprovadas reconferidas por rodada (seguem na disputa pela vaga)


def do_espelho(shp, estado, agora, ja=(), log=print, limite=ESPELHO_POR_RODADA):
    """Produtos da Shopee vistos nos canais de ofertas: confere pela API oficial e aplica as nossas regras."""
    from . import espelho
    from .ofertas import parecido
    e = espelho._estado(estado)
    saida = []
    # Nomes vindos de links que não abriram: procura pela API oficial e só aceita produto bem parecido
    for titulo, reg in list(espelho.titulos_shopee(estado, agora).items())[:limite]:
        try:
            achados = shp.buscar(titulo, ordem=MAIS_VENDIDOS, limite=5)
        except ShopeeErro as erro:
            log(f"Shopee: busca do espelho falhou: {erro}")
            break
        par = next((p for p in achados if parecido(titulo, p.titulo)), None)
        if par is None:
            reg["fora"] = "não achei na API"
            continue
        reg["fora"] = "resolvido"
        e["shopee"].setdefault(par.id, {"ate": reg["ate"], "fonte": reg.get("fonte")})
    # 01/12: antes pegava os 15 PRIMEIROS da lista (os mais antigos), inclusive os já recusados ou já postados, e
    # parava aí: os mesmos 15 ocupavam as vagas por 48 h e ~500 produtos copiados nunca eram conferidos (só 10 a 16
    # cópias por dia). Agora: só os que ainda podem sair; os nunca conferidos primeiro (até `limite`), depois os já
    # aprovados que esperam vaga (até ESPELHO_APROVADOS_RODADA), para seguirem na disputa.
    s = _estado(estado)
    postados, aprovados = s.get("postados", {}), s.get("acompanhados", {})
    vivos = [pid for pid in espelho.ids_shopee(estado, agora, ja)
             if not (e["shopee"].get(pid) or {}).get("fora") and pid not in postados]
    novos = [pid for pid in vivos if pid not in aprovados][::-1][:limite]  # os mais recentes primeiro
    velhos = [pid for pid in vivos if pid in aprovados][:ESPELHO_APROVADOS_RODADA]
    for pid in novos + velhos:
        reg = e["shopee"].get(pid) or {}
        try:
            p = shp.item(pid[3:])
        except ShopeeErro as erro:
            log(f"Shopee: não consegui conferir {pid} do espelho: {erro}")
            break
        if p is None:
            reg["fora"] = "sumiu"
            continue
        est.registrar_preco(estado, p.id, p.preco, agora)
        motivo = aprovado(p, VENDAS_MIN_ESPELHO)
        if motivo:
            reg["fora"] = motivo
            log(f"Shopee (espelho): {pid} fora: {motivo}")
            continue
        _marcar_acompanhado(estado, p, agora)
        saida.append(p)
    return saida


def _marcar_acompanhado(estado, p, agora):
    acomp = _estado(estado).setdefault("acompanhados", {})
    reg = acomp.setdefault(p.id, {})
    reg["ate"] = (agora + timedelta(days=DIAS_ACOMPANHAR)).date().isoformat()
    reg["visto"] = agora.isoformat(timespec="minutes")


def buscar_candidatos(shp, estado, agora, repost_dias=3, log=print, termos=None):
    s = _estado(estado)
    auto = termos is None
    if auto:
        todos = _termos()
        i = s["termo"] % len(todos)
        termos = (todos + todos)[i:i + TERMOS_POR_RODADA]
        s["termo"] = (i + TERMOS_POR_RODADA) % len(todos)
        # uma palavra-chave da época por rodada, em rodízio (só nos nichos com calendário)
        da_epoca = sazonal.termos_shopee(agora) if nicho.config("sazonal", True) else []
        if da_epoca:
            k = s.get("termo_epoca", 0) % len(da_epoca)
            if da_epoca[k] not in termos:
                termos = termos + [da_epoca[k]]
            s["termo_epoca"] = (k + 1) % len(da_epoca)
        # 09/12: uma busca em alta no ML por rodada (tendencias.py)
        em_alta = tendencias.termo_da_rodada(estado)
        if em_alta and em_alta not in termos:
            termos = termos + [em_alta]
    achados = {}
    for termo in termos:
        try:
            for p in shp.buscar(termo, ordem=MAIS_VENDIDOS, limite=50):
                achados.setdefault(p.id, p)
        except ShopeeErro as e:
            log(f"Shopee: busca '{termo}' falhou: {e}")
    nomes_cat = []
    if auto:
        k = s.get("cat", 0)
        cats = _categorias()
        total = len(cats) * PAGINAS_CATEGORIA
        for j in range(CATEGORIAS_POR_RODADA if cats else 0):
            idx = (k + j) % total
            cid, nome = cats[idx % len(cats)]
            pagina = idx // len(cats) + 1
            try:
                for p in shp.buscar("", ordem=MAIS_VENDIDOS, pagina=pagina, limite=50, categoria=cid):
                    achados.setdefault(p.id, p)
                nomes_cat.append(f"{nome} p{pagina}")
            except ShopeeErro as e:
                log(f"Shopee: categoria '{nome}' falhou: {e}")
        if cats:
            s["cat"] = (k + CATEGORIAS_POR_RODADA) % total
    corte = agora - timedelta(days=repost_dias)
    bons = []
    for p in achados.values():
        est.registrar_preco(estado, p.id, p.preco, agora)
        quando = s["postados"].get(p.id)
        if quando and datetime.fromisoformat(quando) > corte:
            continue
        if not aprovado(p):
            _marcar_acompanhado(estado, p, agora)
            bons.append(p)
    bons.sort(key=lambda p: pontos(p, estado, agora), reverse=True)
    log(f"Shopee: {len(achados)} produtos vistos ({', '.join(list(termos) + nomes_cat)}), {len(bons)} aprovados.")
    return bons


def para_oferta(p, estado, agora, link_tg=None, link_wa=None):
    preco_de = preco_de_pelo_historico(estado, p.id, p.preco, agora)
    o = Oferta(id=p.id, titulo=p.titulo, preco=p.preco, preco_de=preco_de,
               desconto=(1 - p.preco / preco_de) if preco_de else 0.0, abaixo_do_habitual=None,
               menor_preco_historico=False, link=link_tg or p.link, imagem=p.imagem,
               categoria=categoria_do_titulo(p.titulo))
    o.loja = "shopee"
    from .ofertas import selo_menor_preco
    o.selo_dias = selo_menor_preco(estado, p.id, p.preco, agora)
    o.a_partir = bool(p.preco_max and p.preco_max > p.preco * 1.02)
    o.link_wa = link_wa or link_tg or p.link
    o.nota, o.vendas = p.nota, p.vendas
    o.cupom = None
    return o


def espelho_fonte(estado, pid):
    from .espelho import fonte
    return fonte(estado, pid)


def links(shp, p, log=print):
    """Link de afiliado da própria Shopee, com etiqueta por canal. Sem a API, usa o offerLink."""
    origem = p.link_produto or p.link
    saida = {}
    for canal in ("telegram", "whatsapp"):
        try:
            saida[canal] = shp.link_curto(origem, [nicho.etiqueta(canal)]) or p.link
        except ShopeeErro as e:
            log(f"Shopee: link com etiqueta falhou ({e}); usando o link padrão.")
            saida[canal] = p.link
    return saida["telegram"], saida["whatsapp"]


def link_site(shp, p, log=print):
    """Link de afiliado com a etiqueta "site", para medir as vendas que vêm da página."""
    try:
        return shp.link_curto(p.link_produto or p.link, [nicho.etiqueta("site")])
    except ShopeeErro as e:
        log(f"Shopee: link do site falhou ({e}).")
        return None


def rodar(cfg, tg, estado, agora, rng=random, esperar=None, log=print, shp=None):
    """Posta ofertas da Shopee no canal (limite próprio) e manda para a fila do WhatsApp."""
    if os.environ.get("SHOPEE_ATIVO") != "1":
        return []
    if not horario.ativo(agora, cfg.hora_inicio, cfg.hora_fim):
        return []
    try:
        shp = shp or Shopee(os.environ.get("SHOPEE_APP_ID"), os.environ.get("SHOPEE_SECRET"))
    except ShopeeErro as e:
        log(f"Shopee desligada: {e}")
        return []
    max_dia = int(os.environ.get("SHOPEE_MAX_DIA") or 50)
    max_hora = int(os.environ.get("SHOPEE_MAX_HORA") or 4)
    max_rodada = int(os.environ.get("SHOPEE_MAX_RODADA") or 2)
    s = _estado(estado)
    for chave in ("hora", "hora_copias"):
        s[chave] = [q for q in s.setdefault(chave, []) if (agora - datetime.fromisoformat(q)).total_seconds() < 3600]
    vagas = vagas_da_rodada(agora, max_rodada, max_hora, max_dia, posts_ultima_hora(estado, agora),
                            posts_hoje(estado, agora), cfg.hora_inicio, cfg.hora_fim)
    vagas_cop = vagas_copias(cfg, estado, agora)
    candidatos = buscar_candidatos(shp, estado, agora, cfg.repost_dias, log)
    try:
        corte = agora - timedelta(days=cfg.repost_dias)
        ja = {p.id for p in candidatos}
        for p in acompanhar(shp, estado, agora, log) + do_espelho(shp, estado, agora, ja, log):
            quando = s["postados"].get(p.id)
            if p.id not in ja and not (quando and datetime.fromisoformat(quando) > corte):
                candidatos.append(p)
                ja.add(p.id)
        candidatos.sort(key=lambda p: pontos(p, estado, agora), reverse=True)
    except Exception as e:  # noqa: BLE001 — acompanhar nunca atrapalha os posts
        log(f"Shopee: acompanhamento falhou: {type(e).__name__}: {e}")
    if not (vagas or vagas_cop) or not candidatos:
        return []
    hoje = agora.date().isoformat()
    tipos = s.setdefault("tipos", {})
    for d in [d for d in tipos if d != hoje]:
        del tipos[d]
    tipos.setdefault(hoje, [])
    tipos_hoje = tipos_do_dia(estado, agora)
    contagem_tipos = contar_tipos_do_dia(estado, agora)
    enviadas = []
    feitas = {False: 0, True: 0}  # quantas nossas / copiadas saíram nesta rodada
    limite = {False: vagas, True: vagas_cop}
    for p in equilibrar_categorias(priorizar_tipos_novos(candidatos, estado, agora), estado, agora,
                                   categoria=lambda p: ""):
        if feitas[False] >= vagas and feitas[True] >= vagas_cop:
            break
        copia = bool(espelho_fonte(estado, p.id))
        if feitas[copia] >= limite[copia]:
            continue  # a cota desta fila (nossas ou copiadas) acabou nesta rodada; a outra segue
        tp = tipo_produto(p.titulo)
        if not cabe_no_dia(contagem_tipos, p.titulo):
            continue  # limite do tipo no dia (1; fralda até 8; outros itens de reposição até 5)
        rep = foto.checar(estado, p.id, p.titulo, p.preco, p.imagem, agora, cfg.repost_dias, log=log)
        if rep and rep["bloqueado"]:
            continue  # mesmo produto (de outro vendedor ou do ML) já saiu nos últimos dias e não baixou 10%
        if enviadas and esperar:
            esperar(rng.uniform(cfg.intervalo_min, max(cfg.intervalo_max, cfg.intervalo_min)) * 60)
        link_tg, link_wa = links(shp, p, log)
        o = para_oferta(p, estado, agora, link_tg, link_wa)
        o.repeticao = rep
        try:
            grafico.enviar_oferta(tg, cfg.canal, mensagens.montar_telegram(o, rng), o, estado, agora, log)
        except TelegramErro as e:
            log(f"Erro ao postar {o.id} (Shopee) no canal: {e}")
            continue
        whatsapp.enfileirar_oferta(o, mensagens.montar_whatsapp(o, rng), agora, loja="shopee")
        resumos.registrar(estado, o, agora, "shopee")
        try:
            from . import comandos
            comandos.alertar_oferta_forte(tg, cfg, estado, o, agora, "shopee")
            comandos.avisar_repeticao(tg, cfg, o, "shopee", log)
        except Exception:  # noqa: BLE001 — o aviso nunca atrapalha o post
            pass
        canal = espelho_fonte(estado, o.id)
        if canal and getattr(cfg, "admin_chat", ""):
            try:  # avisa você de onde veio a oferta copiada
                tg.enviar_texto(cfg.admin_chat, f"🔁 Shopee: postei uma oferta copiada do canal @{canal}\n"
                                f"{o.titulo[:80]}\n{o.link}")
            except TelegramErro:
                pass
        try:
            vitrine.guardar_shopee(estado, o, link_site(shp, p, log) or link_tg, agora)
        except Exception as e:  # noqa: BLE001 — a página nunca atrapalha os posts
            log(f"Shopee: não guardei {o.id} na página: {type(e).__name__}: {e}")
        s["postados"][o.id] = agora.isoformat(timespec="minutes")
        s.setdefault("titulos", {})[o.id] = {"titulo": o.titulo[:80], "quando": agora.isoformat(timespec="minutes"), "preco": o.preco}
        est.anotar_post(estado, o.id, o.preco, agora, o.titulo)
        s["hora_copias" if copia else "hora"].append(agora.isoformat(timespec="minutes"))
        if copia:
            est.contar_dia(estado, agora, "copias")
        feitas[copia] += 1
        tipos_hoje.add(tp)
        contagem_tipos[tipo_chave(o.titulo)] += 1
        tipos[hoje] = sorted(tipos_hoje)
        est.contar_dia(estado, agora, "shopee")
        est.contar_dia(estado, agora, "posts")
        enviadas.append(o)
        log(f"Postado (Shopee): {o.id} {mensagens.brl(o.preco)} — {o.titulo[:50]}")
    # Limpa postados antigos
    corte = (agora - timedelta(days=30)).isoformat()
    for pid in [k for k, v in s["postados"].items() if v < corte]:
        del s["postados"][pid]
    for pid in [k for k, v in s.get("titulos", {}).items() if v.get("quando", "") < corte]:
        del s["titulos"][pid]
    return enviadas
