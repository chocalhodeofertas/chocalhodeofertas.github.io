"""Filtro de produtos que o canal NÃO divulga.

- NBCAL (Lei 11.265/2006): proíbe promoção comercial de fórmulas infantis,
  mamadeiras, bicos, chupetas e protetores de mamilo. Leites e fórmulas para
  crianças maiores também ficam de fora para simplificar.
- Medicamentos e suplementos: propaganda regulada pela Anvisa.

O filtro olha o título do produto e o endereço dele. Na dúvida, bloqueia.
"""
import re
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar com segurança."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower().replace("-", " ").replace("_", " ")


# (motivo, padrão) — os padrões são aplicados no texto normalizado
_REGRAS = [
    ("NBCAL: mamadeira", r"\bmamadeiras?\b"),
    ("NBCAL: bico", r"\bbicos?\b"),
    ("NBCAL: chupeta", r"\bchupetas?\b"),
    ("NBCAL: protetor de mamilo", r"\bmamilos?\b"),
    ("NBCAL: fórmula infantil", r"\bformulas?\b"),
    ("NBCAL: leite", r"\bleites?\b|\bcomposto lacteo\b|\blacteo\b"),
    (
        "NBCAL: marca de fórmula/leite",
        r"\b(nan|aptamil|nestogeno|milnutri|enfamil|similac|nutrilon|"
        r"ninho|neocate|pregomin|alfare|fortini|pediasure|sustagen)\b",
    ),
    (
        "Medicamento",
        r"\b(remedios?|medicamentos?|xaropes?|antitermicos?|antibioticos?|"
        r"paracetamol|dipirona|ibuprofeno|simeticona|soro fisiologico)\b",
    ),
    (
        "Suplemento",
        r"\b(suplementos?|vitaminas?|polivitaminicos?|multivitaminicos?|"
        r"omega ?3|probioticos?|colageno|whey)\b",
    ),
]
_REGRAS.append((
    "Fora do nicho (adulto)",
    r"\b(sinuca|bilhar|snooker|taco de (sinuca|bilhar)|poker|truco|cassino|roleta|dardos?|airsoft|"
    r"paintball|narguile|tabacaria|cerveja|vinhos?|whisky|vodka|erotic[oa]s?|sex shop|adult[oa]s? \+?18)\b",
))
_REGRAS.append((
    "Classificação acima de 14 anos",
    r"(\+ ?18|\b18 anos|\b16 anos|\badult[oa]s?\b|\bterror\b|\bhorror\b|\bgta\b|grand theft|call of duty|"
    r"mortal kombat|resident evil|the last of us|god of war|elden ring|battlefield|dead space|dead island|"
    r"silent hill|\bdoom\b|outlast|assassin.?s creed)",
))
_REGRAS.append(("Fora do nicho (sutiã/lingerie)", r"\b(sutias?|sutien|lingeries?)\b"))
_REGRAS.append(("Fora do nicho (geriátrico/incontinência)",
                r"\b(geriatric[oa]s?|incontinencias?|bigfral|tena|plenitud|confort ?master|usefral)\b"))
_REGRAS.append(("Fora do nicho (marca adulta)", r"\bnew era\b"))
_REGRAS.append(("Possível réplica", r"\b(replica|tailandesa|1a linha|primeira linha|1 linha)\b"))
_COMPILADAS = [(motivo, re.compile(p)) for motivo, p in _REGRAS]

# Moraconchê (nicho de casa, 29/11): mesmas regras, ajustadas para não barrar coisa de casa à toa.
# NBCAL continua valendo (vale para qualquer canal), mas "bico" e "leite" sozinhos pegariam bico de mangueira,
# leiteira e espumador de leite; "vitamina" pegaria liquidificador "de vitamina"; "adulto" pegaria travesseiro adulto.
# NBCAL não muda: "bico" e "leite" continuam barrados; o que muda é que antes de comparar o título perde só as
# expressões de casa conhecidas (_LIBERA_CASA), e nunca quando há sinal de bebê (_SINAL_BEBE). Na dúvida, bloqueia.
_TROCAS_CASA = {
    "Suplemento": r"\b(suplementos?|polivitaminicos?|multivitaminicos?|omega ?3|probioticos?|colageno|whey|"
                  r"capsulas? de vitamina|vitaminas? em capsulas?)\b",
}
_FORA_CASA = {"Classificação acima de 14 anos", "Fora do nicho (marca adulta)"}
_COMPILADAS_CASA = [(motivo, re.compile(_TROCAS_CASA.get(motivo, p))) for motivo, p in _REGRAS if motivo not in _FORA_CASA]
_SINAL_BEBE = re.compile(r"\b(bebes?|baby|neonatal|neonato|recem nascido|infantil|infantis|crianca|criancas|"
                         r"anatomic[oa]s?|ortodontic[oa]s?|latex|mamar|amamentacao|tamanho [0-9])\b")
_UTENSILIO_BICO = r"(mangueiras?|regador|torneiras?|confeit\w*|gas|fogao|aspirador|pistola|jardim|irrigacao|esguicho|bomba|lavadora)"
_LIBERA_CASA = [
    re.compile(r"\bbicos? (de |para |pra |p/ )?(\w+ )?" + _UTENSILIO_BICO + r"\b"),       # bico de mangueira, bico para confeitar
    re.compile(r"\b" + _UTENSILIO_BICO + r"\b[^,;]*?\bbicos?\b"),                      # mangueira com bico regulável
    re.compile(r"\b(espumador|fervedor|batedor|jarra|leiteira|panela|caneca|vaporizador) (de |para |pra |p/ )?leites?\b"),
    re.compile(r"\bleites? (vaporizado|para cafe|pro cafe)\b"),
]


def _liberar_casa(alvo):
    """Tira do título as expressões de casa que contêm "bico"/"leite" (nunca com sinal de bebê)."""
    if _SINAL_BEBE.search(alvo):
        return alvo
    for padrao in _LIBERA_CASA:
        alvo = padrao.sub(" ", alvo)
    return alvo


def _regras():
    """Regras de bloqueio do nicho desta execução."""
    from . import nicho
    return _COMPILADAS_CASA if nicho.config("regra", "infantil") == "casa" else _COMPILADAS


# Palavras que o dono do canal bloqueou pelo Telegram ("bloquear baby doll")
_EXTRAS = []


def definir_bloqueios(palavras):
    """Carrega as palavras bloqueadas pelo admin (guardadas em estado["bloqueados"])."""
    _EXTRAS[:] = [(p, re.compile(r"\b" + re.escape(normalizar(p)).replace(r"\ ", r"\s+") + r"s?\b"))
                  for p in (palavras or []) if normalizar(p).strip()]


def motivo_bloqueio(*textos: str):
    """Retorna o motivo do bloqueio, ou None se o produto pode ser divulgado."""
    alvo = " ".join(normalizar(t) for t in textos if t)
    # "bicos" de aspirador nasal não são bicos de mamadeira
    alvo = re.sub(r"(aspirador nasal.*?)\bbicos?\b", r"\1", alvo)
    regras = _regras()
    if regras is _COMPILADAS_CASA:
        alvo = _liberar_casa(alvo)
    for motivo, padrao in regras:
        if padrao.search(alvo):
            return motivo
    for palavra, padrao in _EXTRAS:
        if padrao.search(alvo):
            return f"bloqueado por você: {palavra}"
    return None


_INFANTIL = re.compile(
    r"\b(infantil|infantis|infanto|infantojuvenil|crianca|criancas|kids|kid|bebe|bebes|baby|juvenil|"
    r"menino|meninos|menina|meninas|junior|escolar|aro (12|14|16|20)|"
    r"pokemon|patrulha canina|turma da monica|peppa|bluey|frozen|homem aranha|minecraft|"
    r"colorir|livro de atividades|historinhas?|conto de fadas|diario de um banana|"
    r"fraldas?|enxoval|maternidade|berco|lencos? umedecidos?|assaduras?|barbie|hot wheels|lego|bonecas?)\b"
)
# Games: só o que é do universo infantil/familiar (fone, cadeira gamer etc. ficam de fora)
_GAMES_OK = re.compile(
    r"\b(nintendo|switch|pokemon|mario|minecraft|lego|sonic|kirby|zelda|game ?boy|roblox|just dance|"
    r"yu.?gi.?oh|beyblade|fifa|ea sports fc|playstation ?5?|ps5|ps4|xbox series)\b"
)
_GAMES_FORA = re.compile(r"\b(headset|fone|cadeira|microfone|mouse|teclado|monitor|gift ?card|cartao pre)")


# Itens de casa/adulto que às vezes aparecem dentro das categorias de bebê
# (ex.: extensor de torneira em "Higiene", lençol queen em "Quarto").
_CASA_ADULTO = re.compile(
    r"\b(torneira|pia|queen|king|hotel|spa|gelo|passaros|pombos|morcegos|mantimentos?|churrasqueira|"
    r"furadeira|parafusadeira|ferramentas?|pneus?|notebook|smartphone|air ?fryer|cafeteira|"
    r"panela de pressao|aspirador de po|escritorio|igreja|idosos?|marmitex|marmitas?|academia)\b"
)
# "Casal"/"solteiro" só é problema quando o item não é de bebê nem diz que é infantil
# (berço acoplado à cama de casal e jogo de cama solteiro infantil podem)
_CASAL = re.compile(r"\b(casal|solteiro|solteirao|viuva)\b")  # tamanhos de cama de adulto
_ITEM_DE_BEBE = re.compile(r"\b(berco|co ?sleeper|moises|bebe conforto|carrinho|cadeirinha|trocador|fralda)")


# Boné, chapéu e afins: quase sempre adulto. Só passa com sinal claro de criança ("juvenil" não basta)
_ACESSORIO_CABECA = re.compile(r"\b(bones?|chapeus?|viseiras?|bucket|toucas?|gorros?)\b")
_CRIANCA_CLARO = re.compile(r"\b(infantil|infantis|crianca|criancas|kids|kid|bebe|bebes|baby|menino|meninos|menina|meninas)\b")


# "Baby" que não é bebê: peças de roupa adulta com "baby" no nome
_BABY_ADULTO = re.compile(r"\b(baby ?doll|short ?doll|baby ?look)\b")
# Sinais de roupa/item adulto: só passa com sinal claro de criança
_ADULTO = re.compile(r"\b(adultos?|plus size|sem bojo|com bojo|bojo|sensual|sexy|fita up|tapa seios?|"
                    r"(protetor|adesivo)e?s? (de|para) seios? (de )?silicone)\b")


# Cosmético e cabelo de adulto que vazam da categoria de higiene do bebê
_COSMETICO_ADULTO = re.compile(r"\b(men|anticaspa|antiqueda|barba|pos barba|desodorantes?|antitranspirante|tintura|"
                               r"coloracao|progressiva|alisamento|maquiagem|batom|rimel)\b")
_CABELO = re.compile(r"\b(shampoo|xampu|condicionador|leave ?in|creme (de|para) pentear|mascara capilar)\b")
_MARCA_BEBE = re.compile(r"\b(mustela|johnsons?|granado|pom pom|xuxinha|tra la la|galinha pintadinha|huggies|pampers|"
                         r"baruel|weleda|natura mamae|cetaphil baby|dove baby)\b")
# Produto para animais (ex.: "fralda para cachorra"): "para" + bicho, para não barrar pelúcia de cachorro nem Patrulha Canina
_PARA_ANIMAL = re.compile(r"\b(para|pra|p) (cachorr[oa]s?|caes|cao|gatos?|pets?|animais)\b|\b(cio|racao|tapete higienico)\b")
# Material de artesanato (novelo, fio) que aparece entre os brinquedos
_ARTESANATO = re.compile(r"\b(novelos?|barbante|fio (de )?malha|linha (de|para) croche|chenille)\b")


def fora_da_faixa(titulo, categoria, regra=None):
    """Motivo para pular produtos que não são do universo infantil (ou None).

    Vale para tudo (itens de casa/adulto que vazam das categorias de bebê) e,
    nas áreas novas, exige sinal de produto infantil no título.
    No nicho de casa (Moraconchê) a regra é outra: ver fora_da_casa."""
    from . import nicho
    if nicho.config("regra", "infantil") == "casa":
        return fora_da_casa(titulo)
    t = _BABY_ADULTO.sub(" ", normalizar(titulo))
    if _ADULTO.search(t) and not _CRIANCA_CLARO.search(t):
        return "roupa/item adulto"
    if _ACESSORIO_CABECA.search(t) and not _CRIANCA_CLARO.search(t):
        return "boné/chapéu sem ser infantil"
    if _PARA_ANIMAL.search(t):
        return "produto para animais"
    if _COSMETICO_ADULTO.search(t) and not _CRIANCA_CLARO.search(t):
        return "cosmético de adulto"
    if not _INFANTIL.search(t):
        if _CASA_ADULTO.search(t) or (_CASAL.search(t) and not _ITEM_DE_BEBE.search(t)):
            return "item de casa/adulto (fora do nicho)"
        if _CABELO.search(t) and not _MARCA_BEBE.search(t):
            return "produto de cabelo sem ser infantil"
        if _ARTESANATO.search(t):
            return "material de artesanato"
    if regra == "game" or categoria == "game":
        if _GAMES_FORA.search(t) or not _GAMES_OK.search(t):
            return "game fora da lista infantil"
    elif regra in ("infantil", True) and not _INFANTIL.search(t):
        return "não parece infantil"
    return None


# --- Moraconchê (nicho de casa, 29/11) ---
# Sinal de que o produto é da casa: cômodos, móveis, utensílios, cama/mesa/banho, limpeza, decoração, eletro, jardim.
_CASA = re.compile(
    r"\b(casa|lar|cozinha|banheiro|lavanderia|quarto|sala|varanda|jardim|quintal|escritorio em casa|"
    r"panelas?|frigideiras?|facas?|tabuas?|potes?|tempero|escorredor|talher(es)?|pratos?|copos?|xicaras?|canecas?|"
    r"garrafas?|airfryer|air fryer|formas?|assadeiras?|liquidificador|mixer|batedeira|cafeteira|chaleira|sanduicheira|"
    r"torradeira|(multi)?processador(es)? de (alimentos?|comida|legumes)|processador eletrico|espremedor|ralador|utensilios?|marmiteira|lancheira termica|espumador|moedor|leiteira|cafe|confeitar|confeitaria|"
    r"mop|rodo|vassouras?|escovas? de limpeza|esponjas?|panos?|limpeza|aspirador|baldes?|lixeiras?|saco de lixo|"
    r"varal|cestos?|prendedor|cabides?|tabua de passar|ferro de passar|"
    r"toalhas?|tapetes?|capacho|chuveiro|ducha|saboneteira|porta (shampoo|papel|tempero|talher|escova|controle|retrato)|"
    r"organizador(es|a|as)?|caixas? organizadoras?|gavetas?|sapateira|prateleiras?|nichos?|cabideiro|rack|estante|"
    r"jogo de cama|lencol|lencois|edredom|cobertor|mantas?|travesseiros?|colchao|cortinas?|fronhas?|almofadas?|"
    r"vasos?|quadros?|espelhos?|decorativ[oa]s?|decoracao|plantas?|arranjos?|velas?|difusor|relogio de parede|"
    r"luminarias?|lampadas?|abajur|refletor|arandela|pendente|fita de led|"
    r"ventilador|aquecedor|umidificador|purificador|geladeira|fogao|micro.?ondas|lava.?loucas|maquina de lavar|"
    r"mesa|cadeiras?|sofa|poltrona|puff|comoda|guarda.?roupa|cama|banqueta|"
    r"furadeira|parafusadeira|ferramentas?|mangueira|regador|torneira|fechadura|campainha|"
    r"smart ?tvs?|televisao|televisor(es)?|"
    # 02/12 (aprovado pelo Leonardo): eletro ampliado, área externa, móveis, utilidades, home office e casa inteligente
    r"freezer|cooktop|forno eletrico|secadora|lava e seca|ar.?condicionado|climatizador|bebedouro|adega|robo aspirador|"
    r"churrasqueira|grelha|espetos?|cortador de grama|aparador de grama|rede de descanso|redes de dormir|ombrelone|"
    r"guarda.?sol|jardineira|piscina|"
    r"painel (de |para )?tv|rack (de |para )?tv|criado.?mudo|mesa de cabeceira|armarios?|aparador|cama box|box casal|"
    r"escadas?|extensao eletrica|extensao|filtro de linha|regua de tomadas?|adaptador de tomada|tomadas?|fita veda|"
    r"veda tudo|manta asfaltica|silicone (de )?vedacao|carrinho de feira|pilhas?|fita isolante|buchas?|parafusos?|"
    r"escrivaninha|home office|cadeira (de )?escritorio|cadeira gamer|mesa (de )?escritorio|mesa (para )?computador|"
    r"suporte (para |de )?(notebook|monitor)|apoio de pes?|"
    r"alexa|echo dot|echo pop|assistente virtual|inteligentes?|smart home|cameras? (de )?seguranca|camera ip|"
    r"camera wi.?fi|olho magico|interfone|video porteiro|saco a vacuo|espanador|desentupidor|flanelas?)\b"
)
# 02/12: beleza e cuidado pessoal ficam SEMPRE fora, mesmo com palavra de casa no meio do título
# ("Coletor Sugador Aspirador de Pó para Unha", "Cílios ... Ventilador", "Esponja ... Maquiagem")
_BELEZA = re.compile(r"\b(cilios|unhas?|manicure|esmaltes?|maquiagem|batom|perfumes?|sobrancelhas?|delineador|rimel|"
                     r"depilador|depilacao|barbeador|chapinha|secador de cabelo|babyliss|alongamento|extensoes de)\b")
# O que não é de casa mesmo quando aparece num canal de achadinhos: moda, beleza, eletrônico pessoal, carro, pet.
_NAO_CASA = re.compile(
    r"\b(camisetas?|camisas?|calcas?|vestidos?|blusas?|saias?|shorts?|bermudas?|jaquetas?|moletom|tenis|sandalias?|"
    r"chinelos?|sapatos?|botas?|meias?|cuecas?|calcinhas?|biquini|maio|bones?|relogio de pulso|smartwatch|pulseiras?|"
    r"colar|brincos?|aneis?|bijuterias?|joias?|oculos|"
    r"maquiagem|batom|perfumes?|esmaltes?|cilios|delineador|rimel|secador de cabelo|chapinha|prancha de cabelo|"
    r"escova secadora|barbeador|depilador|"
    r"celular|smartphone|iphone|capinhas?|pelicula|fones?|headset|notebook|tablet|videogame|console|controle de (ps|xbox)|"
    r"capacete|bicicleta|"
    r"cachorr[oa]s?|gatos?|pets?|racao|coleira)\b"
)
# Carro e moto ficam fora mesmo com palavra de casa ("caixa de ferramentas para reparo de carros")
_VEICULO = re.compile(r"\b(carros?|automotiv[oa]s?|automoveis|veicular|veiculos?|motos?|motocicletas?|pneus?|"
                      r"estepe|para.?brisa|retrovisor|"
                      # 01/12: bicicleta sempre fora ("tamanho do quadro" casava com quadro decorativo)
                      r"bicicletas?|bikes?|patinetes?|scooters?|capacetes?|"
                      # 02/12: peça de moto/carro ("Escapamento Escape Eletrônico ... Ronco Esportivo")
                      r"escapamentos?|ronco esportivo|farol de milha|som automotivo)\b")
_PET = re.compile(r"\b(cachorr[oa]s?|caes|cao|gatos?|pets?|racao|coleira|caixa de areia|arranhador)\b")
# Guardar/organizar coisas de criança é de casa (organizador de brinquedos pode sair nos dois)
_GUARDA_COISAS = re.compile(r"\b(organizador(es|a|as)?|caixas?|bau|prateleiras?|cestos?|nichos?|estante)\b")
# Coisa de criança é do Chocalho (pode sair nos dois só se também for de casa, ex.: organizador de brinquedos).
_DE_CRIANCA = re.compile(r"\b(brinquedos?|bonecas?|infantil|infantis|bebes?|baby|fraldas?|kids)\b")


# O que o produto É (01/12, pedido do Leonardo: "ler o título inteiro, não partes"): o começo do título, antes dos
# atributos ("com", "para", vírgula, " - "...). "Bicicleta Aro 29 ... Tamanho do Quadro 17" é bicicleta, não quadro;
# "Rack Bancada Para Tv" é rack. Quem classifica olha primeiro o núcleo e só usa o resto do título se ele não decidir.
_FIM_DO_NUCLEO = {"com", "para", "pra", "c/", "p/", "sem", "ate", "que"}


# Palavras de embalagem: só decidem o que o produto é quando nada mais no núcleo decide ("Jogo de Lençol" é cama,
# "Conjunto de Talheres" é cozinha; "Jogo de Bingo" segue sendo jogo).
EMBALAGEM = re.compile(r"^(kits?|combos?|conjuntos?|jogos?|pares?|pacotes?|caixas?|cx)$")


def primeiro_no_nucleo(achados):
    """achados = [(match, valor)] no núcleo. O que vem primeiro, sem contar palavras de embalagem se houver outra."""
    fortes = [a for a in achados if not EMBALAGEM.match(a[0].group().strip())]
    return min(fortes or achados, key=lambda a: a[0].start())[1] if achados else None


def nucleo(titulo, palavras=6):
    """Começo do título (normalizado) que diz o que o produto é."""
    t = re.split(r"\s[-–|]\s|,\s|[|(+:]", titulo or "")[0]  # "3,00x2,50" não corta
    out = []
    for i, w in enumerate(normalizar(t).split()):
        if i >= 1 and w in _FIM_DO_NUCLEO:
            break
        out.append(w)
        if len(out) >= palavras:
            break
    return " ".join(out)


_CABECA_PULA = re.compile(r"^(\d+\w*|x|un|und|unid\w*|pcs?|pecas?|novo|nova|completo|completa|super|mini|premium|"
                          r"luxo|original|lindo|linda|top|de|do|da|dos|das|em|e|c/)$")


def cabeca(titulo, palavras=5):
    """02/12 (pedido do Leonardo: ler o nome inteiro, não pedaços): o que o produto É, pelo começo do título.
    Pula embalagem, números e adjetivos do começo ("Kit 4", "Jogo Completo de") e devolve as primeiras palavras, com o
    complemento ("descanso de panela", "tabua de pao", "cesto para air fryer"). A palavra que decide é a PRIMEIRA:
    "de panela" depois de "descanso" diz para que serve, não o que é."""
    t = re.split(r"\s[-–|]\s|,\s|[|(+:]", titulo or "")[0]
    ws = normalizar(t).split()
    i = 0
    # pula embalagem, adjetivos e quantidades ("1/2/5", "KIT3/5/10", "40 Peças / 46 Peças", "1 a 10 Metros", "2L/3L")
    while i < len(ws) and (EMBALAGEM.match(ws[i]) or _CABECA_PULA.match(ws[i]) or re.search(r"\d", ws[i])
                           or ws[i] in ("/", "a", "ou", "unid", "unidades", "pecas", "pcs", "metros", "kits")):
        i += 1
    return " ".join(ws[i:i + palavras]) if i < len(ws) else " ".join(ws[:palavras])


def fora_da_casa(titulo):
    """Motivo para pular produtos que não são de casa (ou None). Na dúvida, fica de fora.
    Decide pelo núcleo (o que o produto é); o resto do título só entra quando o núcleo não diz."""
    t = normalizar(titulo)
    n = nucleo(titulo)
    if _PET.search(t):
        return "produto para pet"
    if _VEICULO.search(t):
        return "veículo (carro, moto, bicicleta)"
    if _BELEZA.search(t) and not _GUARDA_COISAS.search(nucleo(titulo)):  # organizador de perfumes é de casa
        return "não é de casa (beleza ou cuidado pessoal)"
    nao, sim = _NAO_CASA.search(n), _CASA.search(n)
    if nao and (not sim or nao.start() < sim.start()):  # vale o que vem primeiro: "Suporte Celular ... Smart Tv" é celular
        return "não é de casa (moda, beleza, eletrônico ou carro)"
    if _DE_CRIANCA.search(n) and not _GUARDA_COISAS.search(t):
        return "produto infantil (é do Chocalho)"
    if sim:
        return None
    casa = _CASA.search(t)
    if _NAO_CASA.search(t) and not casa:
        return "não é de casa (moda, beleza, eletrônico ou carro)"
    if _DE_CRIANCA.search(t) and not _GUARDA_COISAS.search(t):
        return "produto infantil (é do Chocalho)"
    if not casa:
        return "não parece de casa"
    return None


# Palavras de roupa que aparecem em títulos que NÃO são roupa (30/11): lava-roupas, guarda-roupa, colônia "body splash",
# "conjunto bebê conforto", saquinho de roupa molhada, "mesa tênis", laço de cabelo... Usado no emoji/categoria da Shopee
# (`shopee_ofertas.categoria_do_titulo`) e nas frases de roupa/calçado (`mensagens.BANCO`).
NAO_E_ROUPA = (r"lava roupa|sabao|amaciante|porta roupa|guarda roupa|cesto|organizador|saquinhos?|saco|envelope|"
               r"bolsa maternidade|mala|body splash|colonia|alimentacao|ferramenta|caneta|cabelo|xuxinha|pulseira|"
               r"faixinha|joelheira|papel de parede|bebe conforto|cadeirinha|ping pong|raquete|frescobol|peteca|"
               r"fingerboard|skate de dedo|hot wheels|mesa tenis|tenis de mesa|trava|cadeado|para montar|de montar|"
               r"brinquedo|blocos?|lego|roupao|toalha|calca.{0,25}fralda|fralda.{0,10}calca")
