"""Buscas em alta no Mercado Livre (09/12, pedido do Leonardo).

A rota /trends/MLB/{categoria} continua liberada mesmo com o bloqueio de 23/11: são as 50 buscas que mais crescem
na categoria (Bebês: "babador bebe", "mordedor bebe", "saco dormir bebe"...). Lidas 1x por dia, limpas (NBCAL,
adulto, termos que não são produto) e usadas em três lugares:
- Shopee: 1 termo em alta por rodada entra na busca, em rodízio (`termo_da_rodada`);
- lote do Linkbuilder: produto cujo título bate com um termo em alta sobe na fila (`em_alta`);
- resumo diário: "🔎 Em alta no ML" com os primeiros termos (ideias de carrossel).
Só muda a ordem e as palavras da busca: o que é oferta continua decidido pelas regras de sempre.
"""
import os
import re

from . import nicho
from .filtros import motivo_bloqueio, normalizar

CATEGORIAS = ("MLB1384", "MLB1132")   # Bebês, Brinquedos e Hobbies (nos outros nichos: ml_raizes)
MAX_TERMOS = 30
PESO_LOTE = 1.3
# buscas que não são produto (ou são de quem vende) e marcas sozinhas
_LIXO = re.compile(r"atacado|fornecedor|meus pedidos|leil|\bsex|oficial|\bloja\b|\bbusca\b|anunciad|reposicao|"
                   r"\bpecas?\b|personalizad|\bpreco\b|\bm2\b|outlet|\bdireto\b|fabrica|joao pessoa|^ver |\bfull\b|"
                   r"locacao|brindes")
# NBCAL além do que o motivo_bloqueio já barra (papinha/cereal/leite ficam fora das buscas e do resumo)
_NBCAL = re.compile(r"mucilon|neston|cereal|papinha|farinha lactea|aptamil|\bnan\b|composto lacteo|leite|formula|"
                    r"mamadeira|chupeta|\bbicos?\b")
_VAZIAS = {"de", "da", "do", "das", "dos", "para", "pra", "com", "e", "a", "o", "em", "kit"}


def ligado():
    return os.environ.get("TENDENCIAS", "1") != "0"


def _categorias():
    raizes = nicho.config("ml_raizes")
    return [c for c, _ in raizes] if raizes else list(CATEGORIAS)


def limpar_termos(termos):
    saida = []
    for t in termos:
        n = re.sub(r"[^a-z0-9 ]", " ", normalizar(t))
        n = re.sub(r"\s+", " ", n).strip()
        palavras = [p for p in n.split() if p not in _VAZIAS]
        if len(palavras) < 2 or sum(len(p) >= 4 for p in palavras) < 1 or _LIXO.search(n):
            continue
        if motivo_bloqueio(n) or _NBCAL.search(n) or n in saida:
            continue
        saida.append(n)
    return saida


def atualizar(ml, estado, agora, log=print):
    """Relê as buscas em alta 1x por dia. Erro na API: fica a lista de ontem."""
    if not ligado() or not ml or not hasattr(ml, "tendencias"):
        return
    t = estado.setdefault("tendencias", {})
    hoje = agora.date().isoformat()
    if t.get("dia") == hoje:
        return
    listas = []
    for cat in _categorias():
        try:
            listas.append(ml.tendencias(cat))
        except Exception as e:  # noqa: BLE001
            log(f"Tendências: não consegui ler {cat}: {type(e).__name__}")
    if not listas:
        return
    # intercala as categorias, na ordem do ML (o 1º de cada uma primeiro)
    juntos = [x for grupo in zip(*[lst + [None] * (50 - len(lst)) for lst in listas]) for x in grupo if x]
    termos = limpar_termos(juntos)[:MAX_TERMOS]
    if termos:
        t.update(dia=hoje, termos=termos, i=t.get("i", 0))
        log(f"Tendências do ML: {len(termos)} buscas em alta ({', '.join(termos[:5])}...).")


def termos(estado):
    return list((estado.get("tendencias") or {}).get("termos") or []) if ligado() else []


def termo_da_rodada(estado):
    """Um termo em alta por rodada, em rodízio (para a busca da Shopee)."""
    lista = termos(estado)
    if not lista:
        return None
    t = estado["tendencias"]
    i = t.get("i", 0) % len(lista)
    t["i"] = i + 1
    return lista[i]


def _raiz(p):
    """Plural simples → singular (babadores → babador, mordedores → mordedor, bonecas → boneca)."""
    if len(p) > 5 and re.search(r"[rzs]es$", p):
        return p[:-2]
    return p[:-1] if len(p) > 4 and p.endswith("s") else p


def em_alta(estado, titulo):
    """Termo em alta que o título contém (todas as palavras do termo, singular ou plural), ou None."""
    lista = termos(estado)
    if not lista or not titulo:
        return None
    palavras = {_raiz(p) for p in re.sub(r"[^a-z0-9 ]", " ", normalizar(titulo)).split()}
    for termo in lista:
        chave = [_raiz(p) for p in termo.split() if p not in _VAZIAS]
        if chave and all(p in palavras for p in chave):
            return termo
    return None
