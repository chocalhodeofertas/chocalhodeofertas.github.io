"""Links oficiais (meli.la) pelo Linkbuilder do painel de afiliados, em lote.

1. Uma vez por dia, o bot manda no privado um bloco com as URLs das melhores
   ofertas que ainda não têm link oficial.
2. Você cola o bloco no Linkbuilder, clica em Gerar e manda os links de volta.
3. O bot associa os links na mesma ordem e guarda para sempre.
"""
import html
import json
import re

LINKBUILDER = "https://www.mercadolivre.com.br/afiliados/linkbuilder"
RE_MELI = re.compile(r"https?://meli\.la/[A-Za-z0-9]+")


def url_linkbuilder(item_id):
    """Endereço de anúncio, que é o formato que o Linkbuilder aceita."""
    return f"https://produto.mercadolivre.com.br/MLB-{item_id[3:]}-produto-_JM"


def prioridade(oferta, posicao=None, agora=None):
    from .ofertas import pontuacao

    return pontuacao(oferta, posicao, agora)


def _chave_do_lote(estado, agora):
    """Ordem em que os produtos sem link entram no lote (a mesma que a página da fila mostra)."""
    from . import espelho, tendencias
    from . import estado as est

    pos = {pid: d.get("pos") for pid, d in estado.get("descobertos", {}).items()}

    def chave(x):
        o = x[0]
        peso = prioridade(o, pos.get(o.id), agora)
        if espelho.eh_do_espelho(estado, o.id):
            peso *= 1.5   # candidato de canal vale só 48 h: precisa do link logo
        if tendencias.em_alta(estado, o.titulo):
            peso *= tendencias.PESO_LOTE   # 09/12: o que as pessoas estão buscando no ML sobe no lote
        if est.repetido(estado, o.titulo, agora, 7, o.preco):
            peso *= 0.4   # parecido com algo postado na semana: não sairia agora de qualquer jeito
        return peso

    return chave


def resumo_fila(estado, sem_link, agora, n=25):
    """Retrato dos produtos aprovados que esperam o link oficial, na ordem do lote, para a página da fila."""
    from . import espelho

    no_lote = set((estado.get("lote") or {}).get("ids") or [])
    itens, vistos = [], set()
    for o, item in sorted(sem_link, key=_chave_do_lote(estado, agora), reverse=True):
        if o.id in vistos or o.id in estado["links"] or not item:
            continue
        vistos.add(o.id)
        if len(itens) < n:
            itens.append({"id": o.id, "titulo": (o.titulo or "")[:80], "preco": o.preco,
                          "desconto": round(getattr(o, "desconto", 0) or 0, 3),
                          "espelho": bool(espelho.eh_do_espelho(estado, o.id)), "no_lote": o.id in no_lote})
    return {"em": agora.isoformat(timespec="minutes"), "total": len(vistos), "itens": itens}


# Reputação (decisão do Leonardo, 17/11): vendedor vermelho ou laranja não entra no lote. O bot troca pelo anúncio
# de outro vendedor do mesmo catálogo com preço até 5% maior; sem alternativa, o produto fica de fora.
# Amarelo, verde e "sem cor" (conta nova) entram normalmente.
REPUTACAO_RUIM = ("1_red", "2_orange")
TROCA_ATE = 1.05
REPUTACAO_DIAS = 3  # quanto tempo a cor de um vendedor fica guardada


def cor_do_vendedor(estado, ml, seller_id, agora, log=print):
    """Cor da reputação (com cache em estado["reputacao"]). Falha na consulta → None (não barra)."""
    if not seller_id:
        return None
    cache = estado.setdefault("reputacao", {})
    chave = str(seller_id)
    salvo = cache.get(chave)
    hoje = agora.date()
    if salvo:
        from datetime import date

        if (hoje - date.fromisoformat(salvo[1])).days < REPUTACAO_DIAS:
            return salvo[0]
    try:
        cor = ml.reputacao(seller_id)
    except Exception as e:  # noqa: BLE001 — sem saber a cor, não barra
        log(f"Aviso: não consegui ver a reputação do vendedor {seller_id}: {e}")
        return None
    cache[chave] = [cor, hoje.isoformat()]
    return cor


def anuncio_bom(estado, ml, oferta, item, info, agora, log=print):
    """Anúncio para o lote respeitando a reputação: o próprio item, uma troca, ou None (fica de fora)."""
    vendedores = getattr(info, "vendedores", None) or {}
    if not item or ml is None or item not in vendedores:
        return item  # sem dados do vendedor: segue como antes
    if cor_do_vendedor(estado, ml, vendedores[item], agora, log) not in REPUTACAO_RUIM:
        return item
    preco = (info.ativos.get(item) or (None,))[0] or oferta.preco
    for alt, (p, _) in sorted(info.ativos.items(), key=lambda x: x[1][0] or 1e9):
        if alt == item or not p or not preco or p > preco * TROCA_ATE:
            continue
        if cor_do_vendedor(estado, ml, vendedores.get(alt), agora, log) not in REPUTACAO_RUIM:
            log(f"{oferta.id}: vendedor com reputação ruim; lote usa o anúncio {alt} (R$ {p:.2f}).")
            return alt
    log(f"{oferta.id}: vendedor com reputação ruim e sem outro vendedor até 5% mais caro; fora do lote.")
    return None


def montar_lote(estado, sem_link, tamanho, agora, ml=None, infos=None, log=print):
    """sem_link: lista de (oferta, item_id). Grava o lote pendente e devolve as URLs.
    Com ml e infos, aplica a regra de reputação (anuncio_bom) em quem for entrar."""
    escolhidas, vistos = [], set()
    from .ofertas import tipo_produto

    chave = _chave_do_lote(estado, agora)
    por_tipo = {}
    for o, item in sorted(sem_link, key=chave, reverse=True):
        if o.id in vistos or o.id in estado["links"] or not item:
            continue
        tp = tipo_produto(o.titulo)
        if por_tipo.get(tp, 0) >= 2:  # no máximo 2 do mesmo tipo por lote: mais variedade
            continue
        if infos is not None:
            item = anuncio_bom(estado, ml, o, item, infos.get(o.id), agora, log)
            if not item:
                continue
        por_tipo[tp] = por_tipo.get(tp, 0) + 1
        vistos.add(o.id)
        escolhidas.append((o.id, url_linkbuilder(item)))
        if len(escolhidas) >= tamanho:
            break
    if not escolhidas:
        return []
    estado["lote"] = {
        "dia": agora.date().isoformat(),
        "ids": [pid for pid, _ in escolhidas],
        "urls": [u for _, u in escolhidas],
    }
    return [u for _, u in escolhidas]


def conferir_anuncio(estado, pid, info, log=print, procurar=None):
    """O link oficial de um produto de catálogo abre UM anúncio (o que venceu quando o lote foi montado).
    Se esse anúncio não está mais ativo no catálogo (pausado, sem estoque, saiu), o link é descartado:
    o produto volta para a fila do lote com o anúncio que vende agora. Se está ativo, o preço do post
    passa a ser o DESSE anúncio (é ele que a pessoa vai ver ao tocar no link).
    Retorna False quando o link foi descartado.
    procurar(pid, item, total): consulta as páginas seguintes do catálogo quando ele tem mais de 20 anúncios."""
    item = (estado.get("links_item") or {}).get(pid)
    if not item or not info or not getattr(info, "ativos", None) or pid not in estado.get("links", {}):
        return True  # link antigo (sem anúncio anotado) ou catálogo não consultado: segue como antes
    if item not in info.ativos and getattr(info, "total", 0) > len(info.ativos):
        if procurar is None:
            return True  # não dá para saber: não descarta
        try:
            achado = procurar(pid, item, info.total)
        except Exception:  # noqa: BLE001 — sem conferir, mantém o link
            return True
        if achado:
            info.ativos[item] = achado
    if item not in info.ativos:
        del estado["links"][pid]
        del estado["links_item"][pid]
        log(f"{pid}: o anúncio do link oficial ({item}) não está mais ativo; link descartado, volta para o lote.")
        return False
    preco, de = info.ativos[item]
    info.preco, info.preco_original, info.item_id = preco, de, item
    if getattr(info, "envio", None) and item in info.envio:
        info.frete = info.envio[item]  # frete grátis / Full do anúncio que a pessoa vai abrir
    return True


def texto_lote(urls, numero=1, total=1):
    from . import nicho
    dono = "🍼 Chocalho · " if nicho.atual() == nicho.PADRAO and nicho.extras() else ""  # o Moraconchê já sai com o nome
    return (
        f"🔗 <b>{dono}Lote {numero} de até {total} hoje: {len(urls)} ofertas sem link oficial</b>\n\n"
        f"1. Toque no bloco abaixo para copiar\n"
        f'2. Abra o <a href="{LINKBUILDER}">Linkbuilder</a>, cole e toque em <b>Gerar</b>\n'
        f"3. Copie todos os links gerados e mande aqui, numa mensagem só{_dica_prefixo()}\n"
        f"(sem tempo para este? mande <b>pular</b> e a vez passa para o outro nicho)\n\n"
        f"<pre>{html.escape(chr(10).join(urls))}</pre>"
    )


# O Linkbuilder não gera link para anúncio pausado: põe este aviso no lugar dele, na mesma posição da lista.
RE_PAUSADO = re.compile(r"produto pausado", re.IGNORECASE)


def _itens_da_resposta(texto):
    """Links e avisos de pausado na ordem em que vieram: cada um ocupa a vaga de um produto (None = sem link)."""
    itens = []
    for linha in (texto or "").splitlines():
        achados = RE_MELI.findall(linha)
        if achados:
            itens.extend(achados)
        elif RE_PAUSADO.search(linha):
            itens.append(None)
    return itens


def aplicar_resposta(estado, texto):
    """Associa os meli.la do texto ao lote pendente. Retorna (ok, mensagem).
    Aviso de "produto pausado" do Linkbuilder ocupa a vaga do link: esse produto fica sem link e volta num próximo lote."""
    links = _itens_da_resposta(texto)
    lote = estado.get("lote")
    extra = estado.get("lote_extra")
    if not links:
        return False, None
    if extra and len(links) == len(extra["ids"]) and not (lote and len(links) == len(lote["ids"])):
        for pid, link in zip(extra["ids"], links):
            if link:
                estado["links"][pid] = link
        estado["lote_extra"] = None
        return True, f"✅ {sum(1 for x in links if x)} links da sua busca salvos! Entram no canal nas próximas rodadas." + _nota_pausados(links)
    if not lote:
        return False, "Recebi links, mas não há nenhum lote pendente."
    if len(links) != len(lote["ids"]):
        return False, (
            f"⚠️ Recebi {len(links)} links (contando os avisos de pausado), mas o lote tem {len(lote['ids'])} produtos. "
            "Para não trocar um produto pelo outro, não salvei nada. "
            "Gere de novo com o bloco inteiro e mande todos os links juntos."
        )
    anuncios = estado.setdefault("links_item", {})
    for pid, link, url in zip(lote["ids"], links, lote.get("urls") or [None] * len(links)):
        if not link:
            continue  # anúncio pausado: sem link, o produto pode voltar num próximo lote (com o anúncio da vez)
        estado["links"][pid] = link
        m = re.search(r"MLB-(\d+)", url or "")
        if m:
            anuncios[pid] = "MLB" + m.group(1)  # o link oficial abre este anúncio (não o catálogo inteiro)
    estado["lote"] = None
    return True, (f"✅ {sum(1 for x in links if x)} links oficiais salvos ({len(estado['links'])} no total)! "
                  "Começo a postar nas próximas rodadas. Se ainda houver lote hoje, ele chega em até 20 min."
                  + _nota_pausados(links))


def _nota_pausados(links):
    n = sum(1 for x in links if not x)
    if not n:
        return ""
    return f"\n⏸️ {n} {'anúncio pausado ficou' if n == 1 else 'anúncios pausados ficaram'} sem link."


def _dica_prefixo():
    """01/12: com um lote pendente por vez (`vez_de_mandar`), a resposta não precisa mais do prefixo do nicho."""
    return ""


def _nichos_ligados():
    from . import nicho
    return [nicho.PADRAO] + nicho.extras()


def _ler_estado_de(n):
    from . import nicho
    arq = nicho.RAIZ / "data" / ("estado.json" if n == nicho.PADRAO else f"{n}/estado.json")
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pendente_hoje(e, hoje):
    """Lote do Linkbuilder esperando resposta hoje (lote de outro dia não segura mais nada)."""
    lote = (e or {}).get("lote") or {}
    return bool(lote.get("ids")) and lote.get("dia") == hoje


def vez_de_mandar(estado, hoje, ler=_ler_estado_de):
    """01/12 (pedido do Leonardo): um lote pendente por vez entre TODOS os nichos, para a resposta com os links nunca
    cair no nicho errado. Devolve None se este nicho pode mandar agora, ou o nome do nicho que segura a vez.
    Revezamento: se outro nicho também está esperando a vez (`lote_quer`) e este mandou por último, cede a vez."""
    from . import nicho
    meu = estado.get("lote_ultimo") or ""
    for n in _nichos_ligados():
        if n == nicho.atual():
            continue
        e = ler(n)
        if not e:
            continue
        if pendente_hoje(e, hoje):
            return nicho.NOMES.get(n, n)
        if e.get("lote_quer") and (e.get("lote_ultimo") or "") < meu:
            return nicho.NOMES.get(n, n)
    return None


def pular(estado):
    """Comando "pular": descarta o lote pendente deste nicho (os produtos podem voltar num próximo lote) e passa a vez."""
    if not (estado.get("lote") or {}).get("ids"):
        return None
    n = len(estado["lote"]["ids"])
    estado["lote"] = None
    return f"⏭️ Pulei o lote ({n} produtos). A vez passa para o outro nicho; estes produtos podem voltar num próximo lote."
