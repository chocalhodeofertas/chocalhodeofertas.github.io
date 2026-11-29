"""Qual nicho esta execução atende (Chocalho, Moraconchê...).

Um código só, rodando uma vez por nicho. O nicho vem da variável NICHO (padrão: chocalho).
Cada execução só conhece os arquivos do próprio nicho: o Chocalho continua em data/,
os outros nichos ficam em data/<nicho>/. Credenciais compartilhadas (sessão do Telegram,
token do ML) continuam em data/ e não passam por aqui.
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PADRAO = "chocalho"
NOMES = {"chocalho": "Chocalho", "moraconche": "Moraconchê"}


def atual():
    """Nome curto do nicho desta execução (minúsculas, sem acento)."""
    n = (os.environ.get("NICHO") or PADRAO).strip().lower()
    if not n.isalnum():
        raise ValueError(f"NICHO inválido: {n!r} (só letras e números)")
    return n


def nome():
    """Nome de exibição do nicho, para avisos ao admin."""
    n = atual()
    return NOMES.get(n, n.capitalize())


def pasta(raiz=RAIZ):
    """Pasta de dados do nicho: data/ para o Chocalho, data/<nicho>/ para os outros."""
    n = atual()
    return Path(raiz) / "data" if n == PADRAO else Path(raiz) / "data" / n


def caminho(arquivo, raiz=RAIZ):
    """Caminho de um arquivo de dados do nicho (ex.: estado.json, wa_estado.json)."""
    return pasta(raiz) / arquivo


def relativo(arquivo):
    """Caminho relativo à raiz do repositório, para o git add do ciclo."""
    return caminho(arquivo).relative_to(RAIZ).as_posix()


# Configuração de cada nicho. O Chocalho continua com as listas que já estão nos módulos (shopee_ofertas,
# filtros, sazonal); só os outros nichos trazem as próprias. Nada aqui é segredo: o repositório é público.
CONFIG = {
    "chocalho": {"regra": "infantil", "sazonal": True, "etiqueta": ""},
    "moraconche": {
        "regra": "casa",       # filtros.fora_da_faixa usa fora_da_casa
        "sazonal": False,      # o calendário de sazonal.py é infantil
        "etiqueta": "mc",      # subId da Shopee: mctelegram, mcwhatsapp, mcsite... (vendas separadas por nicho)
        "termos_shopee": [
            "organizador de cozinha", "utensílios de cozinha", "pote hermético", "porta tempero", "escorredor de louça",
            "panela antiaderente", "jogo de facas", "tábua de corte", "garrafa térmica", "airfryer acessórios",
            "mop giratório", "rodo mágico", "escova de limpeza", "kit limpeza casa", "pano de microfibra",
            "organizador de armário", "caixa organizadora", "cabide veludo", "organizador de gaveta", "sapateira",
            "varal de chão", "cesto de roupa", "tapete de banheiro", "organizador de banheiro", "toalha de banho",
            "jogo de cama", "travesseiro", "cobertor", "cortina blackout", "almofada decorativa",
            "luminária led", "fita de led", "vaso decorativo", "quadro decorativo", "espelho decorativo",
            "aspirador de pó", "liquidificador", "cafeteira", "ventilador", "mixer",
            "lixeira cozinha", "porta papel toalha", "prateleira", "ferramentas casa", "plantas artificiais",
        ],
        "categorias_shopee": [],  # ids das categorias de casa da Shopee: a descobrir com tools/sondar_shopee
        "categorias_titulo": [
            ("cozinha", r"\b(panela|frigideira|faca|tabua|pote|potes|tempero|escorredor|talher|prato|copo|xicara|caneca|"
                        r"garrafa|airfryer|forma|assadeira|cozinha|liquidificador|mixer|batedeira|cafeteira|chaleira|"
                        r"sanduicheira|torradeira|processador|espremedor|ralador)"),
            ("limpeza", r"\b(mop|rodo|vassoura|escova|esponja|pano|limpeza|detergente|desinfetante|aspirador|balde|"
                        r"lixeira|saco de lixo|tira manchas|limpa)"),
            ("lavanderia", r"\b(varal|cesto de roupa|prendedor|cabide|lavanderia|sabao|amaciante|tabua de passar|ferro de passar)"),
            ("banheiro", r"\b(banheiro|toalha|tapete de banheiro|chuveiro|ducha|porta shampoo|saboneteira|box)"),
            ("organizacao", r"\b(organizador|organizadora|caixa|gaveta|sapateira|prateleira|nicho|cabideiro|rack|estante)"),
            ("quarto", r"\b(jogo de cama|lencol|edredom|cobertor|manta|travesseiro|colchao|cortina|fronha|almofada)"),
            ("decoracao", r"\b(vaso|quadro|espelho|decorativ|planta|arranjo|vela|difusor|porta retrato|relogio de parede)"),
            ("iluminacao", r"\b(luminaria|lampada|led|abajur|luz|refletor|arandela|pendente)"),
            ("eletro", r"\b(ventilador|aquecedor|umidificador|purificador|robo aspirador|aspirador|eletroportatil)"),
        ],
    },
}


def config(chave, padrao=None):
    """Valor da configuração do nicho atual (ou o padrão, se o nicho não definir)."""
    return CONFIG.get(atual(), {}).get(chave, padrao)


def etiqueta(canal):
    """subId da Shopee para um canal. Chocalho: o canal puro (telegram/whatsapp/site...), como sempre foi."""
    return f"{config('etiqueta', '')}{canal}"
