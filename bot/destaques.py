"""Selo de mais vendido (09/12, pedido do Leonardo).

A API do ML não dá mais preço (23/11), mas o ranking de mais vendidos continua liberado: /highlights/MLB/product/{id}
diz a posição do produto na categoria dele ("2º em Descartáveis"). É o ranking do próprio ML na hora do post,
então vira uma linha verdadeira no post ("🏆 2º mais vendido em Descartáveis no Mercado Livre") e a prova social
dos estilos de copy no ML (antes só a Shopee tinha). Consulta 1x por dia por produto (estado["destaques"]).
"""
import os

POSICAO_MAX = 10   # do 11º para baixo não vale selo


def ligado():
    return os.environ.get("SELO_MAIS_VENDIDO", "1") != "0"


def do_produto(ml, estado, pid, agora):
    """{"posicao", "categoria"} quando o produto está entre os POSICAO_MAX mais vendidos; None se não."""
    if not ligado() or not ml or not hasattr(ml, "destaque"):
        return None
    cache = estado.setdefault("destaques", {})
    hoje = agora.date().isoformat()
    reg = cache.get(pid)
    if not reg or reg[0] != hoje:
        try:
            d = ml.destaque(pid)
        except Exception:  # noqa: BLE001 — selo é enfeite: nunca derruba o post
            d = None
        reg = cache[pid] = [hoje, (d or {}).get("posicao"), (d or {}).get("categoria")]
    for k in [k for k, v in cache.items() if v[0] < hoje]:
        del cache[k]
    if reg[1] and reg[2] and reg[1] <= POSICAO_MAX and not reg[2].lower().startswith("outr"):
        return {"posicao": reg[1], "categoria": reg[2]}
    return None


def linha(mv):
    return f"🏆 {mv['posicao']}º mais vendido em {mv['categoria']} no Mercado Livre"
