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
    "chocalho": {"regra": "infantil", "sazonal": True, "etiqueta": "", "paginas": True},
    "moraconche": {
        "regra": "casa",       # filtros.fora_da_faixa usa fora_da_casa
        "sazonal": False,      # o calendário de sazonal.py é infantil
        "etiqueta": "mc",      # subId da Shopee: mctelegram, mcwhatsapp, mcsite... (vendas separadas por nicho)
        "prefixo": "mc",       # comandos e links do Linkbuilder do Moraconchê começam com "mc" (ver comandos.processar)
        "paginas": False,      # site, páginas escondidas, Instagram e carrosséis são do Chocalho (docs/)
        # Mais vendidos do ML: Casa, Móveis e Decoração e Eletrodomésticos (no lugar de Bebês e Brinquedos)
        "ml_raizes": [("MLB1574", 15), ("MLB5726", 8)],
        # Fila própria do WhatsApp (oferta de casa nunca entra na fila do grupo do Chocalho). Só vale quando a sessão do
        # número do Moraconchê existe (data/moraconche/wa_sessao.enc): sem ela não há serviço postando e a fila só acumularia.
        "wa_fila": "fila_wa_moraconche",
        # Variáveis desta rodada no ciclo (bot/ciclo.py roda o nicho logo depois do Chocalho, nunca ao mesmo tempo)
        "ambiente": {
            "TELEGRAM_CANAL": "@moraconche",
            "WHATSAPP_GRUPO": "https://chat.whatsapp.com/KXqHYikVgeHHU9QGtbNyTa",
            # WA_FILA: ver "wa_fila" abaixo (só com o número do Moraconchê conectado)
            "WA_FILA": "",
            "FONTES_OFERTAS_TG": ",".join([
                # canais grandes de ofertas gerais (o filtro de casa só aproveita o que é da casa)
                "shopachadinhos", "achadosshopebrasil", "promocoesssdodia", "promocoesdodiacanal",
                "economizandonascompras", "so_promocoesdodia", "shopeepromoecupons", "VitrinebyGi", "anunciosdasho",
                # canais de casa
                "docelar_ofertas_achadinhos", "ofertashubcasaecozinha", "acheiproape", "OfertasDolarz",
                "promocoesecupons_casaemoveis", "DopaminaDoLar",
            ]),
            "FRALDAS_ATIVO": "0",        # tabela de fraldas é do Chocalho
            "CUPONS_SHOPEE_ATIVO": "0",  # o link de cupons da Shopee é o do Chocalho
            "PACOTE_AUTO": "0",
            "COPY_ESTILOS": "0",
            "COPY_IA": "0",
            # Formatos com a marca do Chocalho (gráfico e cartão da prévia) ou ainda não aprovados no Moraconchê
            "GRAFICO_ATIVO": "0",
            "PREVIA_MARCA": "0",
            "TOP5_ATIVO": "0",
            "SHOPEE_CUPONS_LINK": "",
            "BUSCA_PUBLICA": "0",
        },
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
            # 02/12 (aprovado pelo Leonardo): eletro ampliado, área externa, móveis, utilidades, home office, casa inteligente
            "smart tv", "geladeira", "micro-ondas", "ar condicionado", "robô aspirador", "lava louças",
            "churrasqueira", "acessórios churrasco", "mangueira jardim", "luminária solar", "rede de descanso",
            "sofá", "mesa de jantar", "rack para tv", "guarda-roupa", "cômoda", "poltrona",
            "furadeira", "jogo de ferramentas", "extensão elétrica", "fita veda tudo", "escada doméstica",
            "escrivaninha", "cadeira de escritório", "suporte para notebook",
            "câmera de segurança wifi", "fechadura digital", "lâmpada inteligente", "alexa echo dot",
        ],
        "categorias_shopee": [],  # ids das categorias de casa da Shopee: a descobrir com tools/sondar_shopee
        "categorias_titulo": [
            ("cozinha", r"\b(panela|frigideira|faca|tabua|pote|potes|tempero|escorredor|talher|prato|copo|xicara|caneca|"
                        r"garrafa|airfryer|forma|assadeira|cozinha|liquidificador|mixer|batedeira|cafeteira|chaleira|"
                        r"sanduicheira|torradeira|processador|espremedor|ralador)"),
            ("limpeza", r"\b(mop|rodo|vassoura|escova|esponja|pano|limpeza|detergente|desinfetante|aspirador|balde|"
                        r"lixeira|saco de lixo|tira manchas|limpa)"),
            ("lavanderia", r"\b(varal|cesto de roupa|prendedor|cabide|lavanderia|sabao|amaciante|tabua de passar|ferro de passar)"),
            ("banheiro", r"\b(banheiro|toalha|tapete de banheiro|chuveiro|ducha|porta shampoo|saboneteira|box|vaso sanitario|privada)"),
            ("organizacao", r"\b(organizador|organizadora|caixa|gaveta|sapateira|prateleira|nicho|cabideiro|estante)"),
            ("quarto", r"\b(jogo de cama|lencol|edredom|cobertor|manta|travesseiro|colchao|cortina|fronha|almofada)"),
            ("decoracao", r"\b(vaso(?! sanitario)|quadro|espelho|decorativ|planta|arranjo|vela|difusor|porta retrato|relogio de parede)"),
            ("iluminacao", r"\b(luminaria|lampada|led|abajur|luz|refletor|arandela|pendente)"),
            ("eletro", r"\b(smart ?tv|televis|ventilador|aquecedor|umidificador|purificador|robo aspirador|eletroportatil|"
                       r"geladeira|freezer|fogao|cooktop|forno eletrico|micro.?ondas|lava.?loucas|maquina de lavar|"
                       r"lava e seca|secadora|ar.?condicionado|climatizador|bebedouro|adega)"),
            # 02/12 (aprovados pelo Leonardo): home office antes de móveis ("cadeira de escritório" é home office)
            ("escritorio", r"\b(escrivaninha|home office|cadeira (de )?escritorio|cadeira gamer|mesa (de )?escritorio|"
                           r"mesa (para )?computador|suporte (para |de )?(notebook|monitor)|apoio de pes?)"),
            ("moveis", r"\b(sofa|poltrona|puff|mesa|cadeira|banqueta|cama box|box casal|guarda.?roupa|comoda|criado.?mudo|"
                       r"rack|painel (de |para )?tv|aparador|armario|penteadeira)"),
            ("externa", r"\b(churrasqueira|grelha|espetos?|jardim|quintal|mangueira|regador|cortador de grama|"
                        r"aparador de grama|rede de descanso|ombrelone|guarda.?sol|jardineira|piscina|solar)"),
            ("utilidades", r"\b(furadeira|parafusadeira|ferramentas?|jogo de chaves?|chave catraca|escada|extensao|"
                           r"filtro de linha|regua de tomada|tomada|adaptador|fita veda|veda tudo|manta asfaltica|"
                           r"silicone|carrinho de feira|pilhas?|fita isolante|alexa|echo dot|assistente virtual|"
                           r"inteligente|camera|fechadura|campainha|olho magico|interfone|video porteiro)"),
        ],
    },
}


def config(chave, padrao=None):
    """Valor da configuração do nicho atual (ou o padrão, se o nicho não definir)."""
    return CONFIG.get(atual(), {}).get(chave, padrao)


def etiqueta(canal):
    """subId da Shopee para um canal. Chocalho: o canal puro (telegram/whatsapp/site...), como sempre foi."""
    return f"{config('etiqueta', '')}{canal}"


def extras():
    """Nichos que rodam no ciclo depois do Chocalho (NICHOS_EXTRAS, separados por vírgula; vazio = nenhum)."""
    lista = [n.strip().lower() for n in (os.environ.get("NICHOS_EXTRAS") or "").split(",") if n.strip()]
    return [n for n in lista if n.isalnum() and n != PADRAO and n in CONFIG]


def ambiente_de(n):
    """Variáveis de ambiente para rodar o nicho n (as do ciclo + as do nicho + NICHO)."""
    amb = dict(os.environ)
    cfg = CONFIG.get(n, {})
    amb.update(cfg.get("ambiente", {}))
    amb["NICHO"] = n
    pasta_n = RAIZ / "data" / n
    if cfg.get("wa_fila") and (pasta_n / "wa_sessao.enc").exists():
        amb["WA_FILA"] = cfg["wa_fila"]
    return amb


def prefixo_de(texto):
    """Nicho cujo prefixo abre o texto ("mc ..."), ou None."""
    t = (texto or "").strip().lower()
    for n, c in CONFIG.items():
        p = c.get("prefixo")
        if p and (t == p or t.startswith(p + " ") or t.startswith(p + "\n")):
            return n
    return None


def caixa(n, raiz=RAIZ):
    """Caixa de entrada do nicho n: mensagens do admin que o Chocalho leu e repassou (não vai para o git)."""
    pasta_n = Path(raiz) / "data" if n == PADRAO else Path(raiz) / "data" / n
    return pasta_n / "caixa.json"
