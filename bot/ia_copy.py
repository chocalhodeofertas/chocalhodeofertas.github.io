"""Frase de chamada escrita por IA (Groq, plano grátis), presa aos fatos verdadeiros da oferta (29/11).

Só a frase de abertura (1 linha). Preço, cupom, link e frete continuam montados pelo código.
Liga com COPY_IA=1 + segredo GROQ_API_KEY (e COPY_ESTILOS=1, que escolhe o estilo). Qualquer falha
(sem chave, limite do plano, fora do ar, frase reprovada na conferência) devolve None e o post usa o
modelo pronto de `mensagens.frases_estilo`. A chave nunca vai para o log.
"""
import os
import re
import unicodedata

import requests

URL = "https://api.groq.com/openai/v1/chat/completions"
# Preferência; o bot usa os que a conta tiver de fato (o Groq aposenta modelos: em 29/11 os llama já tinham saído)
MODELOS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b")
_disponiveis = []
MAX_LETRAS = 80
FALHAS_PARA_PAUSAR = 3  # seguidas: depois disso, só modelo pronto por PAUSA_MIN minutos (limite do plano grátis etc.)
PAUSA_MIN = 15

# Nada de promessa que o bot não pode provar, nem saúde, nem NBCAL
# "x*" = começo de palavra (esgot* pega esgotado/esgotando); sem asterisco = palavra inteira (corre ≠ correria)
PROIBIDAS = [
    "ultima", "ultimas", "ultimo", "ultimos", "unidades restantes", "restam", "estoque", "acabando", "esgot*", "corre",
    "corram", "exclusiv*", "secret*", "so hoje", "somente hoje", "apenas hoje", "relampago", "garant*",
    "melhor do mercado", "melhor do brasil", "o melhor", "a melhor", "numero 1", "mais vendid*", "campea*",
    "recomendad*", "pediatra*", "medic*", "anvisa", "previne", "previnem", "cura", "curam", "trata", "tratam",
    "alivia", "aliviam", "saudave*", "seguro para", "hipoalergenic*", "antialergic*", "dermatologic*", "certificad*",
    "inmetro", "gratis", "frete", "mamadeira*", "chupeta*", "bico*", "formula*", "leite", "cupom", "cupons", "pix",
    "http", "www",
]
SIMBOLOS = "%@#\"*_~🍼"  # porcentagem, menção, hashtag, aspas, marcação do WhatsApp e mamadeira (NBCAL)
INGLES = ("ready", "sale", "off", "deal", "best", "kids", "baby ", "cute", "must", "wow")
NOMES_ESTILO = {
    "beneficio": "benefício: destaque a economia real (use só os valores dados)",
    "prova_social": "prova social: destaque a nota e as vendas (use só os valores dados)",
    "menor_preco": "menor preço: diga que este é o preço mais baixo que o Chocalho viu nos últimos dias informados",
    "curiosidade": "curiosidade: desperte interesse pelo produto, sem afirmar nada sobre ele",
    "humor": "humor leve sobre a rotina de pais e filhos, sem prometer nada sobre o produto",
}
_falhas = [0]
_pausa_ate = [0.0]
_cache = {}


def ligada():
    return os.environ.get("COPY_IA") == "1" and bool(os.environ.get("GROQ_API_KEY"))


def _sem_acento(texto):
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _numeros(texto):
    return {n.replace(".", "").replace(",", ".").rstrip(".") for n in re.findall(r"\d[\d.,]*", texto)}


def fatos(oferta, estilo, brl):
    """Só o que é verdade e serve ao estilo. A IA não recebe nada além disto."""
    from .mensagens import _titulo_curto, _vendidos
    from .ofertas import tipo_produto
    f = {"tipo de produto": tipo_produto(oferta.titulo) or _titulo_curto(oferta.titulo, 40)}
    if estilo == "beneficio":
        base = oferta.preco_de or getattr(oferta, "preco_normal", None)
        if base and base > oferta.preco:
            f["economia"] = brl(base - oferta.preco)
            if 1 - oferta.preco / base >= 0.45:
                f["observacao"] = "sai por cerca de metade do preço" if 1 - oferta.preco / base < 0.5 \
                    else "sai pela metade do preço ou menos"
    elif estilo == "prova_social":
        f["nota"] = str(round(getattr(oferta, "nota", 0) or 0, 1)).replace(".", ",")
        f["vendas"] = _vendidos(getattr(oferta, "vendas", 0) or 0)
    elif estilo == "menor_preco":
        f["dias"] = str(getattr(oferta, "selo_dias", "") or "")
        f["significado"] = f"o preço de agora é o mais baixo que o Chocalho registrou nos últimos {f['dias']} dias"
    return f


def conferir(frase, dados, titulo=""):
    """None se a frase reprovar: número inventado, palavra proibida, várias linhas, longa demais, repete o nome."""
    if not frase:
        return None
    frase = frase.strip().strip('"“”\'').strip()
    if "\n" in frase or len(frase) > MAX_LETRAS or len(frase) < 8:
        return None
    t = _sem_acento(frase)
    if any(re.search(r"\b" + re.escape(p.rstrip("*")) + ("" if p.endswith("*") else r"\b"), t) for p in PROIBIDAS) \
            or any(c in frase for c in SIMBOLOS) or any(re.search(r"\b" + w.strip() + r"\b", t) for w in INGLES):
        return None
    if titulo:  # repetir 4+ palavras seguidas do título = repetir o nome que já está no post
        palavras = _sem_acento(titulo).split()
        if any(" ".join(palavras[k:k + 4]) in t for k in range(max(len(palavras) - 3, 0))):
            return None
    permitidos = set()
    for v in dados.values():
        permitidos |= _numeros(str(v))
    if not _numeros(frase) <= permitidos:
        return None
    return frase


def _pedir(estilo, dados, modelo):
    linhas = "\n".join(f"- {k}: {v}" for k, v in dados.items())
    sistema = (
        "Você escreve a frase de chamada de posts de ofertas do Chocalho de Ofertas, canal de achados para bebês e "
        "crianças, em português do Brasil, tom carinhoso, leve e natural, para mães, pais, tias e avós. "
        f"Regras: UMA frase curta (até {MAX_LETRAS - 20} caracteres) começando com 1 emoji. O nome completo do produto já "
        "aparece logo abaixo no post: NÃO repita o nome nem a marca; no máximo cite o tipo de produto. Use SOMENTE os fatos "
        "fornecidos e não mude o sentido deles; não invente números, estoque, prazo, qualidade, benefício de saúde, "
        "segurança ou certificação. Não cite preço final, cupom, Pix, frete, link nem porcentagem. Sem palavras em inglês, "
        "sem aspas, sem hashtag, sem o emoji de mamadeira. Responda só com a frase.\n"
        "Exemplos do tom: '💸 R$ 22,30 a menos na conta do mês', '⭐ Nota 4,9 com mais de 3 mil vendidos', "
        "'📉 O preço mais baixo dos últimos 18 dias por aqui', '👀 Já tinha visto um desses?', "
        "'😴 Pra noite render mais (pros pais também)'."
    )
    usuario = f"Estilo: {NOMES_ESTILO[estilo]}\nFatos verdadeiros:\n{linhas}"
    r = requests.post(URL, timeout=12, headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}, json={
        "model": modelo, "temperature": 0.9, "max_tokens": 600,
        **({"reasoning_effort": "low", "include_reasoning": False} if "gpt-oss" in modelo else
           {"reasoning_format": "hidden"} if "qwen" in modelo else {}),
        "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]})
    r.raise_for_status()
    texto = r.json()["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


def _modelos():
    """Os da preferência que a conta tem; se a lista não vier, tenta todos."""
    if not _disponiveis:
        try:
            r = requests.get("https://api.groq.com/openai/v1/models", timeout=12,
                             headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"})
            ids = {m.get("id") for m in (r.json().get("data") or [])}
            _disponiveis.extend([m for m in MODELOS if m in ids] or list(MODELOS))
        except (requests.RequestException, ValueError):
            return list(MODELOS)
    return _disponiveis


def chamada(oferta, estilo, brl, forcar=False):
    """Frase da IA conferida, ou None (o post usa o modelo pronto). Mesma oferta = mesma frase no TG e no WA."""
    import time
    if estilo not in NOMES_ESTILO or not (forcar or ligada()) or time.time() < _pausa_ate[0]:
        return None
    chave = (getattr(oferta, "id", ""), estilo)
    if chave in _cache:
        return _cache[chave]
    dados = fatos(oferta, estilo, brl)
    frase = None
    for modelo in _modelos():
        try:
            frase = conferir(_pedir(estilo, dados, modelo), dados, oferta.titulo)
        except (requests.RequestException, KeyError, IndexError, ValueError):
            _falhas[0] += 1
            if _falhas[0] >= FALHAS_PARA_PAUSAR:
                _falhas[0], _pausa_ate[0] = 0, time.time() + PAUSA_MIN * 60
                break
            continue
        _falhas[0] = 0
        break
    if len(_cache) > 500:
        _cache.clear()
    _cache[chave] = frase
    return frase


def diagnostico():
    """Uma chamada de teste por modelo: (modelo, status HTTP, começo da resposta). Nunca mostra a chave."""
    saida = []
    try:
        r = requests.get("https://api.groq.com/openai/v1/models", timeout=12,
                         headers={"Authorization": f"Bearer {os.environ.get('GROQ_API_KEY', '')}"})
        ids = sorted(m.get("id", "") for m in (r.json().get("data") or []))
        saida.append(("lista", r.status_code, ", ".join(ids)))
    except (requests.RequestException, ValueError) as e:
        saida.append(("lista", None, str(e)[:200]))
    for modelo in MODELOS:
        try:
            r = requests.post(URL, timeout=12, headers={"Authorization": f"Bearer {os.environ.get('GROQ_API_KEY', '')}"},
                              json={"model": modelo, "max_tokens": 20,
                                    "messages": [{"role": "user", "content": "Diga oi em português."}]})
            saida.append((modelo, r.status_code, r.text[:300]))
        except requests.RequestException as e:
            saida.append((modelo, None, f"{type(e).__name__}: {str(e)[:200]}"))
    return saida
