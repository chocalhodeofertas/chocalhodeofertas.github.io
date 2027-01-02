# Chocalho de Ofertas: mapa técnico

Bot de ofertas de afiliado (Mercado Livre + Shopee) para produtos de bebês e crianças até ~14 anos.
Posta no canal do Telegram e no grupo do WhatsApp; gera artes para Instagram/TikTok.
Textos para o dono do projeto sempre em português do Brasil.

## Como roda
- `.github/workflows/ciclo.yml`: ciclo de ~5,5 h que se redispara sozinho (`python -m bot.ciclo`).
  Sobe junto `node wa/servico.mjs` (WhatsApp) e commita `data/` no fim.
  03/12: o GitHub mata a execução aos 355 min sem salvar. `ciclo.cabe` só deixa começar rodada normal com 60 min de folga
  (rápida: 12 min) antes de `CICLO_TEMPO_MAXIMO_MIN` (350), e o estado é salvo depois do Chocalho e de cada nicho
  (antes só no fim de tudo: uma rodada de 50 min cortada perdeu o lote do Moraconchê já enviado ao Leonardo).
- `.github/workflows/inspecao.yml`: ferramenta de teste, roda `python -m tools.<script> "<args>"`.
  O que for gravado em `saida/` vai para o branch `tmp-saida`, para baixar com git clone.
- O `inspecao.yml` tem o input `nicho` (padrão `chocalho`; `-f inputs[nicho]=moraconche`) que vira `NICHO` para a ferramenta.
- Disparar workflow: `gh api -X POST repos/chocalhodeofertas/chocalhodeofertas.github.io/actions/workflows/<arq>.yml/dispatches -f ref=main -f 'inputs[script]=...'`.
  Pelo proxy do container não dá para criar variáveis nem segredos (403): padrões ficam no próprio workflow (`vars.X || 'padrão'`).
- `.github/workflows/vigia.yml`: cron de 30 em 30 min; se não houver execução do ciclo rodando ou na fila, religa e avisa o admin
  (respeita o ciclo desligado de propósito).
- Testes: `python3 -m pytest -q tests` (tudo em `tests/test_bot.py`). Rodar antes de cada commit.
- Antes de dar push: `git pull --rebase` (o ciclo commita `data/` sozinho).

## Automações do Claude Code (`.claude/`, instaladas em 16/11 a pedido do Leonardo)
- Travas (`.claude/hooks/proteger.py`, PreToolUse): bloqueiam abrir link de afiliado do Leonardo (meli.la,
  s.shopee.com.br, shope.ee) por WebFetch, curl/requests ou disparando ferramenta no GitHub, e bloqueiam editar
  `data/*.json` na mão (o ciclo grava; mudança de dados vai por migração em `bot/estado.py`).
- Conferência do Python (`.claude/hooks/checar_python.py`, PostToolUse): pyflakes no `.py` editado
  (`pip install pyflakes --break-system-packages`). O repositório está limpo: manter assim.
- Skills: `testar-no-github` (`.claude/skills/testar-no-github/rodar.sh <script> "<args>"`: dispara o inspecao,
  espera, mostra o log e clona `tmp-saida` em /tmp/saida) e `subir-mudanca` (testes, mapa, revisão, commit, rebase, push).
- Agente `revisor-regras` (`.claude/agents/`): revisa o diff contra NBCAL, links, aprovação, segredos e decisões do Leonardo.
- MCP `context7` (`.mcp.json`): documentação atual das bibliotecas (Baileys, Telethon, Pillow, Telegram Bot API).
- Skill `find-skills` (de `vercel-labs/skills`, instalada com `npx skills add`; versão travada em `skills-lock.json`):
  procura skills prontas. No container da nuvem o site skills.sh é bloqueado e `npx skills find` devolve
  "No skills found" mesmo existindo: aí a busca é pelos repositórios de origem no GitHub (obra/superpowers,
  coreyhaines31/marketingskills, trailofbits/skills, anthropics/skills). Skill de terceiro: ler antes de instalar.
- Skills de terceiros instaladas em 16/11 (revisadas antes; versões em `skills-lock.json`, atualizar com `npx skills update`):
  `systematic-debugging` e `verification-before-completion` (obra/superpowers): achar a causa antes de consertar e
  só dizer "pronto" com a prova rodada na hora. `ads`, `ad-creative` e `social` (coreyhaines31/marketingskills):
  anúncios na Meta e conteúdo orgânico; são em inglês e pensadas para software, adaptar ao Chocalho.
  As regras do Leonardo valem por cima delas: nada de gerar imagem/vídeo com serviço pago sem autorização, textos em
  português, sem porcentagem em artes. Elas procuram um `.claude/product-marketing.md`: NÃO criar aqui (o repositório
  é público e a estratégia é privada); o contexto vem do briefing do projeto.

## Módulos principais (bot/)
- `nicho.py` (29/11, Promo pra Tudo): um código só, rodando uma vez por nicho. `NICHO` (padrão `chocalho`) diz qual;
  o Chocalho continua em `data/`, os outros em `data/<nicho>/` (`nicho.caminho`, `nicho.relativo`). Já seguem o nicho:
  `main.ARQ_ESTADO`, o `git add` do `ciclo.salvar_estado`, o `wa_estado.json` lido em `comandos`, e no WhatsApp
  (`wa/comum.mjs`: `NICHO`, `NOME`) a sessão, o estado, a pasta de login (`.wa_auth_<nicho>`) e o nome nos avisos.
  Compartilhados em `data/`: sessão do Telegram e token do ML.
  `nicho.CONFIG` (etapa 2, 29/11): por nicho, `regra` ("infantil"/"casa"), `sazonal`, `etiqueta` (prefixo do subId da Shopee:
  Moraconchê = `mctelegram`/`mcwhatsapp`/`mcsite`; Chocalho sem prefixo, como sempre), `termos_shopee`, `categorias_shopee`
  (Moraconchê: vazio até descobrir os ids com `tools/sondar_shopee`) e `categorias_titulo`. Seguem o nicho: a busca da
  Shopee (`shopee_ofertas._termos/_categorias/categoria_do_titulo`, sem palavra da época no Moraconchê), os filtros
  (`filtros.motivo_bloqueio` e `fora_da_faixa` olham `nicho.config("regra")`), a voz dos posts (`mensagens.VOZ_NICHO`:
  aberturas, chamadas e emojis de casa, sem frases de bebê; selo e "Baixou" com `nicho.nome()`) e o Top 5 (`resumos`).
  Regra "casa" (`filtros._COMPILADAS_CASA` + `fora_da_casa`): NBCAL continua barrando "bico" e "leite"; só saem do título
  expressões de casa conhecidas (`_LIBERA_CASA`: bico de mangueira/confeitar/torneira, espumador/fervedor/jarra de leite...)
  e nunca com sinal de bebê (`_SINAL_BEBE`). Suplemento sem "vitamina" solta (liquidificador "de vitamina"); sem a regra
  "+14 anos/adulto" (travesseiro adulto). `fora_da_casa`: pet sempre fora; coisa de criança fora (é do Chocalho), menos
  organizar/guardar (organizador de brinquedos); moda/beleza/eletrônico/carro fora sem palavra de casa; sem sinal de casa
  (`_CASA`), fora ("na dúvida, bloqueia"). 01/12: bicicleta/patinete/capacete sempre fora (`_VEICULO`); Smart TV/televisão é de casa (Leonardo; "tv" solta não: controle, cabo, suporte de celular); no núcleo vale
  o que vem primeiro entre casa e não-casa; "processador" só como processador de alimentos.
  CÔMODOS NOVOS (02/12, aprovados pelo Leonardo): `categorias_titulo` ganhou eletro ampliado (Smart TV, geladeira, fogão,
  ar-condicionado...), `escritorio` (home office, antes de móveis), `moveis`, `externa` (churrasqueira, jardim, piscina) e
  `utilidades` (ferramentas, elétrica, vedação, casa inteligente, segurança); emojis 💻🛋️🌳🧰; palavras novas em
  `termos_shopee` e em `filtros._CASA`. `filtros._BELEZA` (cílios, unha, maquiagem, perfume...) fica sempre fora, menos
  organizador/caixa no núcleo; `_VEICULO` pegou escapamento/ronco esportivo.
  FRASE DO PRODUTO (02/12): `mensagens.frases_casa` só casa no COMEÇO de `filtros.cabeca(titulo)` (pula kit/jogo/números/
  adjetivos do começo; "descanso de panela" não é panela; nada de procurar no título inteiro); sem certeza → frase da marca
  (`_abertura_nicho` não usa mais a chamada do cômodo). Banco `FRASES_CASA` ampliado com os produtos já postados (compostos primeiro).
  O QUE O PRODUTO É (01/12, pedido do Leonardo: ler o título inteiro, não pedaços): `filtros.nucleo` = começo do título até
  "com/para/sem/até", ", ", " - ", "+", "(" ou ":" (6 palavras). Decide primeiro: `fora_da_casa` (o núcleo bloqueia ou libera;
  pet/veículo em qualquer parte), `shopee_ofertas.categoria_do_titulo` (emoji/categoria), `mensagens.frases_casa` e
  `mensagens._grupo` (BANCO); dentro do núcleo vale a palavra que vem primeiro (`filtros.primeiro_no_nucleo`; kit/jogo/
  conjunto/combo/par só decidem se nada mais decide: "Jogo de Lençol" é cama). O resto do título só entra quando o
  núcleo não diz nada; no `_grupo`, o grupo mais específico do título inteiro vale se for da mesma família do núcleo.
  Ciclo A (30/11, escolha do Leonardo): um ciclo só. `ciclo.rodar_extras` roda cada nicho de `NICHOS_EXTRAS` (ciclo.yml,
  padrão `moraconche`, ligado em 29/11 com aprovação do Leonardo) logo DEPOIS da rodada do Chocalho, como outro `bot.main`, com `nicho.ambiente_de(n)` (NICHO + o
  `ambiente` do nicho: canal `@moraconche`, grupo, `WA_FILA` própria `fila_wa_moraconche`, `FONTES_OFERTAS_TG` de casa,
  fraldas/cupons Shopee/pacote/copy desligados). Nunca em paralelo: o bot do Telegram (getUpdates), a sessão Telethon e o
  refresh token do ML são um só e não podem ser usados por dois programas ao mesmo tempo. Comandos: só o Chocalho lê o
  Telegram; mensagem do admin que começa com o `prefixo` do nicho ("mc ...") ou responde a um aviso que começa com o nome
  dele vai para `nicho.caixa(n)` (`data/<nicho>/caixa.json`, fora do git) e o nicho trata em `comandos.processar_caixa`.
  Avisos ao admin de outro nicho começam com "Moraconchê · " (`telegram._com_nicho`); o lote pede a resposta com "mc"
  (`lote._dica_prefixo`). ML do nicho: `descoberta._descobrir_raizes` com `ml_raizes` (Casa, Móveis e Decoração MLB1574 e
  Eletrodomésticos MLB5726); `descobrir_areas` só no Chocalho. `paginas=False`: sem site, números, fila, Instagram,
  carrosséis e pacote (`docs/` é do Chocalho). `produtos.csv` só do Chocalho. Frases de abertura por produto de casa:
  `mensagens.FRASES_CASA` (sem número nem promessa que o anúncio não garante; padrões fechados em `(s|es)?\b`; itens
  específicos antes dos genéricos: tábua de passar antes de tábua, toalha de mesa antes de toalha, blackout antes de cortina).
  Proteções da revisão (30/11): o desvio para a caixa só vale para nichos LIGADOS (`nicho.extras()`; desligado, "mc ..." é
  tratado pelo Chocalho como antes); meli.la solto com lote de nicho ligado pendente (`comandos._lote_pendente_de_outro`,
  lê `data/<nicho>/estado.json`) não é tratado: o admin manda de novo com "mc" (Moraconchê) ou "ch" (Chocalho);
  Lote pelo tamanho (01/12, `comandos._dono_do_lote`): resposta que é só links/avisos de pausado (2+ vagas) e cujo destino
  pedido ("mc"/"ch"/resposta ao aviso; sem nada = Chocalho) NÃO tem lote pendente desse tamanho vai para o único nicho que
  tem; o destino pedido com lote do tamanho certo nunca é trocado; comando com links ("mc insta ...") não entra.
  `comandos.SO_DO_CHOCALHO` (insta, carrossel, pacote, cupom, marcar, fila...) responde "só do Chocalho" na caixa;
  `ambiente` desliga gráfico, cartão da prévia, Top 5, link de cupons e busca pública no Moraconchê e deixa `WA_FILA` vazio
  até o número dele ser conectado. Etapa 4 (29/11): `whatsapp-conectar.yml` tem o input `nicho` (Moraconchê usa o segredo
  `WA_NUMERO_MORACONCHE` e grava `data/moraconche/wa_sessao.enc`); com essa sessão, `nicho.ambiente_de` usa `wa_fila`
  (`fila_wa_moraconche`) e o ciclo.yml sobe um 2º `wa/servico.mjs` (NICHO=moraconche, `WHATSAPP_GRUPO_MORACONCHE`), com
  cache próprio da fila e commit de `data/moraconche/wa_sessao.enc` e `wa_estado.json`. Aquecimento começa do zero (estado próprio).
  `tratar_texto` abre meli.la avulso também no Moraconchê (`resolver_meli`, mesma pendência de decisão do Leonardo).
  `caixa.json` fica fora do git: se o ciclo reiniciar entre as duas rodadas, a mensagem se perde (raro).
  Ainda NÃO seguem o nicho (próximas etapas, ver o briefing `moraconche-briefing` no projeto): reposição, sazonal de casa, site/páginas (`docs/`), `capas_usadas`, cartão da prévia do
  WhatsApp, renderizador de carrossel, Instagram, etiquetas `busca`/`tiktok`, workflows (`ciclo.yml` é só do Chocalho). Cada número de WhatsApp age só no próprio grupo
  (o anti-link já ignora mensagens de outros grupos), então os números podem ser administradores de todos os grupos.
- `main.py`: rodada do ML (descoberta, avaliação, ritmo, postagem); chama Shopee, cupons, vitrine e números.
- `ofertas.py`: `Oferta`, `avaliar`, `pontuacao`, `tipo_produto`, ritmo (`limite_hora`, `meta_ate_agora`).
- `horario.py`: horário de postagem (`ativo`) + janela da meia-noite (`DATAS_MEIA_NOITE`, padrão Black Friday 27/11 e 12.12):
  das 23h30 da véspera à 1h o ciclo, o ML, a Shopee e o WhatsApp (`wa/comum.mjs: naMeiaNoite`) também postam;
  na janela vale só o limite por hora (`ofertas.vagas_da_rodada`), fora da conta do dia (WhatsApp: até 6 extras).
- `sazonal.py`: calendário do ano (Natal, volta às aulas, verão, Carnaval, Páscoa, inverno, festa junina, Dia das Crianças,
  Halloween). Produto da época ganha peso em `ofertas.pontuacao(..., agora)` e em `shopee_ofertas.pontos`; a busca da Shopee
  ganha 1 palavra-chave da época por rodada. Não muda o que é oferta, só a ordem.
- Histórico de preços (`estado.precos`): no mesmo dia cada preço fica uma vez só (último registro = preço em vigor;
  `estado.compactar_precos` enxuga dados antigos ao carregar). `estado.serie_diaria` = MENOR preço de cada dia (no ML ~8% dos
  produtos alternam entre dois preços a cada consulta; o menor do dia é o que estava disponível).
  `estado.preco_tipico` = mediana dessa série nos últimos 30 dias (hoje fica de fora).
  Com 7+ dias de histórico, `ofertas.peso_queda_real` dá +30% na pontuação para queda real ≥ 10% e -40% para desconto "de fachada" (< 3%).
  Quem sai dos mais vendidos do ML vai para `estado.acompanhados` (30 dias, 1/3 por rodada); na Shopee, produtos aprovados vão para
  `shopee.acompanhados` e 15 por rodada são reconferidos por `itemId` (queda real ≥ 10% vira candidato).
- Quando vira oferta (ML, `main.avaliar_oferta`): desconto do anúncio ≥ `MIN_DESCONTO` (20%); ≥ 15% se está entre os 3 mais vendidos
  da categoria; ≥ 10% se veio do espelho; ≥ 10% + cupom do canal que leve o total a 20%; ou queda real ≥ 10% sobre o preço típico
  (7+ dias de histórico), mesmo sem "de" no anúncio (o post mostra "📉 Baixou: vinha custando R$ X no histórico do Chocalho").
- Selo no post (`ofertas.selo_menor_preco`, ML e Shopee): "📉 Menor preço que o Chocalho viu em N dias" com 14+ dias de histórico,
  preço atual = mínimo da janela (até 30 dias, contando hoje mais cedo), preço já 3% mais alto na janela e esse nível de preço
  visto em no máximo 3 dias (quem alterna entre dois preços não ganha selo). O site (`vitrine.selo`) usa a mesma função e
  mostra "Menor preço em N dias". Decisão do Leonardo apesar da cláusula 5.4 do ML (estendida ao Moraconchê em 30/11: mesmo cálculo, com o nome do nicho).
- Repetição (`estado.checar_repeticao`, usada em `ofertas.avaliar`, na fila do ML e na da Shopee): `REPOST_DIAS` (6 no workflow,
  decisão do Leonardo em 21/11; era 4 desde 17/11 e 2/3 dos posts de 18-19/11 eram repetidos): mesmo anúncio, título parecido (`ofertas.parecido` → `comparar_titulos`, 21/11: título inteiro, palavras raras
  valem mais que as comuns, cor não conta, plural vira singular; medida/quantidade/código de modelo diferente = outro produto; as duas
  primeiras palavras raras de um título têm de estar no outro) ou a MESMA FOTO (`bot/foto.py`, 21/11: impressão digital dHash de 64 bits,
  `estado.fotos_hash` por id, 45 dias; ≤ 5 bits = mesma foto, ≤ 10 com título parecido; não vale para reposição nem medida diferente;
  `foto.checar` = título e, se nada, foto; só na hora de postar, ML e Shopee; `FOTO_IGUAL=0` desliga) não volta antes disso;
  volta antes só se o preço estiver `REPOST_QUEDA` (5%) abaixo do MENOR preço com que já saiu no período (antes de 17/11 comparava
  com o último post: variações com preços diferentes voltavam como "baixou"). Todos os posts ficam em `estado.posts_hist`
  ([id, quando, preço, título], 45 dias; semeado uma vez com `data/posts_hist_inicial.json`, refeito do histórico do git: 913 posts
  de 06 a 17/11, ML e Shopee). Repetição permitida vira `oferta.repeticao`: aviso ao admin (`comandos.avisar_repeticao`),
  `posts_dia[].repete` e marca na página da fila.
  Itens de reposição (`ofertas.REPOSICAO`, aprovados em 17/11): fralda (até 8 por dia), lenço umedecido, pomada de assadura,
  shampoo/sabonete, hidratante/óleo, algodão/cotonete, protetor solar, repelente, higiene bucal, sabão/amaciante de bebê e
  absorvente de seio (até 5 de cada por dia; `limite_por_dia`, `contar_tipos_do_dia`, `cabe_no_dia`, chave `tipo_chave`).
  Marca (`MARCAS_REPOSICAO`) ou tamanho/quantidade (`tamanho`) diferente = outro produto (`mesmo_item_reposicao`); o mesmo item
  volta em `REPOSICAO_DIAS` (3). Não vão para o fim da fila em `priorizar_tipos_novos`. Fora: papinha/cereal (NBCAL), protetor de mamilo.
  Acessório que só cita o item não conta (`_NAO_E_REPOSICAO`, 20/11): trocador/lixeira/porta/pano "de fralda", "bolha de sabão",
  viseira "anti shampoo", mordedor "escova de dentes".
  Tipo do dia (`ofertas.tipos_do_dia`) soma ML e Shopee; sem tipo conhecido, usa a primeira palavra que diz o que é o produto.
  `ofertas.priorizar_tipos_novos`: tipo que saiu nas últimas 48 h vai para o fim da fila (só entra se faltar alternativa).
  Rodízio de categorias (17/11, `ofertas.equilibrar_categorias`, ML e Shopee, por cima do de tipos): conta o dia em
  `estado.posts_dia` (`categoria_efetiva`: categoria da descoberta ou, se "outros", `categoria_do_titulo`); brinquedo acima de
  30% do dia (a partir de 6 posts) vai para o fim; alimentação, passeio, roupa e quarto com menos de 2 posts vão na frente.
  Só muda a ordem entre ofertas aprovadas.
- `espelho.py`: lê canais de ofertas do Telegram (`FONTES_OFERTAS_TG`, padrão no ciclo.yml) pela sessão Telethon;
  links do ML/Shopee viram candidatos por 48 h (`estado.espelho`). ML: catálogo direto; anúncio avulso → busca o catálogo pelo título.
  Passam pelos mesmos filtros (regra "infantil", NBCAL, repetição); desconto mínimo 10% e +20% na pontuação.
  Origem visível para o admin: `espelho.fonte` → aviso "🔁 ML/Shopee: postei uma oferta copiada do canal @x" a cada cópia
  (25/11: o texto para copiar e colar no WhatsApp e a arte deixaram de ser mandados ao admin; `comandos.enviar_copias` ficou só no modo teste)
  e lista no resumo diário (`posts_dia[].fonte`). Shopee: `shopee_ofertas.do_espelho` confere por itemId (01/12: só os que ainda podem sair, sem `fora` e não postados; até 15 nunca conferidos por rodada, mais recentes primeiro, + até `ESPELHO_APROVADOS_RODADA` (10) já aprovados; antes os 15 mais antigos travavam a fila e ~500 cópias nunca eram conferidas, só 10 a 16 cópias/dia).
- Preço pela página do link de OUTRO canal (25/11, aprovado pelo Leonardo): com a API sem preço, `espelho.coletar` abre o
  meli.la do canal de origem (já abria para achar o produto) com `ler_pagina` e lê o 1º cartão (`ler_cartao`: produto, anúncio,
  preço, "de", selo, Pix, cupom). Serve (`_pagina_util`) se é de catálogo e tem preço normal. "N% OFF no Pix": o preço grande do
  cartão é o do Pix e o normal vem em `installments` ("ou {price_total} em outros meios"). Cupom: `promotions` tipo coupon, com
  preço ("{1} com Cupom") ou percentual ("15% OFF com Cupom"). No post (`espelho.extras_pagina`, chamado no `main` antes de
  postar): linha "💠 R$ X no Pix" (`oferta.preco_pix`, `mensagens._linhas_preco`) e o cupom do anúncio no formato de
  `cupom_oferta` (origem "pagina"), que ganha do cupom do canal quando economiza igual ou mais. Fica em `espelho.ml[pid].pagina`
  (com a url de origem e a hora). `main.buscar_infos` usa `espelho.info_pagina` quando a API não deu o produto; o lote pede o
  link do MESMO anúncio (`info.item_id`). Antes de postar, `main._reconferir` → `espelho.reler_pagina` (relê se lido há mais de
  `PAGINA_RELER_MIN` 60 min; sumiu/mudou de anúncio/não abriu → não posta). Reputação não é checada nessas (o cartão não traz o vendedor).
  Nunca vale para links do Leonardo. Sonda: `tools/sondar_pagina_alheia` (links da página pública t.me/s, sem a sessão do bot).
- Vitrines de outros afiliados (09/12, aprovado pelo Leonardo): o meli.la de outro canal abre a vitrine social do afiliado
  (`mercadolivre.com.br/social/<apelido>`, ~10 produtos com preço). `espelho.anotar_vitrine` guarda o apelido ao ler os links
  das fontes (nunca chocalho/moraconche/promopratudo); `espelho.ler_vitrines` (no `main`, depois do `coletar`) lê até
  `VITRINES_RODADA` (6) vitrines por rodada, cada uma no máximo a cada `VITRINE_HORAS` (3), deslogado, com pausa; cartão com
  catálogo e preço vira candidato do espelho (`vitrine: True`, `pagina.url` = a vitrine; não troca o cartão de quem veio pelo
  link do próprio canal). Mesmos filtros e só sai com o link do Leonardo. Aviso "postei uma oferta da vitrine do afiliado do
  canal @x", marca "· vitrine" nas copiadas e linha 🪟 no resumo (`espelho.vitrines_dia`). `VITRINES=0` desliga.
  Sondas: `tools/sondar_vitrines`, `tools/sondar_rotas_ml` (o que a API ainda responde), `tools/sondar_destaques`.
  CONSERTO (09/12): `espelho.reler_pagina` abria `reg["url"]`, que não existe (a url fica em `pagina`): toda cópia do ML lida
  havia mais de 60 min era pulada ("não consegui confirmar o preço", 59 na execução de 08/12). Agora usa `pagina.url` e procura
  o anúncio em todos os cartões (`ler_cartoes`; `ler_pagina(..., todos=True)`).
- API do ML que ainda responde (09/12): ficha, busca de catálogo, mais vendidos da categoria e do produto, tendências,
  categorias, preditor de categoria, usuários. Preço, anúncio, avaliações e perguntas: bloqueados.
  Selo de mais vendido (`destaques.py`): `ml.destaque(pid)` = /highlights/MLB/product/{id}; até o 10º (nem "Outros") vira
  "🏆 Nº mais vendido em <categoria> no Mercado Livre" em `mensagens._linhas_preco` e, até o 5º, prova social do ML nos estilos.
  1 consulta por produto por dia (`estado.destaques`). `SELO_MAIS_VENDIDO=0` desliga.
  Tendências (`tendencias.py`): `ml.tendencias(cat)` = /trends/MLB/{cat} (Bebês e Brinquedos; outros nichos: `ml_raizes`),
  1x/dia, limpas (NBCAL/adulto por `motivo_bloqueio`, lixo como atacado/loja/meus pedidos, 2+ palavras), até 30 em
  `estado.tendencias`. Usos: +1 termo por rodada na busca da Shopee (`termo_da_rodada`), ×1,3 no lote do Linkbuilder
  (`em_alta`: todas as palavras do termo no título, plural simples) e "🔎 Em alta nas buscas do ML" no resumo. `TENDENCIAS=0` desliga.
- `filtros.py`: bloqueios (NBCAL, remédio, +14 anos, réplica, fralda geriátrica/incontinência) e `fora_da_faixa` (casa/adulto, exige sinal infantil;
  17/11: escritório/igreja sem sinal infantil; 21/11: idoso, marmitex/marmita, academia e protetor/adesivo de seios de silicone, "fita up").
- Frete no post (ML): `mercadolivre.entrega` lê `shipping.free_shipping` e `logistic_type == "fulfillment"` de cada anúncio
  (`InfoProduto.envio`); `lote.conferir_anuncio` guarda o do anúncio que o link abre (`info.frete`) e `main._com_frete` põe na oferta;
  `mensagens._linhas_preco` mostra "🚚 Frete grátis · ⚡ Full (entrega rápida)" só quando é verdade. Sem anúncio conhecido, não mostra.
- `mensagens.py`: frase da categoria do ML (`CHAMADAS`) só quando o título confirma a categoria (`_categoria_confere`;
  brinquedo/jogo/game livres): 20/11, porta-dentes da categoria "quarto" saiu com "quarto do bebê pronto". `preco_por_unidade` (fralda descartável: por fralda; lenço umedecido: a cada 100; só com quantidade clara no título). Textos do Telegram/WhatsApp, frases de abertura por produto, linha de cupom, Shopee ("A partir de", nota e vendas).
  Estilos de copy (29/11; LIGADOS em 29/11 com aprovação do Leonardo: `COPY_ESTILOS` padrão '1' no ciclo.yml, só no Chocalho): `escolher_estilo` sorteia entre
  os estilos que valem para a oferta (`estilos_possiveis`) sem repetir o anterior; `frases_estilo` só devolve frase com o fato
  verdadeiro: benefício (economia real do "de"/histórico, nunca em "a partir de"; "no Pix"), prova social (só Shopee, 1000+ vendas
  e nota 4,7+), menor preço (selo), urgência (só cupom com `validade` hoje; `cupom_oferta.melhor_cupom` passou a devolver a
  validade), curiosidade e humor (`BANCO`, 29/11: frases escritas pelo Claude por grupo de produto, ~81% dos títulos já postados;
  `_grupo(titulo)` = primeiro grupo que casa, com exclusões; título que cai em famílias diferentes (`FAMILIAS`, menos as de
  `COMBINAM`) é ambíguo e fica sem frase de grupo (30/11: "Conjunto de peças para montar" saiu com piada de roupa); sem grupo →
  curiosidade geral `CURIOSIDADE`; `HUMOR` = derivado do
  BANCO). Preferência do Leonardo (29/11): frases do banco do Claude em vez da IA grátis ao vivo. Proibido: estoque, "últimas", exclusivo, secreto.
  Padrão = `_abertura_padrao` (a de sempre). Mesma oferta = mesma frase no Telegram e no WhatsApp (`_aberturas_feitas`).
  Sem frase repetida (30/11): `_frases_recentes` guarda as últimas `FRASES_SEM_REPETIR` (40) frases (estilo e padrão, por processo
  = ciclo); frase já usada → outra do estilo → outro estilo → padrão sorteada de novo. "Não é roupa" (30/11, `filtros.NAO_E_ROUPA`:
  lava-roupas, guarda-roupa, body splash, bebê conforto, saquinho de roupa molhada, mesa tênis, laço de cabelo...) vale no emoji
  (`shopee_ofertas.categoria_do_titulo`) e nas frases de roupa/calçado do BANCO; grupo novo de lava-roupas/sabão/amaciante.
  IA (`bot/ia_copy.py`, 29/11, DESLIGADA: `COPY_IA=1` + segredo `GROQ_API_KEY`, que o Leonardo cria no console.groq.com): Groq
  grátis escreve SÓ a frase de chamada dos estilos (menos urgência e padrão), com o título completo como contexto (`SISTEMA` = prompt) e
  os fatos verdadeiros (`ia_copy.fatos`). `ia_copy.conferir` reprova número que não veio nos fatos, palavra proibida
  (`PROIBIDAS`: estoque/últimas/exclusivo/saúde/certificação/NBCAL/cupom/pix/frete; "x*" = prefixo, sem * = palavra inteira),
  %/@/#/aspas/🍼, inglês, 4+ palavras seguidas do título (o nome já está no post), mais de 1 linha ou 80 letras; reprovou/caiu/sem
  chave → modelo pronto. 3 falhas seguidas → 15 min só com modelo. Modelos: os de `MODELOS` que `/models` lista (gpt-oss-120b, qwen3.8).
  `COPY_IA` segue '0' no ciclo.yml (decisão de 29/11: banco do Claude em vez da IA ao vivo); para ligar, trocar o padrão para '1'.
- Bloqueio do ML (desde 23/11/2026): `/products/{id}/items` responde 403 `PA_UNAUTHORIZED_RESULT_FROM_POLICIES` (PolicyAgent),
  com e sem token, e `/products/{id}` passou a vir com `buy_box_winner: null` → a API não dá mais preço de catálogo ao app.
  Funciona: `/products/{id}` (ficha), `/products/search`, `/highlights`, categorias, `/users`. Outros apps viram o mesmo na mesma noite.
  02/01/2027: `/items` (anúncios avulsos) responde 410 Gone desde ~22/12; a rodada do Moraconchê quebrava em `buscar_infos`
  antes da Shopee (11 dias sem post). `ml.itens` marca `itens_fora` e devolve vazio; `buscar_infos` não deixa ErroML derrubar a rodada.
  Proteção (`mercadolivre.BLOQUEIO_SEGUIDOS`): 3 recusas seguidas → `items_bloqueado`, o cliente para de chamar até o fim da rodada;
  log vira 1 linha de resumo; `comandos.avisar_ml_bloqueado` avisa o admin 1x/dia.
  Foto: sem a lista de anúncios o post copiado saía sem foto (e o WhatsApp sem a imagem da prévia); 27/11: `ml.ficha` (só /products/{id})
  dá nome e foto para o `cache` de `main` e `_reconferir` mantém a foto da oferta quando a releitura da página não traz. `main.log` tenta de novo em `BlockingIOError`
  (a enxurrada de avisos travava o stdout e derrubava a rodada). Sondas: `tools/sondar_acesso_ml`, `tools/sondar_preco_alternativo`.
- `lote.py`: lote do Linkbuilder (não existe API oficial do ML para gerar link; é manual). Cada link oficial abre UM anúncio
  (o vencedor quando o lote foi montado): `estado.links_item` guarda qual (lotes antigos vieram de `data/links_item_inicial.json`).
  `lote.conferir_anuncio` (na rodada e antes de postar): anúncio fora da lista de ativos do catálogo (pausado/sem estoque) →
  link descartado e o produto volta ao lote; ativo → o post usa o preço DESSE anúncio. Catálogo com mais de 20 anúncios:
  `ml.procurar_anuncio` olha as páginas seguintes antes de descartar. O histórico segue com o menor preço do catálogo. Prioriza candidatos do espelho (valem 48 h)
  e rebaixa o que é parecido com algo postado na semana.
  Anúncio pausado (01/12): o Linkbuilder não gera o meli.la e põe "⚠️ Este URL corresponde a um produto pausado" no lugar;
  `lote._itens_da_resposta` conta o aviso como a vaga do produto (sem link; no lote normal o produto pode voltar num próximo lote) e a resposta diz quantos ficaram sem link; só avisos também libera o lote.
  Um lote por vez (01/12, pedido do Leonardo): `lote.vez_de_mandar` (chamado em `main._talvez_mandar_lote`) só deixa mandar
  lote se nenhum outro nicho ligado tem lote pendente HOJE (`pendente_hoje`, lê o `estado.json` do outro); quem está esperando
  marca `lote_quer` e, se os dois querem, manda quem mandou há mais tempo (`lote_ultimo`): revezamento. A resposta não precisa
  mais de "mc" (`_dica_prefixo` vazio; `_dono_do_lote` acha o único lote pendente). O lote do Chocalho começa com "🍼 Chocalho · ".
  `pular` (comando) descarta o lote pendente e passa a vez; sem lote no Chocalho, vai para a caixa do nicho que tem.
  02/12: no roteamento da resposta (`_dono_do_lote`, `_tamanhos_de_lote`, `_lote_pendente_de_outro`) só conta lote de HOJE
  (lote de ontem do Moraconchê barrou a resposta ao lote do Chocalho); destino pedido com lote do tamanho certo devolve o próprio destino.
  03/12: o lote se perdeu (ciclo encerrado pelo limite do GitHub 20 min depois do envio, antes de gravar): `main._guardar_ja`
  grava e manda o estado ao repositório assim que o lote sai; `ciclo.FOLGA_FINAL` (35 min) não começa rodada perto do limite
  (no horário de postagem passa a vez na hora, sem esperar parado).
  Reputação (17/11, `lote.anuncio_bom`): vendedor 🔴/🟠 (`REPUTACAO_RUIM`, via `ml.reputacao` = users/{id} level_id, cache de 3 dias
  em `estado.reputacao`) não entra no lote: troca pelo anúncio de outro vendedor do catálogo até 5% mais caro
  (`InfoProduto.vendedores`); sem alternativa, fica de fora. Amarelo, verde e "sem cor" entram. Falha na consulta não barra.
  Sonda: `tools/sondar_reputacao` (cor do vendedor de cada item do lote pendente, só API).
- Cupom do canal na oferta (`cupom_oferta.economia`, 27/11): sem compra mínima conhecida, cupom que tira mais de 30% não entra, e nenhum
  deixa o produto pela metade ("S1Y3OJMASUJ R$100 OFF" zerou uma fralda de R$ 90).
- `cupons_ml.py` + `cupom_oferta.py`: lê cupons (canal oficial do ML + @cupombr via Telethon) e aplica o melhor cupom compatível na oferta.
  O "cupom do anúncio" (`cupom_oferta.cupom_da_pagina`) lia a página abrindo o meli.la do Leonardo a cada post: DESLIGADO em 16/11
  (regra dele: o bot não abre links de afiliado). Só volta com `CUPOM_DA_PAGINA=1`, se ele pedir. Ainda abrem o link, só quando
  ele manda um meli.la avulso ao bot: `comandos.resolver_meli` (postar link / `insta <link>`); pendente de decisão dele.
- `shopee.py`: cliente da Open API de afiliados (GraphQL, assinatura SHA256). Repete em erro 10000/10030.
- `shopee_ofertas.py`: ofertas da Shopee por cima das do ML (limite próprio: `SHOPEE_MAX_DIA` 50, `SHOPEE_MAX_HORA` 4).
  Busca: 3 palavras-chave + 2 categorias infantis por rodada (`CATEGORIAS`, mais vendidos, páginas 1 a 3 em rodízio).
  A API não tem oferta relâmpago; `listType` 2 (top) e 0 trazem produtos gerais, não usamos.
  Cópias dos canais (25/11): cota PRÓPRIA, fora das 50 da Shopee do bot (`vagas_copias`, `ESPELHO_MAX_DIA` 100 enquanto o ML
  está bloqueado, 50 quando voltar; `ESPELHO_MAX_HORA` 8, `ESPELHO_MAX_RODADA` 3). Cópia = `espelho_fonte(pid)`; conta em
  `hist_dia.copias` (o `hist_dia.shopee` segue sendo o total) e `shopee.hora_copias`; `posts_hoje(..., copias=)`.
  Regras: nota ≥ 4,7, vendas ≥ 500 (200 se veio do espelho), comissão ≥ 3% (era 5%; fralda quase sempre paga 3%), só preço final; "de/por" só com queda vista pelo próprio bot.
  Links via `generateShortLink` com subId `telegram` / `whatsapp`.
- `whatsapp.py` + `wa/servico.mjs`: fila em `fila_wa/` (fora do git; passa de um ciclo para o outro pelo cache do Actions,
  passos "Recuperar/Guardar a fila do WhatsApp" no ciclo.yml, 21/11: antes sumia na troca de ciclo); o serviço (Baileys) posta com aquecimento automático
  (4 → 10 → 14 → 60 → 80 → 110 → 130 → 150 posts/dia nos índices 0, 4, 8, 11, 13, 15, 16 e 17 de `RAMPA`, contados pela data
  de Brasília; rampa própria por nicho em `WA_RAMPA` (`comum.lerRampa`, "dia:posts,..."; 01/12: Moraconchê sobe 1 degrau por dia desde 30/11, `WA_RAMPA_MORACONCHE` no ciclo.yml: 4, 10, 18, 26, 35, 45, 55, 65, 80, 95, 110, 130, 150 a partir de 12/12); 25/11 ainda era 80. Decisão dele em 25/11: 150/dia no grupo (50 Shopee + 50 ML + 50 copiadas): 110 em 26/11, 130 em 27/11, 150 a partir de 28/11), só das 7h às 23h, alterna ML/Shopee,
  intervalo sorteado de 3 a 8 min (`WA_INTERVALO_MIN/MAX`, fixos no ciclo.yml desde 25/11; era 4 a 13) e o limite do dia espalhado pelas horas (`comum.mjs: cotaAteAgora`;
  às 12h só pode ter saído 4/16 do limite); avisa quando cai por mais de 10 min, quando volta e quando a pausa de segurança acaba;
  Radar (`comum.mjs: anotarRadar`): `wa_estado.json: radar[dia][hora] = [entradas, saídas, mensagens]`, 45 dias, só contagens;
  `whatsapp.conferir_fila` (a cada rodada, ~20 min): reconfere pela API o preço do que espera no grupo; subiu > 2% ou acabou → sai da fila
  (`estado.wa_conferidos`, aparece na página da fila); baixou → fica.
  posta primeiro o que tem mais `pontos` (`whatsapp.forca`: força do desconto; avisos = 9; `wa/comum.mjs: ordenarFila`), alterna a loja e
  evita repetir a categoria da anterior (`categoria` no item, `wa_estado.ultima_categoria`; espelhado em `fila_pagina.ordem_de_saida`),
  pausa 48 h se o WhatsApp sinalizar restrição, apaga links de não-admins.
  Versão do WhatsApp Web (01/12): desde 01/12 00h12 UTC o WhatsApp recusa com 405 a versão embutida no Baileys rc14 (os dois
  grupos pararam às 21h14 de 30/11); `comum.versaoWhatsApp` lê a atual (`fetchLatestWaWebVersion`) a cada conexão, no serviço
  e no `conectar.mjs`; falhou → última que deu certo ou a do Baileys.
  Prévia do link (é a prévia do próprio link, `linkPreview`, não imagem anexa): com `PREVIA_MARCA=1` (aprovado e ligado em 17/11)
  a imagem da prévia é o cartão com a marca (`arte.cartao_previa`: foto do produto num cartão branco, fundo lavanda, logo embaixo,
  sem preço), gerado em `whatsapp.cartao_da_oferta` e salvo na fila; foto que não baixa → foto do anúncio.
  Título da prévia = nome do produto, sem emoji (decisão dele), curto (`whatsapp.titulo_previa`, até 48 letras, 21/11). Imagem anexa só se a prévia falhar.
  Prévia só para o admin: `tools/previa_cartao_wa`.
  Menção oculta (`mencionar` no item → `mentions` com todos os participantes, sem "@" no texto): SÓ pelo comando `marcar <texto|meli.la>`
  do Leonardo (`comandos.marcar`, até 2/dia); nunca automático (decisão de 17/11).
- `resumos.py`: posts de resumo (fora do limite e da regra de repetição), chamados por `resumos.rodar` no fim da rodada:
  tabela de fraldas (`FRALDAS_ATIVO`, 10h): menor preço por fralda em cada tamanho, ML (`estado.fraldas_ml`, guardado a cada
  rodada, só com link oficial) + Shopee (busca na hora, preço único); mostra "ontem era R$ X" quando baixou 2%+.
  As 5 melhores do dia (`TOP5_ATIVO`, 21h): ofertas de `estado.posts_dia` (gravado por `resumos.registrar` a cada post),
  até 3 por loja e 1 por tipo, com o preço conferido de novo (subiu ou acabou → sai).
- `grafico.py`: gráfico de preço em Pillow (1080x1080; `formato="4x5"` para carrossel) pela `estado.serie_diaria`.
  `grafico.enviar_oferta` posta a oferta; com selo e `GRAFICO_ATIVO=1`, manda álbum (foto + gráfico) no Telegram.
  Os três aprovados e ligados em 15/11. WhatsApp não recebe o gráfico (só o texto com a prévia do link).
  Carrossel do Instagram: `conteudo.cartao_grafico` põe um cartão 4x5 do gráfico do produto que mais caiu (antes do slide final),
  só quando o gráfico existe (14+ dias de histórico). Tema sob pedido `carrossel blackfriday` (`conteudo.TEMA_BLACK_FRIDAY`):
  só produtos com queda real ≥ 10% sobre o preço típico (`conteudo.queda_real`), do que mais caiu para o que menos caiu.
- `busca_publica.py`: busca sob pedido. `procurar(termo)` = ML (só produtos com link oficial, preço conferido na hora e
  `lote.conferir_anuncio`) + Shopee ao vivo (API, regras de `aprovado`, link com subId `busca`); mesmos filtros dos posts (NBCAL).
  Admin testa com `achar <produto>`; quem escreve no privado do bot só recebe resposta com `BUSCA_PUBLICA=1` (`atender`).
  Limite de 5 buscas/hora por pessoa com código embaralhado (repo público: não guarda chat id); `buscas_termos` conta os termos
  mais procurados (aparece no resumo diário).
- Cupons da Shopee: a API não lista cupons. `comandos.postar_cupom_shopee` (`cupom shopee <texto>`) posta no canal e na fila do
  grupo com `SHOPEE_CUPONS_LINK` (link oficial do Leonardo para a página de cupons; NUNCA abrir/expandir links de afiliado dele).
  `resumos.talvez_cupons_shopee`: post diário às 9h com esse link (`CUPONS_SHOPEE_ATIVO`, ligado: aprovado em 16/11).
- `paginas.py`: moldura comum das duas páginas escondidas (marca do site: Schibsted Grotesk de `docs/fonts`, roxo/uva/rosa,
  modo escuro; abas Números/Fila; topo = frase grande com os números do dia; `fatos` = números de apoio).
- Botão do WhatsApp no site (`bot/vitrine_pagina.html`, 25/11): Lead no toque; Android vai direto ao link oficial `https://chat.whatsapp.com/<código>` (sem `intent://`, para abrir também o WhatsApp Business); iPhone tenta `whatsapp://` e cai no link oficial em 1,6 s. Plano B (`#planob`): se 2,5 s depois do toque a pessoa ainda está no site, aparece "O WhatsApp não abriu?" com "Copiar link do grupo" e a dica de abrir no navegador. `grupo.html` (`vitrine.gerar_grupo_html`) também sem `intent://`.
- `numeros.py`: página escondida `docs/numeros-bcfc6fce.html` (membros, ofertas do dia = ML + Shopee, cupons, WhatsApp) e o
  radar do grupo (`radar_horas`: entradas/saídas/mensagens por hora somadas em 7 dias, frase + barras para cima e para baixo).
- `fila_pagina.py`: página escondida `docs/fila-4e7a91c3.html`, reescrita a cada rodada (`publicar` no fim da rodada normal):
  o que saiu hoje no canal (`estado.posts_dia`, com hora, origem do espelho, selo, cupom) e o que aconteceu com cada oferta no
  grupo do WhatsApp (`wa_estado.json: historico`, gravado por `wa/comum.mjs: anotarHistorico`: enviado / venceu / limite / pausa /
  erro); o que espera no grupo, na ordem e com previsão de saída (`prever`, mesma regra de `ordenarFila`); e os produtos que
  esperam link oficial (`estado.fila_link`, de `lote.resumo_fila`). Sem links na página. O comando `fila` aponta para ela.
- `comandos.py`: comandos do admin no Telegram e resumo diário (inclui WhatsApp). `bloquear/desbloquear/bloqueados` (palavras em
  `estado.bloqueados`, aplicadas por `filtros.definir_bloqueios` no início de cada rodada); `fila`, `tirar N`, `limpar fila` (fila do WhatsApp);
  `avisar_se_parado`: 1 aviso por dia se passar 3 h sem post no horário ativo. `recarga [dd/mm|plano]` grava a última recarga do
  chip do WhatsApp (`estado.chip_recarga`); `lembrar_recarga` avisa com 75 e 85 dias (pré-pago perde o número com 90).
  `alertar_oferta_forte` (chamado a cada post, ML e Shopee): avisa o admin quando o preço está 20% abaixo do típico (7+ dias de
  histórico) ou 10% abaixo com selo de menor preço; até `ALERTA_MAX_DIA` (5) por dia.
  Quando o post sai sem selo, o aviso explica (`nota_sem_selo`: histórico menor que 14 dias ou regra do selo não batida).
- `tiktok.py`: renderizador dos carrosséis 1080x1350 (capa, produto, CTA).
- `links_carrossel.py` (21/11, pedido do Leonardo): a cada carrossel gerado, o admin recebe no Telegram UMA mensagem com o
  link de afiliado de cada produto, na ordem dos slides, para responder os comentários. Carrossel do bot (pacote, "carrossel
  <tema>", reel): `do_carrossel` com o link oficial da oferta. Carrossel montado pelo Claude: pedido em
  `pedidos/carrosseis.json` ([{id, titulo, itens: [{id: MLB do catálogo ou itemId da Shopee, nome}]}]), lido pelo `main`
  a cada rodada: Shopee pela API (`shp.item` + `link_curto`, etiqueta `tiktok`); ML pelo `estado.links`; o que faltar
  vai num lote do Linkbuilder (`estado.lote_extra`) e, quando os links voltam, sai a mensagem completa. Feito fica em
  `estado.carrosseis_links` (não repete; parcial desiste depois de 7 dias). Nunca abre link de afiliado.
- `instagram.py`: cliente da API do Instagram (login unificado; segredos `INSTAGRAM_TOKEN`/`INSTAGRAM_USER_ID`, token sem validade).
  `metricas()` tenta tudo junto e, se falhar, uma a uma; o que não vier fica em `ausentes`.
- `insights_ig.py`: chamado pelo ciclo a cada rodada. 1x/dia grava `data/instagram/AAAA-MM-DD.json` (conta só no dia anterior,
  janela de Brasília + retrato acumulado dos posts dos últimos 30 dias); a cada rodada atualiza `data/instagram/stories.json`.
  Base do relatório semanal (feito pelo Claude, não pelo bot). `follows_and_unfollows` só vem com 100+ seguidores.
- `instagram_pub.py`: publicação com aprovação. `conteudo` chama `oferecer()` em carrossel e post de produto (pacote, "carrossel <tema>",
  "insta <link>"): JPEGs em `docs/ig-tmp/<id>/` + pergunta com botões (callback `ig:ok:<id>` / `ig:nao:<id>`, tratados em
  `comandos.processar`). `main` (modo normal) chama `publicar_pendentes()`: só aprovados, no horário do roteiro;
  peça com mais de 2 h confere preço na vitrine (subiu ou saiu → barra e avisa). Pendentes expiram na virada do dia;
  imagens apagadas 2 dias depois. Reel e stories seguem manuais (API sem música da biblioteca e sem adesivo de link).

## Ferramentas (tools/, rodar pelo workflow inspecao)
- `testar_shopee`: prévia de busca da Shopee só para o admin.
- `exemplos_shopee`: posts de exemplo da Shopee só para o admin (3 no Chocalho; 5 no Moraconchê com o input `nicho` do inspecao).
- `produto_shopee <itemId>`: dados e foto de um produto da Shopee (foto vai para `saida/`).
- `lista_promocoes "N; termo, termo; vendas; variacao"` (29/11, segue `NICHO`): N produtos da Shopee (padrão 20, todas as palavras do nicho) que passam
  em `shopee_ofertas.aprovado` com desconto da própria Shopee entre 20% e 60%, preço único,
  ordem de `shopee_ofertas.pontos`, 1 por tipo e até 4 por cômodo, para montar post/carrossel. O 3º pedaço baixa o mínimo de vendas só na lista; "variacao" no 4º aceita "a partir de".
  `saida/lista.json` (com a página comum do produto, `pagina`), `saida/lista.md` e `saida/fotos/NN.jpg` (sem links de afiliado: repo público;
  com termos pedidos, produto sem cômodo reconhecido entra como "outros", até 6 por tipo e sem teto por cômodo); links com etiqueta `tiktok` do nicho só
  no Telegram do admin e só com a palavra "links" nos argumentos (03/12, Leonardo: links só quando ele fechar o post). Não posta nem grava estado.
- `links_post "título; itemId itemId ..."` (03/12, segue `NICHO`): quando o Leonardo fecha um post, manda só ao Telegram do admin
  nome, preço de agora (avisa "a partir de") e link curto com a etiqueta `tiktok` do nicho, na ordem dos slides. Não posta nem grava nada.
- `testar_instagram` / `coletar_instagram`: confere o token / roda a coleta uma vez em `saida/instagram`.
- `publicar_carrossel <pasta>`: publica `docs/ig-tmp/<pasta>/` no Instagram (só com aprovação do Leonardo).
- `previa_resumos "fraldas top5 grafico"`: manda só para o admin a prévia da tabela de fraldas, das 5 melhores do dia e do gráfico.
- `conferir_precos`: posts do dia x preço de agora nas lojas, só pela API (saida/conferir_precos.json). `sondar_precos_ml`: o que a
  API dá de preço (não dá o preço no Pix: /items é 403). `sondar_extras "MLB.. MLB..; termo|termo"`: frete grátis/Full por
  anúncio (a API dá `shipping.free_shipping` e `logistic_type == "fulfillment"`; Pix e cupom não), se a página pública do produto
  abre do GitHub (não: cai em account-verification) e por que a Shopee recusou cada produto de uma busca.
  Nenhuma ferramenta abre link de afiliado (a antiga `ver_pagina_ml` foi apagada em 16/11).
- `previa_busca "fralda g; mochila infantil"`: manda só para o admin as respostas da busca sob pedido e a prévia dos cupons da Shopee.
- `sondar_campos "MLB.. MLB..; itemId itemId"`: tudo o que as APIs do ML (produto de catálogo, atributos, anúncios, descrição,
  categoria, busca de catálogo) e da Shopee (campos do productOfferV2) entregam (saida/campos_*.json, sem links).
- `testar_fotos [dias]`: calibra a comparação pela foto com os posts reais (pares de foto igual/parecida e o que o título diz).
- `sondar_shopee`: mostra categorias (productCatIds) e tipos de lista que a API da Shopee devolve (só leitura).
- `achar_canais_tg "termo; termo"`: procura canais públicos de ofertas de bebê no Telegram e mede links/posts infantis (saida/canais_tg.md).
- `previa_estilos [N] [ia|modelos]`: manda só para o admin as frases de cada estilo de copy e um post completo, com as ofertas de hoje
  (sem links); com `ia`, põe ao lado a frase da IA de cada estilo; com `modelos`, a dos 3 modelos grátis (precisa de `GROQ_API_KEY`).
- `previa_cartao_wa`: manda só para o admin o cartão da prévia do WhatsApp das 3 últimas ofertas do dia.
- `baixar nome=url ...`: baixa arquivos para `saida/` (o container não alcança mlstatic/Shopee/Canva).

## Regras que o código precisa respeitar
- NBCAL: nunca mamadeira, bico, chupeta, fórmula/leite infantil.
- Links de afiliado oficiais e sem alteração; Shopee só pela API oficial (nada de raspar o site); cupons só oficiais.
- Segredos só em GitHub Secrets; nunca imprimir tokens em log.
- Decisões do Leonardo (16/11): o bot nunca abre/clica links de afiliado dele (nem páginas ligadas à conta dele); sem filtro por
  reputação do vendedor (mudou em 17/11: vermelho/laranja fora do lote, com troca; ver `lote.anuncio_bom`); sem prioridade por comissão; sem limite de variação de preço na Shopee.
