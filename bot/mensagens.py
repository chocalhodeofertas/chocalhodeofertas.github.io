"""Textos das postagens do Chocalho de Ofertas."""
import html
import random
import re
from urllib.parse import quote

from .filtros import NAO_E_ROUPA

NOME_CANAL = "Chocalho de Ofertas"

# Frases da marca (o chocalho). As que falam de preço caindo só entram quando
# o anúncio mostra o preço "de" (cláusula 5.4: nada além do que o anúncio diz).
ABERTURAS_PRECO = [
    "🪇 O chocalho tocou: preço caiu!",
    "🪇 Chacoalhou o preço!",
    "🪇 Chocalhou, baixou!",
    "🪇 Tchic-tchic: o preço caiu!",
    "🪇 Esse preço fez barulho!",
    "🪇 Balançou o chocalho e o preço desceu",
    "🪇 Ouviu esse barulhinho? É desconto",
    "🪇 Preço chacoalhado, bolso feliz",
    "🪇 Sacudimos o preço pra você",
    "🪇 Chocalhada de desconto!",
]
ABERTURAS = ABERTURAS_PRECO + [
    "👶 Achadinho pro pequeno",
    "🧸 Oferta boa pra família",
    "💛 Pra economizar sem chorar",
    "🪇 Olha o que o chocalho achou",
    "🪇 Chocalho de olho nessa",
]
# Com o produto no meio: "{alvo}" vira "da fralda", "do berço"...
MODELOS_ALVO = [
    "🪇 Chacoalhou o preço {alvo}!",
    "🪇 O preço {alvo} fez barulho!",
    "🪇 Balançou o chocalho e o preço {alvo} caiu",
    "🪇 Tchic-tchic: caiu o preço {alvo}!",
]

# Frases que combinam com O PRODUTO (pelo título). Só clima e uso, nunca
# características técnicas ou promessas (cláusula 5.4). Primeiro que casar vale.
FRASES_PRODUTO = [
    # Acessórios primeiro (o título costuma citar o item "grande" onde eles vão)
    (r"porta.?dent|guarda.?dent|fada do dente|album dental|dentinhos? de leite|dentes? de leite", None,
     ["🦷 Pra guardar o primeiro dentinho", "🧚 A Fada do Dente aprova", "🦷 Lembrança do primeiro dentinho"]),
    (r"trocador", "do trocador", ["🧷 Pra trocar fralda em qualquer lugar", "🧷 Troca de fralda sem perrengue"]),
    (r"organizador|cesto|porta fralda|porta treco", None, ["🧺 Pra deixar tudo organizado", "🧺 Cada coisa no seu lugar"]),
    (r"mosquiteiro|tela mosquiteira", "do mosquiteiro", ["🦟 Pra deixar os mosquitos longe", "🌙 Soninho sem pernilongo"]),
    (r"bolsa maternidade|mochila maternidade", "da bolsa maternidade",
     ["👜 Pra levar tudo do bebê", "👜 Pra saída da maternidade"]),
    (r"retrovisor", "do retrovisor", ["🚗 Pra ver o bebê no banco de trás", "🚗 Pras voltinhas de carro"]),
    (r"\bmobile\b", "do móbile", ["🌙 Pra olhar lá do berço", "🎵 Pro berço ficar mais divertido"]),
    (r"tapete (de )?atividades|ginasio", "do tapetinho", ["🧸 Pra hora de brincar no chão", "🧸 Pro tempo de barriguinha",
                                                          "🎵 Brincar e descobrir"]),
    (r"kit berco|protetor de berco|lencol (de |para )?berco|edredom infantil", None,
     ["🛏️ Pro berço ficar lindo", "🛏️ Pro enxoval do quarto", "🌙 Pro soninho mais gostoso"]),
    (r"travesseiro", "do travesseiro", ["😴 Pro soninho mais tranquilo", "🌙 Bons sonhos pro pequeno"]),
    (r"colchao", "do colchão", ["🌙 Pro soninho do bebê", "😴 Pra dormir gostoso"]),
    (r"mordedor", "do mordedor", ["🦷 Pra fase dos dentinhos", "🦷 Pros dentinhos que estão chegando"]),
    (r"chocalho", "do chocalho", ["🪇 Chocalho que chacoalha o preço!", "🪇 Pra fazer barulhinho"]),
    (r"termometro", "do termômetro", ["🌡️ Pra ter em casa", "🌡️ Pra farmacinha do bebê"]),
    (r"aspirador nasal|lavagem nasal", None, ["👃 Pra cuidar do narizinho", "👃 Pra farmacinha do bebê"]),
    (r"pomada|assadura", "da pomada", ["🧴 Pro bumbum do bebê", "🧴 Pra deixar no trocador"]),
    (r"shampoo|sabonete|condicionador|hidratante|colonia|locao", None,
     ["🫧 Pra aquele cheirinho de bebê", "🛁 Pra hora do banho", "🫧 Banho gostoso, cheirinho bom"]),
    (r"toalha (de )?banho|roupao", None, ["🛁 Pro pós-banho quentinho", "🧸 Quentinho depois do banho"]),
    (r"lencos? umedecid|toalhas? umedecid", "do lencinho", ["🧻 Lencinho nunca sobra", "🧻 Pra bolsa, pro carro, pro trocador",
                                                          "🧻 Pra ter sempre à mão"]),
    (r"\bfraldas?\b", "da fralda", ["🧷 Estoque de fralda garantido", "🧷 Fralda nunca é demais",
                                     "🧷 Pra quem troca fralda o dia todo", "🧷 Hora de abastecer o estoque"]),
    (r"banheira|kit banho", "da banheira", ["🛁 Pra hora do banho ficar mais fácil", "🛁 Banho gostoso pro pequeno",
                                            "🛁 Pro banho de todo dia"]),
    (r"baba eletronica|baby monitor|camera (de )?bebe", "da babá eletrônica",
     ["👀 Pra ficar de olho no soninho", "🌙 Pra dormir mais tranquila", "👀 Pro olho no bebê, de qualquer cômodo"]),
    (r"cadeirinha de descanso|cadeira de descanso|descanso|balanco|bouncer", "da cadeirinha de descanso",
     ["😴 Pra hora de descansar", "🎵 Balancinho pro bebê relaxar", "😴 Pra ter as mãos livres um pouquinho"]),
    (r"cadeira(s)? de alimentacao|cadeirao", "da cadeira de alimentação",
     ["🥣 Pra hora da papinha", "🥄 Pra introdução alimentar", "🍽️ Pra comer junto com a família"]),
    (r"cadeirinha|bebe conforto|assento elevat|booster|cadeira (de|para) (carro|auto)", "da cadeirinha",
     ["🚗 Pra passear de carro com o pequeno", "🚗 Pras viagens em família", "🚗 Pro banco de trás"]),
    (r"carrinho de bebe|travel system", "do carrinho", ["🚼 Pros passeios com o pequeno", "🌳 Bora passear?",
                                                        "🚼 Pra sair de casa com mais facilidade"]),
    (r"cercadinho|chiqueirinho|cercado", "do cercadinho", ["🧸 Um cantinho só pra brincar", "🧸 Pra brincar no seu cantinho"]),
    (r"\bberco|moises|co sleeper", "do berço", ["🌙 Pro soninho do bebê", "🛏️ Pro cantinho de dormir",
                                                "🌙 Bons sonhos pro pequeno"]),
    (r"\bandador|empurrador|primeiros passos", "do andador", ["👣 Pros primeiros passinhos", "👣 Um passinho de cada vez"]),
    (r"prato|pratinho|talher|colher|babador|copo (de )?transicao", None,
     ["🥣 Pra hora da papinha", "🥄 Pra introdução alimentar", "🍽️ Pra hora de comer"]),
    (r"trava|protetor de tomada|protetor de quina|portao de seguranca", None,
     ["🏠 Pra casa ficar pronta pro pequeno explorar", "🏠 Pra deixar a casa à prova de curiosos"]),
    (r"fantasia", "da fantasia", ["🎭 Pra soltar a imaginação", "🎉 Pra festa à fantasia", "🦸 Pra brincar de ser herói"]),
    (r"piscina|\bboia\b", "da piscina", ["🏊 Pros dias de calor", "☀️ Pra refrescar o verão"]),
    (r"pula pula|cama elastica|trampolim", "do pula-pula", ["🤸 Pra gastar energia", "🤸 Pula, pula, pula!"]),
    (r"triciclo|bicicleta|patinete|motoca|velotrol", None, ["🚲 Pra pedalar por aí", "🚲 Bora dar uma volta?",
                                                          "🛴 Pra gastar energia ao ar livre"]),
    (r"\blego\b|blocos de montar|bloco de montar", "do LEGO", ["🧱 Pra montar e criar", "🧱 Peça por peça, horas de diversão"]),
    (r"\bboneca|\bbebe reborn", "da boneca", ["🎀 Pra brincar de faz de conta", "🎀 Pra cuidar da bonequinha"]),
    (r"cozinha (de )?brinquedo|cozinha infantil|comidinha|panelinha", "da cozinha", ["🍳 Pro chef mirim",
                                                                                     "🍳 Hoje o almoço é por conta deles"]),
    (r"hot wheels|carrinho (de )?controle|controle remoto|pista", None, ["🏎️ Pra acelerar a brincadeira", "🏁 Pra corrida em casa"]),
    (r"dinossauro|\bdino\b", "do dino", ["🦖 Pros fãs de dinossauro", "🦖 Rawr! Pra brincar de aventura"]),
    (r"pelucia|ursinho", "da pelúcia", ["🧸 Pra abraçar na hora de dormir", "🧸 Companheiro de soninho"]),
    (r"quebra cabeca|jogo da memoria|tabuleiro|jogo de cartas|\buno\b|\bstop\b", None,
     ["🎲 Pra brincar em família", "🧩 Pra noite de jogos", "🎲 Bora uma partida?"]),
    (r"montessori|didatico|educativo", None, ["🧠 Brincar e aprender", "🧩 Pra aprender brincando"]),
    (r"massinha|slime|kit pintura|lapis de cor|canetinha|giz de cera", None, ["🖍️ Pra colorir à vontade", "🎨 Pra criar sem parar"]),
    (r"\bps5\b|\bps4\b|playstation|xbox|nintendo|switch|console", None, ["🎮 Pra jogatina em família", "🎮 Diversão garantida"]),
    (r"pokemon", None, ["⚡ Pros colecionadores de Pokémon", "⚡ Temos que pegar!"]),
    (r"figurinha|album", None, ["⚽ Pra completar o álbum", "⭐ Bora trocar figurinha?"]),
    (r"\bmochila|lancheira|estojo|garrafinha", None, ["🎒 Pra volta às aulas", "🎒 Pro material escolar"]),
    (r"\blivro|colorir", None, ["📚 Hora da história", "📖 Pra ler juntinhos"]),
    (r"\bpiano|teclado infantil|guitarra|bateria (infantil|musical)|microfone|xilofone", None,
     ["🎶 Pro pequeno músico", "🎶 Pra fazer um som"]),
    (r"luminaria|luz noturna|abajur", None, ["🌙 Luzinha pro soninho", "🌙 Pro quarto ficar aconchegante"]),
    (r"lixeira", None, ["🧺 Pro trocador ficar organizado", "🏠 Pra deixar a casa em ordem"]),
    (r"\bbody|macacao|macaquinho|pijama|conjunto|vestido|camiseta|short|calca", None,
     ["👶 Look novo pro pequeno", "🧦 Eles crescem rápido, né?", "👕 Pra renovar o guarda-roupa"]),
    (r"tenis|sapato|sandalia|chinelo|pantufa|\bmeias?\b", None, ["👟 Pros pezinhos", "👣 Pros pezinhos que não param"]),
    (r"manta|cobertor", None, ["🧸 Quentinho pro pequeno", "🌙 Pra aconchegar na hora de dormir"]),
]
_FRASES_RE = None


def _frases_do_produto(titulo):
    import re
    from .filtros import normalizar

    global _FRASES_RE
    if _FRASES_RE is None:
        _FRASES_RE = [(re.compile(p), alvo, frases) for p, alvo, frases in FRASES_PRODUTO]
    t = normalizar(titulo)
    # O produto principal costuma vir primeiro no título ("Berço ... com
    # mosquiteiro"): vale o padrão que aparece mais cedo; empate, a ordem da lista.
    melhor = None
    for ordem, (padrao, alvo, frases) in enumerate(_FRASES_RE):
        m = padrao.search(t)
        if m and (melhor is None or (m.start(), ordem) < melhor[0]):
            melhor = ((m.start(), ordem), alvo, frases)
    return (melhor[1], melhor[2]) if melhor else (None, None)


# Chamadas por categoria: só clima, nunca fatos sobre o produto (cláusula 5.4)
CHAMADAS = {
    "fralda": ["🧷 Hora de abastecer o estoque de fraldas!", "🧷 Fralda com preço bom", "🧷 Pra quem troca fralda o dia todo"],
    "higiene": ["🛁 Pra hora do banho", "🫧 Cuidado com o bebê, economia pra família", "🛁 Pro kit de higiene do pequeno"],
    "roupa": ["👕 Look novo pro pequeno", "👗 Pra renovar o guarda-roupa dos pequenos", "🧦 Eles crescem rápido, né?"],
    "brinquedo": ["🧸 Pra brincar muito", "🎁 Ideia de presente", "🪀 Diversão pros pequenos"],
    "jogo": ["🎲 Pra brincar em família", "🧩 Pra animar a brincadeira", "🎁 Ideia de presente"],
    "quarto": ["🛏️ Pro cantinho do bebê", "🌙 Pro quarto do pequeno", "🧸 Pra deixar o quarto do bebê pronto"],
    "passeio": ["🚼 Pros passeios com o pequeno", "🚗 Pros passeios em família", "🌳 Bora passear?"],
    "alimentacao": ["🥣 Pra hora da papinha", "🍽️ Pra hora de comer", "🥄 Pra introdução alimentar"],
    "gestante": ["🤰 Pra mamãe que tá esperando", "💕 Pra gestação mais confortável", "🤰 Pro enxoval que tá chegando"],
    "game": ["🎮 Pra jogar em família", "🎮 Diversão garantida", "🎁 Ideia de presente"],
    "livro": ["📚 Hora da leitura", "📖 Pra ler juntinhos", "📚 Pra estante dos pequenos"],
    "escola": ["✏️ Pro material escolar", "🎒 Pra volta às aulas", "🖍️ Pra desenhar e criar"],
    "esporte": ["⚽ Pra gastar energia", "🏊 Pra brincar ao ar livre", "🚲 Bora se mexer?"],
    "casa": ["🏠 Pro cantinho dos pequenos", "🌙 Pro quarto das crianças", "🧺 Pra organizar a casa"],
    "festa": ["🎉 Pra festa ficar linda", "🎈 Pro aniversário", "🎁 Pra comemorar"],
}

# Cláusula 5.4 dos termos do ML: nas postagens, só informações que estão no anúncio.
# Decisão do Leonardo (15/11/2026): o selo "menor preço que o Chocalho viu em N dias" entra mesmo assim,
# porque é verdadeiro e tem base no histórico do próprio bot (ofertas.selo_menor_preco). Ele assume o risco.
# Nada além disso: sem "menor preço da história", sem "% abaixo do habitual".

EMOJI_CATEGORIA = {
    "fralda": "🧷",
    "higiene": "🛁",
    "roupa": "👕",
    "brinquedo": "🧸",
    "jogo": "🎲",
    "quarto": "🛏️",
    "passeio": "🚼",
    "alimentacao": "🥣",
    "gestante": "🤰",
    "game": "🎮",
    "livro": "📚",
    "escola": "✏️",
    "esporte": "⚽",
    "casa": "🏠",
    "festa": "🎉",
}


def brl(valor):
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _titulo_curto(titulo, limite=110):
    titulo = " ".join((titulo or "").split())
    return titulo if len(titulo) <= limite else titulo[: limite - 1].rstrip() + "…"


# Categoria do ML vale para a frase só quando o título confirma (20/11: um porta-dentes da categoria
# "quarto" saiu com "Pra deixar o quarto do bebê pronto"). Brinquedo tem frases que servem para tudo.
_CATEGORIA_LIVRE = {"brinquedo", "jogo", "game"}


def _categoria_confere(oferta):
    from .shopee_ofertas import categoria_do_titulo

    cat = oferta.categoria
    return cat in _CATEGORIA_LIVRE or (bool(cat) and categoria_do_titulo(oferta.titulo or "") == cat)


# Voz de cada nicho além do Chocalho (29/11). Moraconchê: calorosa, curta, de casa ("mora com você",
# "seu cantinho"), humor leve, sem gritar. Sem frases por produto: as do Chocalho falam de bebê.
VOZ_NICHO = {
    "moraconche": {
        "aberturas_preco": [
            "🏡 Baixou e já pode morar aí",
            "📉 O preço desceu, a casa agradece",
            "🏡 Caiu o preço, subiu o aconchego",
            "✨ Preço bom pra levar pra casa",
        ],
        "aberturas": [
            "🏡 Achado que mora com você",
            "🏡 Olha o que o Moraconchê achou pra sua casa",
            "🧺 Pra casa ficar do seu jeito",
            "✨ Esse vale um lugar na sua casa",
        ],
        "chamadas": {
            "cozinha": ["🍳 Pra cozinha ficar mais prática", "🥘 Pra cozinhar com gosto"],
            "limpeza": ["🧽 Pra faxina render mais", "✨ Casa limpa com menos esforço"],
            "lavanderia": ["🧺 Pro dia de lavar roupa", "👕 Pra lavanderia ficar em ordem"],
            "banheiro": ["🛁 Pro banheiro ficar um charme", "🧴 Pra organizar o banheiro"],
            "organizacao": ["📦 Cada coisa no seu lugar", "🗂️ Pra organizar sem complicar"],
            "quarto": ["🛏️ Pra dormir gostoso", "🌙 Pro quarto ficar aconchegante"],
            "decoracao": ["🪴 Pra casa ficar com a sua cara", "🖼️ Um toque a mais na decoração"],
            "iluminacao": ["💡 Pra iluminar o seu cantinho", "🕯️ Luz que deixa tudo mais aconchegante"],
            "eletro": ["🔌 Pra facilitar a rotina", "🌀 Pra casa ficar mais confortável"],
            "escritorio": ["💻 Home office mais confortável", "💻 Trabalhar de casa do jeito certo"],
            "moveis": ["🛋️ Um móvel que muda o cômodo", "🛋️ Casa mais completa"],
            "externa": ["🌳 Quintal pronto pra aproveitar", "☀️ Área externa do seu jeito"],
            "utilidades": ["🧰 Pra resolver as coisas de casa", "🧰 Aquele item que sempre falta"],
        },
        "emoji": {"cozinha": "🍳", "limpeza": "🧽", "lavanderia": "🧺", "banheiro": "🛁", "organizacao": "📦",
                  "quarto": "🛏️", "decoracao": "🪴", "iluminacao": "💡", "eletro": "🔌",
                  "escritorio": "💻", "moveis": "🛋️", "externa": "🌳", "utilidades": "🧰"},
    },
}


def _voz():
    from . import nicho
    return VOZ_NICHO.get(nicho.atual())


def emoji_categoria(categoria):
    voz = _voz()
    tabela = voz["emoji"] if voz else EMOJI_CATEGORIA
    return tabela.get(categoria, "✨")


# Frases do Moraconchê por produto (30/11): falam do que o produto resolve em casa, sem número nem promessa
# que o anúncio não garante (nada de "dura anos", "economiza X%", "em 5 minutos"). A ordem importa: o primeiro
# padrão que bater no título vence (acessórios e itens específicos antes dos genéricos).
FRASES_CASA = [
    # 02/12: produtos compostos e frequentes (o complemento muda o que é: "descanso DE PANELA" não é panela)
    (r"descanso de panela|suporte (de |para )?tampas?|porta tampas?", ["🍳 Tampa e colher sem sujar a bancada",
                                                                     "🍳 Fogão em ordem enquanto cozinha"]),
    (r"protetor (de |para )?fogao|protetor de boca", ["🔥 Fogão limpinho sem esfregar", "🔥 Gordura longe do fogão"]),
    (r"(tabua|bandeja) (de |para )?(cortar |corte )?pao|migalheira", ["🍞 Pão cortado sem farelo pela casa",
                                                                       "🍞 Pro café da manhã caprichado"]),
    (r"chuveiro (\w+ )*(piscina|jardim|externo)|ducha (de |para )?(piscina|jardim)",
     ["☀️ Pro banho de piscina no calor", "☀️ Quintal pronto pro verão"]),
    (r"toalhas? umedecidas?|lencos? umedecidos?", ["🧻 Pra ter sempre à mão", "🧻 Praticidade pro dia a dia"]),
    (r"tubetes?|lembrancinhas?", ["🎉 Lembrancinha de festa sem dor de cabeça", "🎉 Pra festa ficar caprichada"]),
    (r"(forma|papel) (de |para )?air ?fryer|forro|papel manteiga|tapete de silicone|cesto (de |para )?air ?fryer",
     ["🍟 Acessório que facilita a airfryer", "🍟 Airfryer mais fácil de limpar"]),
    (r"caneca misturadora|copo misturador", ["🥤 Mistura a bebida sem colher", "🥤 Shake e café batido na hora"]),
    (r"misturador manual|batedor( de| para)? (clara|ovos?)|fue", ["🥚 Massa e ovo batidos rapidinho", "🍰 Pra receita sair do papel"]),
    (r"chuveiro para os pes|escova (de |para )?banho|escova massageadora", ["🧼 Banho mais gostoso", "🧼 Autocuidado no banho"]),
    (r"picador|moedor de (carne|alimentos)", ["🔪 Pra picar tudo mais rápido", "🥕 Preparo sem sofrimento"]),
    (r"chave catraca|caixa de ferramentas?|jogo de chaves?", ["🔧 Pra resolver os consertos de casa",
                                                              "🔧 Aquele reparo sem chamar ninguém"]),
    (r"fita mangueira( de)? led|mangueira (de )?led", ["💡 Luz que muda o clima do cômodo", "💡 Cantinho iluminado"]),
    # 02/12: eletro grande, home office, casa inteligente, área externa, móveis e utilidades
    (r"smart ?tvs?|televis\w*|tv \d+", ["📺 Sessão de filme no sofá", "📺 Sala pronta pra maratona"]),
    (r"geladeiras?|refrigerador|freezer", ["🧊 Comida fresquinha por mais tempo", "🧊 Cozinha completa"]),
    (r"fogao(?! eletrico)|forno eletrico", ["🔥 Pra cozinhar com gosto", "🔥 Almoço caprichado em casa"]),
    (r"lava ?loucas?", ["🍽️ Adeus pia cheia", "🍽️ Louça lavada sem esforço"]),
    (r"secadora|lava e seca", ["🧺 Roupa seca até em dia de chuva", "🧺 Lavanderia rendendo mais"]),
    (r"ar ?condicionado|split", ["❄️ Casa fresquinha no calor", "❄️ Dormir bem no verão"]),
    (r"robo aspirador|aspirador robo", ["🤖 A casa se limpa enquanto você descansa", "🤖 Faxina no automático"]),
    (r"bebedouro", ["💧 Água geladinha sempre à mão", "💧 Água boa pra casa toda"]),
    (r"cadeira (de )?escritorio|cadeira gamer|cadeira ergonomica", ["💻 Home office sem dor nas costas",
                                                                      "💻 Trabalhar sentado com conforto"]),
    (r"escrivaninha|mesa (de )?escritorio|mesa (para )?computador", ["💻 Cantinho de trabalho em casa",
                                                                       "💻 Home office organizado"]),
    (r"suporte (para |de )?(notebook|monitor)", ["💻 Tela na altura certa", "💻 Postura melhor no home office"]),
    (r"alexa|echo (dot|pop|show)|assistente virtual", ["🗣️ Casa que obedece a sua voz", "🎶 Música e lembretes pela voz"]),
    (r"lampadas? (\w+ )?inteligentes?|tomadas? inteligentes?|interruptor inteligente", ["📱 Casa no controle do celular",
                                                                                         "📱 Liga e desliga sem levantar"]),
    (r"cameras? (de )?seguranca|camera (ip|wi ?fi)|camera inteligente", ["🔒 Casa de olho mesmo de longe",
                                                                         "🔒 Mais tranquilidade em casa"]),
    (r"fechadura|olho magico|video ?porteiro|interfone|campainha", ["🔒 Porta mais segura", "🔒 Mais segurança na entrada"]),
    (r"rede de (descanso|dormir)|rede (\w+ )?(casal|solteiro|algodao)", ["🌴 Cochilo de domingo garantido", "🌴 Descanso na varanda"]),
    (r"ombrelone|guarda ?sol", ["☀️ Sombra no quintal", "☀️ Área externa pronta pro verão"]),
    (r"cortador de grama|aparador de grama|rocadeira", ["🌱 Grama aparadinha", "🌱 Jardim em dia"]),
    (r"churrasqueira|grelha|espetos?|kit churrasco", ["🔥 Churrasco em casa", "🍖 Pro fim de semana com churrasco"]),
    (r"sofas?|sofa cama", ["🛋️ Sofá novo, sala nova", "🛋️ Pra esparramar no fim do dia"]),
    (r"poltronas?|puffs?", ["🛋️ Seu cantinho de leitura", "🛋️ Mais um lugar gostoso pra sentar"]),
    (r"rack|painel (de |para )?tv|estante (de |para )?tv", ["📺 Sala arrumada em volta da TV", "📺 Fios e controles no lugar"]),
    (r"comodas?|gaveteiro", ["🗄️ Gaveta pra tudo", "🗄️ Quarto mais organizado"]),
    (r"cama box|box (casal|solteiro|queen)|cama casal|cama solteiro", ["🛏️ Cama nova, sono novo", "🛏️ Pra dormir gostoso"]),
    (r"cadeiras?|banquetas?", ["🪑 Mais lugar pra sentar", "🪑 Mesa completa pra receber"]),
    (r"extensao|filtro de linha|regua de tomadas?|adaptador de tomada", ["🔌 Tomada onde você precisa",
                                                                          "🔌 Fim da briga pela tomada"]),
    (r"fita veda|veda tudo|manta asfaltica|silicone", ["🧰 Goteira e vazamento resolvidos", "🧰 Conserto sem chamar ninguém"]),
    (r"escadas?", ["🪜 Alcança o alto sem subir em cadeira", "🪜 Pra trocar lâmpada com segurança"]),
    (r"carrinho de feira|carrinho de compras", ["🛒 Compras sem peso no braço", "🛒 Feira mais leve"]),
    (r"pilhas?|baterias? recarregav\w*", ["🔋 Nunca mais ficar sem pilha", "🔋 Controle sempre funcionando"]),
    (r"utensilios?|espatulas?|conchas?", ["🥄 Cozinha equipada pro dia a dia", "🥄 Tudo à mão na hora de cozinhar"]),
    (r"talheres|faqueiro", ["🍴 Mesa posta pra receber", "🍴 Talher novo pra mesa toda"]),
    (r"assadeiras?|formas?( de bolo)?|refratarios?", ["🥧 Pro forno render mais", "🍰 Bolo e assado no capricho"]),
    (r"batedeira", ["🍰 Bolo caseiro com menos braço", "🍰 Pra receita sair do papel"]),
    (r"micro ?ondas", ["🍲 Esquentar a comida em minutos", "🍲 Praticidade na cozinha"]),
    (r"cozedor de ovos|maquina de waffles?|sanduicheira|grill|iogurteira|fabricante de iogurte",
     ["🥪 Lanche pronto rapidinho", "🍳 Café da manhã sem complicação"]),
    (r"fogao eletrico|cooktop", ["🔥 Uma boca extra quando precisa", "🔥 Cozinhar em qualquer cantinho"]),
    (r"churrasqueira", ["🔥 Churrasco em casa", "🍖 Pro fim de semana com churrasco"]),
    (r"purificador|filtro de agua", ["💧 Água geladinha e filtrada", "💧 Água boa sempre à mão"]),
    (r"adega", ["🍷 Vinho na temperatura certa", "🍷 Cantinho do vinho em casa"]),
    (r"copos? termicos?|canecas?( termicas?)?", ["🧊 Bebida gelada por mais tempo", "☕ Bebida na temperatura que você gosta"]),
    (r"capsulas?( de)? cafe|capsula reutilizavel", ["☕ Café de cápsula do seu jeito", "☕ Pro cantinho do café ficar completo"]),
    (r"maquina de lavar|lavadora|tanquinho", ["🧺 Dia de lavar roupa mais leve", "🧺 Lavanderia rendendo mais"]),
    (r"guarda ?roupas?|roupeiro|armarios?", ["🚪 Espaço pra guardar tudo", "🚪 Quarto mais organizado"]),
    (r"araras?|cabideiro", ["👗 Roupa pendurada e à vista", "👗 Closet improvisado do seu jeito"]),
    (r"mesa de cabeceira|criado ?mudo", ["🛏️ Tudo à mão do lado da cama", "🛏️ Quarto mais completo"]),
    (r"mesa de jantar|sala de jantar", ["🍽️ Mesa pra reunir a família", "🍽️ Almoço de domingo em casa"]),
    (r"mesa de centro|mesa aparador|aparador|mesinha", ["🛋️ Sala com mais charme", "🛋️ Um móvel que muda a sala"]),
    (r"capas? (de |para )?almofadas?", ["🛋️ Sofá de cara nova sem trocar nada", "🛋️ Muda a sala trocando só a capa"]),
    (r"peseira", ["🛏️ Cama arrumada de hotel", "🛏️ Um toque a mais na cama"]),
    (r"(protetor de )?colchao|colchoes", ["😴 Pra dormir melhor", "🛏️ Cama mais confortável"]),
    (r"sacos? a vacuo", ["📦 Roupa guardada ocupando pouco espaço", "📦 Armário com espaço sobrando"]),
    (r"ganchos?|suportes? (adesivo|de parede|organizador)|suporte de shampoo", ["📌 Pendura sem furar a parede",
                                                                               "📌 Cada coisa no seu gancho"]),
    (r"colmeias?|caixas? organizadoras?|cestos? organizador\w*", ["📦 Cada coisa no seu lugar",
                                                                    "🗂️ Abrir a gaveta e achar na hora"]),
    (r"blocos? sanitarios?|pastilhas? (sanitaria|de cloro)", ["🚽 Banheiro cheirosinho", "🚽 Vaso limpo por mais tempo"]),
    (r"espanador", ["🧹 Poeira longe dos cantos altos", "🧹 Tira o pó sem subir em cadeira"]),
    (r"refil (de |para )?mop", ["🧽 Mop de refil novo, faxina nova", "🧽 Pra faxina render mais"]),
    (r"forro|papel (manteiga|para air ?fryer)|tapete de silicone|cesto para air ?fryer", ["🍟 Acessório que facilita a airfryer",
                                                                                         "🍟 Airfryer mais fácil de limpar"]),
    (r"escorredor", ["🍽️ Louça secando sem tomar a pia toda", "🍽️ Pia livre depois do almoço"]),
    (r"torneira|chuveirinho|monocomando", ["🚰 Torneira nova muda a cara da pia", "🚰 Troca simples que renova o ambiente"]),
    (r"chaleira|jarra eletrica", ["☕ Água quente pro café sem esperar o fogão", "🍵 Chá e café sem complicação"]),
    (r"cafeteira|moedor|espumador|capsula", ["☕ Café passado do seu jeito", "☕ Pro cantinho do café ficar completo"]),
    (r"air ?fryer|fritadeira", ["🍟 Pra usar a airfryer todo dia", "🍗 Janta pronta sem sujar o fogão"]),
    (r"liquidificador|mixer|misturador|processador", ["🥤 Pra vitamina e suco do dia a dia", "🥣 Cozinha rendendo mais"]),
    (r"panela|frigideira|cacarola|wok", ["🍳 Pra renovar as panelas", "🥘 Panela nova, almoço caprichado"]),
    (r"tabua de passar|ferro de passar|vaporizador de roupa", ["👕 Roupa passada sem enrolação", "👔 Pra passar roupa mais rápido"]),
    (r"faca|tabua|descascador|ralador|fatiador|cortador de legumes", ["🔪 Pra picar tudo mais rápido", "🥕 Preparo sem sofrimento"]),
    (r"pote|hermetic\w*|marmita|porta mantimento|porta tempero|tempero", ["🫙 Despensa arrumada dá gosto de abrir",
                                                                         "🫙 Comida guardada do jeito certo"]),
    (r"garrafa termica|garrafa|squeeze|copo termico", ["🧊 Pra levar a bebida pra todo lado", "💧 Pra ter água sempre por perto"]),
    (r"lixeira", ["🗑️ Lixo escondido e organizado", "🗑️ Uma lixeira que não dá vergonha"]),
    (r"aspirador(?! robo)", ["🌀 Poeira e farelo sem vassoura", "🌀 Limpeza rápida no dia a dia"]),
    (r"mop|rodo|vassoura|esfregao", ["🧽 Pra faxina render mais", "✨ Chão limpo do jeito que você gosta"]),
    (r"escova|esponja|pano|microfibra|limpa vidro", ["🧽 Pra faxina render mais", "✨ Faxina mais prática"]),
    (r"varal|prendedor", ["👕 Roupa secando sem ocupar a casa", "🧺 Varal que cabe no seu espaço"]),
    (r"cestos? (de |para )?roupas?|cesto (de |para )?roupa suja", ["🧺 Roupa suja longe do chão", "🧺 Lavanderia em ordem"]),
    (r"cabide", ["👗 Guarda-roupa mais arrumado", "👔 Roupa pendurada do jeito certo"]),
    (r"sapateira", ["👟 Sapato no lugar e corredor livre", "👟 Fim da pilha de sapato na porta"]),
    (r"organizador|caixa organizadora|divisoria|gaveta", ["📦 Cada coisa no seu lugar", "🗂️ Abrir a gaveta e achar na hora"]),
    (r"prateleira|nicho|estante", ["🪵 Mais espaço na parede", "🪵 Parede que vira armário"]),
    (r"tapete|capacho", ["🏡 Um tapete muda o cômodo", "🏡 Chão mais bonito"]),
    (r"cortina blackout|blackout", ["🌙 Quarto escurinho pra dormir", "🪟 Luz de fora bem longe"]),
    (r"cortina|persiana", ["🪟 Luz na medida certa", "🌙 Pro quarto ficar mais aconchegante"]),
    (r"travesseiro", ["😴 Travesseiro novo, sono novo", "🛏️ Pra dormir gostoso"]),
    (r"jogo de cama|lencol|fronha", ["🛏️ Cama arrumada dá outro ânimo", "🛏️ Roupa de cama nova é outro sono"]),
    (r"edredom|cobertor|manta|colcha", ["🛋️ Pra se enrolar no sofá", "🌙 Pros dias frios"]),
    (r"almofada", ["🛋️ Sofá mais aconchegante", "🛋️ Um toque de cor na sala"]),
    (r"toalha de mesa|jogo americano|toalha de cozinha|pano de prato", ["🍽️ Mesa posta com capricho", "🍽️ Mesa arrumada pro almoço"]),
    (r"toalhas?(?! umedecid)", ["🛁 Toalha nova pro banho", "🛁 Banheiro com cara de hotel"]),
    (r"chuveiro|ducha", ["🚿 Chuveiro novo pro banho de todo dia", "🚿 Banho que dá vontade de demorar"]),
    (r"banheiro|saboneteira|porta shampoo|porta escova", ["🧴 Banheiro organizado sem esforço", "🛁 Pro banheiro ficar um charme"]),
    (r"ventilador|climatizador", ["🌀 Pra encarar o calor", "🌬️ Vento bom nos dias quentes"]),
    (r"aquecedor", ["🔥 Pros dias frios", "🔥 Pra encarar o inverno"]),
    (r"umidificador|difusor|aromatizador", ["🌿 Cheirinho de casa arrumada", "🌿 Pra casa ficar mais gostosa"]),
    (r"luminarias? solar(es)?|luz solar|refletor solar|lampadas? solar(es)?", ["☀️ Luz no quintal sem fio e sem tomada", "🌙 Jardim iluminado à noite"]),
    (r"fita de led|fita led", ["💡 Luz que muda o clima do cômodo", "💡 Cantinho iluminado"]),
    (r"luminaria|abajur|lampada|pendente|arandela|refletor", ["💡 Pra iluminar o seu cantinho", "🕯️ Luz que deixa tudo mais aconchegante"]),
    (r"vaso(?! sanitario)|planta|arranjo", ["🪴 Verde pra casa", "🪴 Casa com mais vida"]),
    (r"quadro|espelho|relogio de parede|porta retrato", ["🖼️ Parede com a sua cara", "🖼️ Um detalhe que muda a sala"]),
    (r"furadeira|parafusadeira|ferramenta|jogo de chave", ["🔧 Pra resolver os consertos de casa", "🔧 Aquele reparo sem chamar ninguém"]),
    (r"mangueira|regador|jardim", ["🌱 Jardim em dia", "🌱 Regar as plantas sem bagunça"]),
]
# 02/12: o padrão tem de casar no COMEÇO da cabeça do título (`filtros.cabeca`: o que o produto é). Antes valia
# qualquer palavra do começo e, sem nada, do título inteiro: "Descanso de Panela" saía com frase de panela nova e
# "Tubete ... Porta Temperos" com frase de pote. Sem cabeça conhecida, não há frase de produto (fica a da marca).
_FRASES_CASA = [(re.compile(rf"^({p})(s|es)?\b"), f) for p, f in FRASES_CASA]


def frases_casa(titulo):
    """Frases do produto pelo que ele é (cabeça do título); None se o bot não sabe com certeza."""
    from .filtros import cabeca
    t = cabeca(titulo)
    for padrao, frases in _FRASES_CASA:
        if padrao.search(t):
            return frases
    return None


def _abertura_nicho(oferta, rng, voz):
    """Moraconchê: 70% frase do produto; sem produto conhecido, 60% chamada da categoria; senão a frase da marca."""
    tem_de = bool(oferta.preco_de)
    marca = voz["aberturas"] + (voz["aberturas_preco"] if tem_de else [])
    sorte = rng.random()
    do_produto = frases_casa(oferta.titulo) if voz is VOZ_NICHO.get("moraconche") else None
    if do_produto:
        return rng.choice(do_produto) if sorte < 0.7 else rng.choice(marca)
    # 02/12: sem saber com certeza o que o produto é, não arrisca frase de cômodo ("Pro cantinho do café" saiu em
    # utensílio de silicone): fica a frase da marca, que vale para qualquer produto da casa
    return rng.choice(marca)


# ---------- Estilos de copy (29/11, prévia para o Leonardo; liga com COPY_ESTILOS=1) ----------
# Cada estilo só entra quando o fato que ele usa é verdadeiro para a oferta. Nada de "últimas unidades",
# "estoque acabando", "exclusivo" ou "secreto": o bot não sabe estoque e a oferta é pública.
ESTILOS = ("beneficio", "prova_social", "menor_preco", "urgencia", "curiosidade", "humor", "padrao")
NOME_ESTILO = {"beneficio": "Benefício", "prova_social": "Prova social", "menor_preco": "Menor preço",
               "urgencia": "Urgência real", "curiosidade": "Curiosidade", "humor": "Humor", "padrao": "Padrão"}
CURIOSIDADE = ["👀 Já conhecia esse?", "🤔 Olha que achado", "👀 Esse aqui chamou a atenção do chocalho",
               "🔎 Achadinho que você talvez não conhecia"]
# Banco de frases por grupo de produto (29/11, escrito pelo Claude para o Leonardo aprovar).
# (padrão no título normalizado, exclusões ou None, humor, curiosidade). O primeiro grupo que casa vale.
# Regra das frases: brincadeira com a rotina da família; nada de promessa sobre o produto (saúde, segurança,
# durabilidade, qualidade), número, estoque, "todo mundo" ou exclusividade. Sem 🍼 e sem mamadeira/chupeta/bico/leite.
BANCO = [
    (r"baba eletronica|camera (de )?(seguranca )?(bebe|baba)", None,
     ["😴 Pra você dormir de olho no bebê (quase literalmente)", "👀 Espiar o soninho sem abrir a porta",
      "🕵️ Modo detetive da madrugada: ativado"],
     ["👀 Já pensou em olhar o bebê de outro cômodo?", "📱 E se o soninho coubesse na tela do celular?"]),
    (r"\bfraldas?\b", r"trocador|lixeira|porta|bolsa|pano|bolo de fralda|organizador|toalha|ombro",
     ["🧷 Fralda: some mais rápido que o fim de semana", "🧷 O item mais consumido da casa (depois do café)",
      "🧷 Gaveta de fralda cheia é paz de espírito", "🧷 Contador de fraldas: perdemos a conta faz tempo"],
     ["🧷 Já fez a conta de quantas fraldas vão por mês?", "🧷 Tá na hora de reabastecer a gaveta?"]),
    (r"lencos? umedecid|toalhas? umedecid", None,
     ["🧻 Lencinho: serve pra tudo, até pro que não é do bebê", "🧻 Mão de iogurte, cara de chocolate: chama o lencinho",
      "🧻 Bolsa sem lencinho? Nunca vi", "🧻 Do bumbum ao sofá: o curinga da casa"],
     ["🧻 Quantos pacotes vão por semana aí?", "🧻 A gaveta de lencinho tá cheia?"]),
    (r"assento redutor|redutor de vaso|troninho|penico", None,
     ["🚽 Desfralde: missão em andamento", "🚽 Tchau fralda, oi vaso sanitário", "🏆 Cada ida ao banheiro é uma vitória"],
     ["🚽 A fase do desfralde já chegou aí?", "🚽 Já começou o treino do banheiro?"]),
    (r"banheira|kit banho|shampoo|condicionador|sabonete|saboneteira|toalha|roupao|hidratante|creme|oleo|colonia|perfume",
     r"assadura|dental|dente",
     ["🛁 Hora do banho: molhar o banheiro é com eles", "🫧 Mais espuma, menos choro (a gente torce)",
      "🛁 O banheiro vira piscina e tá tudo bem", "🛁 Banho tomado, cheirinho de bebê no ar"],
     ["🫧 Como é a hora do banho aí: festa ou batalha?", "🛁 Já renovou o kit do banho?"]),
    (r"escova de dente|escova dental|creme dental|pasta de dente|dedeira", None,
     ["🪥 Escovar os dentes sem drama? A gente torce", "🪥 Missão dentinho limpo: aceita?"],
     ["🪥 Como anda a hora de escovar os dentes aí?"]),
    (r"\bberco|mini berco|colchao|grade de cama|grade de protecao|mosquiteiro|\bninho|naninha|moises|colchonete|travesseiro|luz noturna|"
     r"abajur|kit berco|protetor de berco", None,
     ["😴 Investimento oficial em noites de sono (dos pais)", "🌙 Boa noite pro bebê, boa noite pros pais (tomara)",
      "😴 O sonho de toda família: dormir", "🌙 O cantinho do soninho agradece"],
     ["🌙 Como anda o cantinho do sono aí?", "🌙 Já montou o quarto do bebê?"]),
    (r"\bmanta|cobertor|edredom|enxoval|lencol|fronha|cueiro", None,
     ["🧸 Cheirinho de enxoval novo", "🌙 Pra deixar o cantinho ainda mais aconchegante",
      "🤗 Aconchego em forma de enxoval"],
     ["🧸 Já começou a montar o enxoval?", "🌙 Falta alguma coisa no enxoval?"]),
    (r"trocador", None,
     ["🧷 Pit stop de troca: aberto 24 horas", "🧷 Estação de troca montada, equipe a postos"],
     ["🧷 Onde fica a troca de fralda aí em casa?"]),
    (r"cadeirinha (de|para|pra) (carro|auto)|bebe conforto|assento de elevacao|booster|cadeira (de|para) auto", None,
     ["🚗 Passageiro mais importante no banco de trás", "🚗 Pé na estrada com toda a família no lugar",
      "🚗 Quem escolhe a música da viagem agora?"],
     ["🚗 Vai pegar estrada nas férias?", "🚗 Tá na hora de trocar a cadeirinha?"]),
    (r"triciclo|bicicleta|bike|patinete|motoca|velotrol|bicicleta de equilibrio|skate|patins|jipe|carr\w* eletric|moto eletric|quadriciclo|capacete", r"fingerboard|skate de dedo",
     ["🚲 Pra gastar energia no quintal (deles, não a sua)", "🛴 O corredor de casa vira pista",
      "🚲 Os primeiros pedais a gente nunca esquece"],
     ["🚲 Já pensou nos primeiros pedais no parque?", "🛴 Quem aí já pede pra brincar lá fora?"]),
    (r"carrinho de bebe|carrinho de passeio|travel system|canguru|sling|carregador de bebe", r"eletric|jipe|motorizad|bateria",
     ["🌳 Passeio no parque: agora vai", "🚼 Bora dar uma volta no quarteirão?", "🌳 O bebê passeia, os pais respiram"],
     ["🌳 Qual vai ser o primeiro passeio?", "🚼 Já planejou o passeio do fim de semana?"]),
    (r"bolsa maternidade|mochila maternidade|frasqueira|saquinhos?|saco envelope|mala maternidade|organizador de mala|"
     r"mala (de )?(bebe|viagem)", None,
     ["👜 Bolsa de mãe: cabe tudo e mais um pouco", "👜 Pra sair de casa sem levar a casa inteira",
      "👜 Lencinho, troca de roupa, brinquedo... e ainda sobra espaço"],
     ["👜 O que não pode faltar na sua bolsa?"]),
    (r"cadeira de alimentacao|cadeirao|babador|pratinho|prato|talher|colher|\bcopo|"
     r"kit alimentacao|alimentacao|porta papinha|marmitinha", r"mamadeira|chupeta|bico",
     ["🍽️ Pra hora da comida não virar batalha campal", "🥄 Metade na boca, metade no chão: faz parte",
      "🍽️ O chão da cozinha também almoça"],
     ["🍽️ Como anda a hora da comida aí?", "🥄 Já tem o kit da mesa do pequeno?"]),
    (r"mordedor", None,
     ["🦷 Dentinho chegando, paciência também", "🦷 Pra fase do tudo na boca"],
     ["🦷 Os dentinhos já deram sinal aí?"]),
    (r"tapete de atividades|ginasio|tapete (de )?eva|tapete infantil|mobile|centro de atividades|cadeir\w* de descanso|bouncer|espreguicadeira", None,
     ["👶 O primeiro playground a gente monta na sala", "👶 Barriguinha pra baixo, curiosidade pra cima",
      "🧸 Um cantinho só deles no meio da sala"],
     ["👶 Já montou o cantinho de brincar?", "🧸 Onde o pequeno passa a maior parte do dia?"]),
    (r"\bandador|primeiros passos|empurrador", None,
     ["👣 Os primeiros passeios pela casa", "👣 Lá vem ele (ou ela) pela sala"],
     ["👣 Os primeiros passinhos já começaram aí?"]),
    (r"lixa de unha|cortador de unha|tesourinha|aspirador nasal|termometro|pomada|assadura|hipoglos|kit higiene|"
     r"kit de higiene", r"mamadeira|chupeta|bico",
     [],
     ["🧷 Já tem o kit de cuidados do bebê completo?", "🧸 Faltava esse no kit de cuidados?"]),
    (r"mochila|lancheira|estojo|caderno|lapis|material escolar|garrafinha|squeeze", r"maternidade|lixa|unha",
     ["🎒 Pra mochila chegar inteira até o fim do ano (o lanche, a gente não garante)",
      "🎒 Volta às aulas: a contagem regressiva começou", "📚 Pra lição de casa ter um pouco mais de charme"],
     ["🎒 A lista de material já chegou aí?", "🎒 Já escolheram a mochila do ano?"]),
    (r"cozinha|mercadinho|panelinha|comidinha|maquina de cafe|chazinho|caixa registradora", r"organizador",
     ["🍳 Chef mirim na área: prepare-se pra provar tudo", "☕ Cafezinho de mentirinha servido o dia todo",
      "🍳 O restaurante mais disputado da casa"],
     ["🍳 Qual vai ser o prato do dia do chef mirim?", "☕ Já tomou um cafezinho de faz de conta hoje?"]),
    (r"boneca|casa de boneca|barbie|bebe reborn|ursinho|pelucia|bichinho de pelucia", None,
     ["🧸 Aprovado pelo comitê oficial da diversão: as crianças", "🎀 Faz de conta liberado o dia inteiro",
      "🧸 Mais um membro pra família (de brinquedo)"],
     ["🎀 Qual vai ser a próxima história inventada?", "🧸 Já tem nome pra nova companhia?"]),
    (r"instrumento|teclado|piano|bateria|xilofone|violao|guitarra|microfone|chocalho|tambor|flauta", r"carro",
     ["🥁 Show ao vivo na sala, todos os dias", "🎶 A trilha sonora da casa vai mudar",
      "🪇 Barulho bom é barulho de criança brincando"],
     ["🎶 Já tem um pequeno músico aí?", "🪇 Qual vai ser o primeiro hit da casa?"]),
    (r"lego|blocos? de montar|pecas de montar|para montar|de montar|quebra cabeca|massinha|massa de modelar|kit de montar",
     None,
     ["🧱 Aviso aos pais: cuidado com a pecinha no chão", "🧩 Pra montar, desmontar e montar de novo",
      "🧱 Engenheiro mirim trabalhando na sala"],
     ["🧩 Qual vai ser a primeira construção?", "🧱 Já viu o que sai de uma caixa de pecinhas?"]),
    (r"carrinho|hot wheels|pista|caminhao|trator|garagem|carro de controle|carro controle", r"bebe|passeio|compras|moises|colchonete|fingerboard|skate de dedo",
     ["🚗 Corrida no tapete da sala: largada autorizada", "🚗 Cuidado onde pisa: tem carrinho no chão",
      "🚗 Vrum vrum: o barulho oficial da casa"],
     ["🏁 Já tem garagem pra tanto carrinho?", "🚗 Qual vai ser o próximo da coleção?"]),
    (r"piscina|boia|praia|baldinho", None,
     ["💦 O quintal vira clube no fim de semana", "☀️ Calor chegou, a criançada agradece", "☀️ Pro verão render no quintal"],
     ["💦 Já planejou o verão da criançada?", "☀️ E se o quintal virasse praia?"]),
    (r"barraca|cabana|tenda|toca", None,
     ["🏕️ A sala acaba de virar acampamento", "🏕️ Esconderijo oficial da casa: inaugurado"],
     ["🏕️ Já pensou num acampamento sem sair da sala?"]),
    (r"pula pula|cama elastica|escorregador|gangorra|balanco|playground|piscina de bolinha", r"descanso|cadeir",
     ["🤸 Energia infinita, finalmente um lugar pra gastar", "🤸 Pula, pula, pula... e os pais descansam um pouquinho"],
     ["🤸 Quanta energia tem aí pra gastar?"]),
    (r"trava|protetor de tomada|protetor de quina|portao|grade de escada|cantoneira", None,
     ["🔍 Explorador em ação: a casa precisa acompanhar", "🧒 Eles descobrem tudo, a gente se adianta"],
     ["🔍 O pequeno já começou a explorar a casa toda?"]),
    (r"\blivro|livrinho|historinha|biblia infantil|gibi", None,
     ["📖 Mais uma vez? Mais uma vez.", "📖 Hora da historinha antes de dormir", "📖 Uma história nova pro repertório"],
     ["📖 Qual é a história favorita aí?", "📖 Já tem um livro novo pra hora de dormir?"]),
    (r"fantasia", None,
     ["🦸 Super-herói em casa a partir de hoje", "👑 O personagem favorito agora mora aí"],
     ["🦸 Quem vai ser o personagem da vez?"]),
    (r"\b(tenis|sapato|sandalia|chinelo|pantufa|babuche|bota|sapatilha|crocs|meias?)\b",
     NAO_E_ROUPA + r"|bolinha|de mesa",
     ["👟 Pezinho cresce, sapato não: melhor pagar menos", "👟 Pé de criança cresce de um dia pro outro",
      "👣 Pros pezinhos que não param um minuto"],
     ["👟 Já mediu o pezinho esse mês?", "👣 Qual número tá agora aí?"]),
    (r"lava roupas?|sabao (liquido|em po|de coco|para roupa)|amaciante", None,
     ["🧺 Máquina de lavar: a funcionária do mês", "🧺 A pilha de roupinha não para, né?"],
     ["🧺 Quantas máquinas de roupinha vão por semana aí?"]),
    (r"\bbody|macacao|macaquinho|pijama|conjunto|vestido|camiseta|camisa|short|calca|legging|jaqueta|moletom|"
     r"saia|blusa|cueca|calcinha|roupas?\b|maio|sunga|biquini", NAO_E_ROUPA,
     ["👕 Eles crescem mais rápido do que a gente compra roupa", "👕 Troca de roupa número 3 do dia: normal",
      "🧺 Roupa limpa dura até o primeiro lanche"],
     ["👕 A gaveta de roupinha tá pedindo reforço?", "👕 O guarda-roupa já ficou pequeno?"]),
    (r"mesinha|mesa infantil|cadeira infantil|lousa|quadro|desenho|colorir|giz|canetinha|caneta", None,
     ["🖍️ Cantinho do artista: inaugurado", "🖍️ Melhor na folha do que na parede (a gente torce)"],
     ["🖍️ Já tem um cantinho de desenhar aí?"]),
    (r"brinquedo|\bjogo|laptop|tablet|pistola|lanca|bolha de sabao|slime|\bbola\b", None,
     ["🧸 Aprovado pelo comitê oficial da diversão: as crianças", "🎲 Pra tarde de chuva ter outra cara",
      "🧸 Mais um integrante pra caixa de brinquedos"],
     ["🎲 Qual é o brinquedo da vez aí?", "🧸 Já conhecia esse brinquedo?"]),
]
# Mantido para quem ainda lê a lista antiga (testes e prévias): só os grupos com humor
HUMOR = [(padrao, humor, fora) if fora else (padrao, humor) for padrao, fora, humor, _ in BANCO if humor]
_ultimo_estilo = [None]


def estilos_ligados():
    import os
    return os.environ.get("COPY_ESTILOS") == "1"


# Família de cada grupo do BANCO (pelo começo do padrão). Título que cai em famílias diferentes é ambíguo
# ("Conjunto de peças para montar": roupa + brinquedo; "Macacão praia": roupa + piscina): aí não vale frase de grupo.
FAMILIAS = {
    "baba eletronica": "cuidado", "\\bfraldas": "cuidado", "lencos? umedecid": "cuidado", "assento redutor": "cuidado",
    "banheira": "cuidado", "escova de dente": "cuidado", "lixa de unha": "cuidado", "trocador": "cuidado",
    "\\bberco": "sono", "\\bmanta": "sono",
    "cadeirinha (de|para": "passeio", "carrinho de bebe": "passeio", "bolsa maternidade": "passeio",
    "cadeira de alimentacao": "refeicao",
    "mordedor": "bebe", "tapete de atividades": "bebe", "\\bandador": "bebe",
    "cozinha": "brinquedo", "boneca": "brinquedo", "instrumento": "brinquedo", "lego": "brinquedo",
    "triciclo": "brinquedo", "carrinho|hot wheels": "brinquedo", "piscina": "brinquedo", "barraca": "brinquedo",
    "pula pula": "brinquedo", "brinquedo": "brinquedo",
    "trava": "casa", "mochila": "escola", "\\blivro": "escola", "mesinha": "escola",
    "fantasia": "roupa", "lava roupa": "cuidado", "\\b(tenis": "roupa", "\\bbody": "roupa",
}
COMBINAM = [{"brinquedo", "bebe"}, {"cuidado", "sono"}]  # mordedor com chocalho, tapete com piano; travesseiro com fronha


def familia(padrao):
    return next((f for ini, f in FAMILIAS.items() if padrao.startswith(ini)), padrao)


def _grupo(titulo):
    """(humor, curiosidade) do primeiro grupo do BANCO que casa com o título; ([], []) se nenhum ou se o título
    cai em famílias de produto diferentes (ambíguo: melhor a frase padrão do que uma piada do produto errado)."""
    import re
    from .filtros import normalizar, nucleo, primeiro_no_nucleo
    t = normalizar(titulo or "")
    # Primeiro pelo que o produto é (núcleo do título); o título inteiro só quando o núcleo não casa com nenhum grupo.
    # As exclusões ("fora") olham sempre o título inteiro.
    n = nucleo(titulo or "")
    no_titulo = [(padrao, humor, curiosidade) for padrao, fora, humor, curiosidade in BANCO
                 if re.search(padrao, t) and not (fora and re.search(fora, t))]
    no_nucleo = [a for a in no_titulo if re.search(a[0], n)]
    if no_nucleo:
        # o núcleo diz a família (a palavra que aparece primeiro: "Sapatilha ... Boneca" é sapato); dentro dela (ou de
        # uma que combina), vale o grupo mais específico do título inteiro
        primeiro = primeiro_no_nucleo([(re.search(a[0], n), a) for a in no_nucleo])
        fam = {familia(primeiro[0])}
        no_nucleo = [primeiro]
        compativeis = [a for a in no_titulo
                       if familia(a[0]) in fam or any(fam | {familia(a[0])} <= c for c in COMBINAM)]
        return (compativeis or no_nucleo)[0][1], (compativeis or no_nucleo)[0][2]
    achados = no_titulo
    if not achados:
        return [], []
    familias = {familia(p) for p, _, _ in achados}
    if len(familias) > 1 and not any(familias <= c for c in COMBINAM):
        return [], []
    return achados[0][1], achados[0][2]


def _humor(titulo):
    return _grupo(titulo)[0]


def _cupom_vence_hoje(oferta, agora=None):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    val = (getattr(oferta, "cupom", None) or {}).get("validade")
    if not val:
        return False
    try:
        fim = datetime.fromisoformat(val)
    except ValueError:
        return False
    agora = agora or datetime.now(ZoneInfo("America/Sao_Paulo"))
    if fim.tzinfo is None:
        fim = fim.replace(tzinfo=agora.tzinfo)
    return agora <= fim and fim.astimezone(agora.tzinfo).date() == agora.date()


def frases_estilo(oferta, estilo, agora=None):
    """Frases do estilo para ESTA oferta; lista vazia quando o fato que o estilo usa não existe."""
    if estilo == "beneficio":
        base = oferta.preco_de or getattr(oferta, "preco_normal", None)
        saida = []
        if base and base > oferta.preco and not getattr(oferta, "a_partir", False):
            economia, desc = base - oferta.preco, 1 - oferta.preco / base
            if desc >= 0.5:
                saida.append("💸 Pela metade do preço (ou menos)!")
            elif desc >= 0.45:
                saida.append("💸 Quase pela metade do preço")
            if economia >= 5:
                saida += [f"💸 {brl(economia)} a menos no carrinho", f"💸 Economia de {brl(economia)} nessa"]
        if getattr(oferta, "preco_pix", None):
            saida.append("💠 E no Pix fica ainda mais barato")
        return saida
    if estilo == "prova_social":
        mv = getattr(oferta, "mais_vendido", None)
        if mv and mv["posicao"] <= 5:  # ML (09/12): ranking de mais vendidos do próprio ML
            saida = [f"🏆 Tá entre os mais vendidos de {mv['categoria']} no Mercado Livre"]
            if mv["posicao"] == 1:
                saida.append(f"🏆 O mais vendido de {mv['categoria']} no Mercado Livre hoje")
            return saida
        nota, vendas = getattr(oferta, "nota", 0) or 0, getattr(oferta, "vendas", 0) or 0
        if getattr(oferta, "loja", "") != "shopee" or vendas < 1000 or nota < 4.7:
            return []
        n = str(round(nota, 1)).replace(".", ",")
        saida = [f"⭐ {_vendidos(vendas)} com nota {n}"]
        if nota >= 4.8:
            saida.append(f"⭐ Queridinho de quem já comprou: nota {n}")
        return saida
    if estilo == "menor_preco":
        dias = getattr(oferta, "selo_dias", None)
        return [f"📉 Melhor preço dos últimos {dias} dias por aqui", "📉 Tava esperando baixar? Baixou"] if dias else []
    if estilo == "urgencia":
        return ["⏰ O cupom vale só até hoje"] if _cupom_vence_hoje(oferta, agora) else []
    if estilo == "curiosidade":
        return list(_grupo(oferta.titulo)[1]) or list(CURIOSIDADE)
    if estilo == "humor":
        return _humor(oferta.titulo)
    return []


def estilos_possiveis(oferta, agora=None):
    return [e for e in ESTILOS if e == "padrao" or frases_estilo(oferta, e, agora)]


def escolher_estilo(oferta, rng, agora=None):
    """Sorteia entre os estilos que valem para a oferta, sem repetir o da oferta anterior."""
    possiveis = estilos_possiveis(oferta, agora)
    sem_repetir = [e for e in possiveis if e != _ultimo_estilo[0]] or possiveis
    estilo = rng.choice(sem_repetir)
    _ultimo_estilo[0] = estilo
    return estilo


_aberturas_feitas = {}
_frases_recentes = []  # últimas frases de estilo usadas: a mesma frase não volta antes de FRASES_SEM_REPETIR posts
FRASES_SEM_REPETIR = 40


def _frase_nova(frases, rng):
    """Uma frase que não saiu nos últimos posts; None se todas saíram há pouco."""
    novas = [f for f in frases if f not in _frases_recentes]
    return rng.choice(novas) if novas else None


def _lembrar_frase(frase):
    _frases_recentes.append(frase)
    del _frases_recentes[:-FRASES_SEM_REPETIR]


def _abertura(oferta, rng):
    if estilos_ligados() and not _voz():
        chave = (getattr(oferta, "id", None), round(oferta.preco, 2))
        if chave[0] and chave in _aberturas_feitas:  # mesma oferta = mesma frase no Telegram e no WhatsApp
            return _aberturas_feitas[chave]
        estilo = escolher_estilo(oferta, rng)
        frase = None
        if estilo != "padrao":
            from . import ia_copy
            frase = ia_copy.chamada(oferta, estilo, brl) or _frase_nova(frases_estilo(oferta, estilo), rng)
            if not frase:  # as frases desse estilo saíram há pouco: tenta outro estilo antes da padrão
                outros = [e for e in estilos_possiveis(oferta) if e not in ("padrao", estilo)]
                rng.shuffle(outros)
                frase = next((f for f in (_frase_nova(frases_estilo(oferta, e), rng) for e in outros) if f), None)
            if frase:
                _lembrar_frase(frase)
        if not frase:  # padrão: sorteia de novo algumas vezes para não repetir a de há pouco
            for _ in range(6):
                frase = _abertura_padrao(oferta, rng)
                if frase not in _frases_recentes:
                    break
            _lembrar_frase(frase)
        if len(_aberturas_feitas) > 500:
            _aberturas_feitas.clear()
        _aberturas_feitas[chave] = frase
        return frase
    return _abertura_padrao(oferta, rng)


def _abertura_padrao(oferta, rng):
    """Frase de abertura que combina com o produto.

    Com produto reconhecido: 55% frase do produto, 30% frase da marca com o
    produto ("Chacoalhou o preço da fralda!"), 15% frase geral da marca.
    Sem produto reconhecido: 60% chamada da categoria, 40% frase da marca.
    Frases de "preço caiu" só quando o anúncio mostra o preço "de".
    """
    voz = _voz()
    if voz:
        return _abertura_nicho(oferta, rng, voz)
    tem_de = bool(oferta.preco_de)
    marca = ABERTURAS if tem_de else [a for a in ABERTURAS if a not in ABERTURAS_PRECO]
    alvo, frases = _frases_do_produto(oferta.titulo)
    sorte = rng.random()
    if frases:
        if sorte < 0.55:
            return rng.choice(frases)
        if sorte < 0.85 and alvo and tem_de:
            return rng.choice(MODELOS_ALVO).format(alvo=alvo)
        return rng.choice(marca)
    proprias = CHAMADAS.get(oferta.categoria) if _categoria_confere(oferta) else None
    if proprias and sorte < 0.6:
        return rng.choice(proprias)
    return rng.choice(marca)


_NAO_E_FRALDA = (r"\b(pano|tecido|algodao|reutiliz\w*|ecologic\w*|piscina|natacao|praia|sunga|biquini|boca|ombro|"
                 r"porta|lixeira|lixo|bolsa|mochila|trocador|creme|pomada|cueiro|capa|calca plastica|boneca|"
                 r"brinquedo|geriatric\w*|adult\w*|aquecedor|dispenser|bordad\w*)\b")
_UNIDADE = r"(?:unidades?|unids?|unid|und|uni|un|fraldas|lencos|toalhas|toalhinhas|tiras|folhas)"


def preco_por_unidade(titulo, preco):
    """Para fralda descartável e lenço umedecido: (valor, rótulo), ex. (0.89, "por fralda").

    Só quando o título diz a quantidade sem ambiguidade; na dúvida (kit sem "N pacotes de M",
    dois números diferentes), não mostra nada."""
    import re
    from .filtros import normalizar

    t = normalizar(titulo)
    fralda = bool(re.search(r"\bfraldas?\b", t))
    lenco = bool(re.search(r"\b(lencos?|toalhas?|toalhinhas?) umedecid", t))
    if fralda == lenco or re.search(_NAO_E_FRALDA, t) or not preco:
        return None
    total = None
    m = re.search(r"\b(\d{1,2})\s*(?:x|pacotes? (?:de|com|c/)|pcts? (?:de|com|c/))\s*(\d{2,4})\b", t)
    if m:
        total = int(m.group(1)) * int(m.group(2))
    elif not re.search(r"\b(kit|combo|pacotes|pcts|fardo|caixa com|leve \d)", t):
        qtds = {int(q) for q in re.findall(r"\b(\d{2,4})\s*" + _UNIDADE + r"\b", t)}
        qtds |= {int(q) for q in re.findall(r"\bc/\s*(\d{2,4})\b", t)}
        if len(qtds) == 1:
            total = qtds.pop()
    if not total:
        return None
    if fralda:
        valor = float(preco) / total
        return (valor, "por fralda") if 8 <= total <= 400 and 0.35 <= valor <= 4 else None
    valor = float(preco) / total * 100
    return (valor, "a cada 100 lenços") if 20 <= total <= 3000 and 2 <= valor <= 50 else None


def _linhas_preco(oferta, negrito, riscado, codigo=lambda t: t):
    linhas = []
    if oferta.preco_de:
        pct = round(oferta.desconto * 100)
        linhas.append(f"De {riscado(brl(oferta.preco_de))} por {negrito(brl(oferta.preco))} (-{pct}%)")
    elif getattr(oferta, "a_partir", False):
        linhas.append(f"A partir de {negrito(brl(oferta.preco))}")
    else:
        linhas.append(f"Por {negrito(brl(oferta.preco))}")
    if getattr(oferta, "preco_pix", None):
        linhas.append(f"💠 {negrito(brl(oferta.preco_pix))} no Pix")
    if getattr(oferta, "preco_normal", None):
        linhas.append(f"📉 Baixou: vinha custando {brl(oferta.preco_normal)} no histórico do {_nome_nicho()}")
    if getattr(oferta, "selo_dias", None):
        linhas.append(f"📉 Menor preço que o {_nome_nicho()} viu em {oferta.selo_dias} dias")
    if getattr(oferta, "mais_vendido", None):
        from .destaques import linha
        linhas.append(linha(oferta.mais_vendido))
    por_un = None if getattr(oferta, "a_partir", False) else preco_por_unidade(oferta.titulo, oferta.preco)
    if por_un:
        linhas.append(f"🧮 Sai a {negrito(brl(por_un[0]))} {por_un[1]}")
    if getattr(oferta, "loja", "") == "shopee" and getattr(oferta, "vendas", 0):
        linhas.append(f"⭐ {str(round(oferta.nota, 1)).replace('.', ',')} · {_vendidos(oferta.vendas)}")
    entrega = [x for x, tem in (("🚚 Frete grátis", getattr(oferta, "frete_gratis", False)),
                                ("⚡ Full (entrega rápida)", getattr(oferta, "full", False))) if tem]
    if entrega:
        linhas.append(" · ".join(entrega))
    cp = getattr(oferta, "cupom", None)
    if cp and cp.get("origem") == "pagina":
        if cp.get("preco"):
            linhas.append(f"🎟️ Com cupom do anúncio: {negrito(brl(cp['preco']))}*")
        else:
            linhas.append(f"🎟️ Tem cupom de {negrito(cp['desconto'])} no anúncio*")
    elif cp:
        linhas.append(f"🎟️ Com o cupom {codigo(cp['codigo'])}: {negrito(brl(cp['preco']))}*")
    return linhas


def _nota_cupom(oferta):
    if (getattr(oferta, "cupom", None) or {}).get("origem") == "pagina":
        return "*Ative o cupom na página do produto antes de comprar."
    return "*Se o produto for elegível ao cupom. Confira no carrinho antes de pagar."


def _vendidos(n):
    if n >= 1000:
        mil = n // 1000
        return f"+{mil} mil vendidos"
    return f"+{(n // 100) * 100} vendidos"


def _nome_loja(oferta):
    return "na Shopee" if getattr(oferta, "loja", "") == "shopee" else "no Mercado Livre"


def montar_telegram(oferta, rng=random):
    """Legenda em HTML para o canal do Telegram (limite de 1024 caracteres)."""
    emoji = emoji_categoria(oferta.categoria)
    partes = [
        f"<b>{html.escape(_abertura(oferta, rng))}</b>",
        "",
        f"{emoji} {html.escape(_titulo_curto(oferta.titulo))}",
        "",
        *_linhas_preco(oferta, lambda t: f"<b>{t}</b>", lambda t: f"<s>{t}</s>", lambda t: f"<code>{t}</code>"),
        "",
        f'👉 <a href="{html.escape(oferta.link, quote=True)}">Ver oferta {_nome_loja(oferta)}</a>',
        "",
        *([f"<i>{_nota_cupom(oferta)}</i>"] if getattr(oferta, "cupom", None) else []),
        "<i>Preço e estoque podem mudar a qualquer momento. #publi · link de afiliado</i>",
    ]
    return "\n".join(partes)[:1024]


def montar_whatsapp(oferta, rng=random):
    """Mesmo conteúdo, no formato do WhatsApp (para copiar e colar)."""
    emoji = emoji_categoria(oferta.categoria)
    partes = [
        f"*{_abertura(oferta, rng)}*",
        "",
        f"{emoji} {_titulo_curto(oferta.titulo)}",
        "",
        *_linhas_preco(oferta, lambda t: f"*{t}*", lambda t: f"~{t}~"),
        "",
        f"👉 {getattr(oferta, 'link_wa', None) or oferta.link}",
        "",
        *([f"_{_nota_cupom(oferta)}_"] if getattr(oferta, "cupom", None) else []),
        "_Preço e estoque podem mudar a qualquer momento. #publi · link de afiliado_",
    ]
    return "\n".join(partes)


def montar_x(oferta):
    """Versão curta para o X (até 280 caracteres; o link conta como 23)."""
    if oferta.preco_de:
        preco = f"De {brl(oferta.preco_de)} por {brl(oferta.preco)} (-{round(oferta.desconto * 100)}%)"
    else:
        preco = f"Por {brl(oferta.preco)}"
    meio = f"\n{preco} #publi\n👉 "
    # O X conta todo link como 23 caracteres e emojis como 2; sobra folga de 5
    espaco = 280 - 23 - len(meio) - 3 - 2 - 5
    return "🪇 " + _titulo_curto(oferta.titulo, max(espaco, 40)) + meio + oferta.link


def botoes_compartilhar(texto_whatsapp, texto_x):
    """Links que já abrem o WhatsApp e o X com a mensagem pronta."""
    return [
        ("📲 Compartilhar no WhatsApp", "https://api.whatsapp.com/send?text=" + quote(texto_whatsapp)),
        ("✖️ Postar no X", "https://x.com/intent/tweet?text=" + quote(texto_x)),
    ]


def _nome_nicho():
    from . import nicho
    return nicho.nome()
