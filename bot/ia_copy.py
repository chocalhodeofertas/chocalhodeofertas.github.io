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
    "ultima", "ultimas", "ultimo", "unidades restantes", "restam", "estoque", "acabando", "esgot*", "corre",
    "corram", "exclusiv*", "secret*", "so hoje", "somente hoje", "apenas hoje", "relampago", "garant*",
    "melhor do mercado", "melhor do brasil", "o melhor", "a melhor", "numero 1", "mais vendid*", "campea*",
    "todo mundo", "todos comentam", "sucesso", "febre", "viral*",
    "recomendad*", "pediatra*", "medic*", "anvisa", "previne", "previnem", "cura", "curam", "trata", "tratam",
    "alivia", "aliviam", "saudave*", "seguro para", "hipoalergenic*", "antialergic*", "dermatologic*", "certificad*",
    "inmetro", "gratis", "frete", "mamadeira*", "chupeta*", "bico*", "formula*", "leite", "cupom", "cupons", "pix",
    "http", "www",
]
SIMBOLOS = "%@#\"*_~🍼"  # porcentagem, menção, hashtag, aspas, marcação do WhatsApp e mamadeira (NBCAL)
INGLES = ("ready", "sale", "off", "deal", "best", "kids", "baby ", "cute", "must", "wow")
NOMES_ESTILO = {
    "beneficio": "Benefício: mostre a economia em reais que está nos fatos, ligada ao uso do produto no dia a dia.",
    "prova_social": "Prova social: use a nota e as vendas que estão nos fatos.",
    "menor_preco": "Menor preço: diga que é o preço mais baixo que o Chocalho viu nos últimos N dias (N está nos fatos).",
    "curiosidade": "Curiosidade: uma pergunta ou provocação que dê vontade de ver o produto, a partir do que o título "
                   "diz que ele é ou faz.",
    "humor": "Humor: uma brincadeira leve com a rotina de pais e filhos ligada ao uso do produto, sem prometer nada "
             "sobre o produto.",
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
    from .mensagens import _vendidos
    f = {}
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
    elif estilo in ("curiosidade", "humor"):
        f["observacao"] = "use só o que o título diz sobre o produto"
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
    permitidos = _numeros(titulo)
    for v in dados.values():
        permitidos |= _numeros(str(v))
    if not _numeros(frase) <= permitidos:
        return None
    return frase


SISTEMA = """Você é redator do Chocalho de Ofertas, canal de ofertas de produtos para bebês e crianças. O público são mães, \
pais, tias e avós brasileiros, que leem no celular, no meio de outras mensagens do grupo de WhatsApp.

Sua tarefa: escrever a frase de chamada (a primeira linha, em negrito) de um post de oferta. Logo abaixo dela o post já \
mostra o nome completo do produto, o preço, o desconto, o cupom e o link. A chamada existe para a pessoa parar de rolar e ler.

Como escrever:
- Uma frase só, com no máximo 60 caracteres, começando com 1 emoji que combine com o produto.
- Português do Brasil coloquial, carinhoso e leve ("pra", "a gente" podem).
- Fale do uso do produto na vida real da família (a hora do banho, a volta às aulas, o passeio, a bagunça da sala), \
não de ficha técnica.
- Siga o estilo pedido e use os fatos fornecidos.

Proibido (a frase é descartada automaticamente):
- Repetir o nome, a marca ou o modelo do produto. Pode citar só o tipo ("essa babá eletrônica", "o kit de leggings").
- Inventar qualquer coisa que não esteja no título nem nos fatos: números, prazos, estoque ("últimas unidades"), \
popularidade ("todo mundo está comprando"), qualidade, durabilidade, benefício de saúde, segurança, certificação, \
recomendação de médico ou funções que o título não diz.
- Citar preço final, porcentagem, cupom, Pix, frete ou link.
- Palavras em inglês, aspas, hashtag, menção, o emoji de mamadeira, e falar de mamadeira, chupeta, bico, fórmula ou leite.

Responda somente com a frase, sem explicação.

Exemplos bons:
Benefício (lenço umedecido, economia R$ 22,30): 💸 R$ 22,30 a menos na conta do mês
Prova social (nota 4,9, +3 mil vendidos): ⭐ Nota 4,9 e mais de 3 mil vendidos
Menor preço (18 dias): 📉 O preço mais baixo dos últimos 18 dias por aqui
Curiosidade (kit de massinha com moldes): 🎨 Já imaginou a mesa da cozinha virando ateliê?
Humor (babá eletrônica com visão noturna): 😴 Pra você dormir de olho no bebê (quase literalmente)"""


def _pedir(estilo, dados, modelo, titulo=""):
    linhas = "\n".join(f"- {k}: {v}" for k, v in dados.items()) or "- (nenhum além do título)"
    usuario = (f"Produto (só para você entender o que é; NÃO repita o nome): {titulo}\n"
               f"Estilo: {NOMES_ESTILO[estilo]}\nFatos verdadeiros:\n{linhas}")
    sistema = SISTEMA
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
            frase = conferir(_pedir(estilo, dados, modelo, oferta.titulo), dados, oferta.titulo)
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


def comparar(oferta, estilo, brl, modelos=MODELOS):
    """Para a prévia: [(modelo, frase crua, aprovada?)] de cada modelo, sem cache."""
    dados = fatos(oferta, estilo, brl)
    saida = []
    for modelo in modelos:
        try:
            bruta = _pedir(estilo, dados, modelo, oferta.titulo)
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            saida.append((modelo, f"erro {type(e).__name__}", False))
            continue
        saida.append((modelo, bruta, bool(conferir(bruta, dados, oferta.titulo))))
    return saida
