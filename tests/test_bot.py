from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import json
import random

import pytest

from bot import estado as est
from bot import mensagens
from bot.filtros import motivo_bloqueio
from bot.main import Config, Produto, carregar_produtos, rodar
from bot.mercadolivre import AcessoNegado, InfoProduto, MercadoLivre, extrair_id
from bot.ofertas import avaliar


@pytest.fixture(autouse=True)
def _sem_baixar_fotos(monkeypatch):
    """Os testes não baixam fotos da internet: a comparação pela foto tem testes próprios."""
    monkeypatch.setenv("FOTO_IGUAL", "0")

FUSO = ZoneInfo("America/Sao_Paulo")
AGORA = datetime(2026, 11, 5, 15, 0, tzinfo=FUSO)


# ---------- links ----------

@pytest.mark.parametrize(
    "link,esperado",
    [
        ("https://produto.mercadolivre.com.br/MLB-1234567890-fralda-pampers-_JM", ("item", "MLB1234567890")),
        ("https://www.mercadolivre.com.br/fralda-huggies/p/MLB19876543", ("catalogo", "MLB19876543")),
        ("https://www.mercadolivre.com.br/x/p/MLB19876543?wid=MLB5555555555&sid=y", ("item", "MLB5555555555")),
        ("MLB1234567890", ("item", "MLB1234567890")),
    ],
)
def test_extrair_id(link, esperado):
    assert extrair_id(link) == esperado


def test_extrair_id_invalido():
    with pytest.raises(ValueError):
        extrair_id("https://meli.la/abc")


# ---------- filtros ----------

@pytest.mark.parametrize(
    "titulo",
    [
        "Kit Mamadeira Avent 260ml",
        "Chupeta Nuk Silicone Tam 2",
        "Bico de Silicone Para Mamadeira",
        "Protetor de Mamilo Medela",
        "Fórmula Infantil Aptamil 800g",
        "Composto Lácteo Ninho Fases",
        "Leite em pó NAN Supreme",
        "Vitamina D Gotas Infantil",
        "Xarope Infantil Tosse",
        "Suplemento Infantil Pediasure",
    ],
)
def test_bloqueia(titulo):
    assert motivo_bloqueio(titulo)


@pytest.mark.parametrize(
    "titulo",
    [
        "Fralda Pampers Confort Sec G 92 unidades",
        "Lenço Umedecido Huggies 4 pacotes",
        "Copo de Transição com Alça 300ml",
        "Carrinho de Bebê Travel System",
        "Bicicleta Infantil Aro 16",
        "Body Bebê Manga Longa Kit 5",
        "Babador Silicone Pega Migalha",
        "Aspirador Nasal Manual Buba Com Estojo 2 Bicos",
    ],
)
def test_libera(titulo):
    assert motivo_bloqueio(titulo) is None


# ---------- planilha ----------

def test_carregar_produtos(tmp_path):
    arq = tmp_path / "produtos.csv"
    arq.write_text(
        "# comentário\n"
        "link_produto,link_afiliado,categoria,preco_referencia\n"
        "https://produto.mercadolivre.com.br/MLB-111111111-fralda-_JM,https://meli.la/a,fralda,\"1.299,90\"\n"
        "https://produto.mercadolivre.com.br/MLB-222222222-chupeta-nuk-_JM,https://meli.la/b,outros,\n"
        "https://produto.mercadolivre.com.br/MLB-333333333-body-_JM,,roupa,\n"
        "https://produto.mercadolivre.com.br/MLB-444444444-body-_JM,https://meli.la/d,Roupa,49.90\n"
        "https://produto.mercadolivre.com.br/MLB-111111111-fralda-_JM,https://meli.la/a,fralda,\n",
        encoding="utf-8",
    )
    produtos, avisos = carregar_produtos(arq)
    assert [p.id for p in produtos] == ["MLB111111111", "MLB333333333", "MLB444444444"]
    assert produtos[0].preco_referencia == 1299.90
    assert produtos[2].preco_referencia == 49.90
    assert produtos[2].categoria == "roupa"
    assert produtos[1].link_afiliado == ""  # será montado automaticamente
    assert len(avisos) == 2  # chupeta, repetido


# ---------- avaliação ----------

def prod(pid="MLB1", ref=None):
    return Produto(pid, "item", "x", "https://meli.la/a", "fralda", ref, 2)


def info(preco, original=None, pid="MLB1"):
    # título diferente por produto (o bot não repete o mesmo tipo de produto no dia)
    nome = "".join(chr(97 + int(c)) for c in pid if c.isdigit()) or "item"
    return InfoProduto(pid, f"{nome.capitalize()}{nome}{nome} produto teste", preco, original, "https://img/x-O.jpg", True)


def test_oferta_por_desconto_do_ml():
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    assert o and round(o.desconto, 2) == 0.30 and o.preco_de == 100


def test_desconto_pequeno_nao_posta():
    assert avaliar(prod(), info(95, 100), est.novo(), AGORA) is None


def test_oferta_por_preco_de_referencia():
    o = avaliar(prod(ref=100), info(80), est.novo(), AGORA)
    assert o and o.preco_de is None and round(o.abaixo_do_habitual, 2) == 0.20


def test_menor_preco_historico():
    e = est.novo()
    for i, p in enumerate([100, 98, 99]):
        est.registrar_preco(e, "MLB1", p, AGORA - timedelta(days=3 - i))
    assert avaliar(prod(), info(90), e, AGORA).menor_preco_historico
    assert avaliar(prod(), info(97), e, AGORA) is None


def test_nao_repete_logo():
    e = est.novo()
    est.registrar_post(e, "MLB1", 70, AGORA - timedelta(days=1))
    assert avaliar(prod(), info(70, 100), e, AGORA) is None
    assert avaliar(prod(), info(60, 100), e, AGORA) is not None  # caiu mais
    assert avaliar(prod(), info(70, 100), e, AGORA + timedelta(days=3)) is not None


def test_indisponivel():
    i = info(50, 100)
    i.disponivel = False
    assert avaliar(prod(), i, est.novo(), AGORA) is None


# ---------- mensagens ----------

def test_brl():
    assert mensagens.brl(1299.9) == "R$ 1.299,90"


def test_mensagem_telegram_e_whatsapp():
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    o.titulo = "Fralda <Premium> & Cia"
    tg = mensagens.montar_telegram(o)
    assert "<s>R$ 100,00</s>" in tg and "<b>R$ 70,00</b>" in tg and "(-30%)" in tg
    assert "&lt;Premium&gt; &amp;" in tg and 'href="https://meli.la/a"' in tg
    wa = mensagens.montar_whatsapp(o)
    assert "~R$ 100,00~" in wa and "*R$ 70,00*" in wa and "https://meli.la/a" in wa


def test_mensagem_x_cabe():
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    o.titulo = "Fralda " * 80
    x = mensagens.montar_x(o)
    peso = len(x) - len(o.link) + 23 + 1  # emoji conta 2
    assert peso <= 280


# ---------- API do ML (simulada) ----------

class Resp:
    def __init__(self, status, dados):
        self.status_code, self._d, self.text, self.content = status, dados, str(dados), b"x"

    def json(self):
        return self._d


class SessaoFalsa:
    def __init__(self, resposta):
        self.resposta, self.chamadas = resposta, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.chamadas.append((url, params, headers))
        return self.resposta


def test_ml_itens():
    s = SessaoFalsa(Resp(200, [
        {"code": 200, "body": {"id": "MLB1", "title": "Fralda", "price": 70, "original_price": 100,
                               "status": "active", "available_quantity": 5,
                               "secure_thumbnail": "https://http2.mlstatic.com/D_123-I.jpg"}},
        {"code": 404, "body": {"message": "not found"}},
    ]))
    r = MercadoLivre("tok", session=s).itens(["MLB1", "MLB2"])
    assert list(r) == ["MLB1"]
    assert r["MLB1"].imagem.endswith("-O.jpg")
    assert s.chamadas[0][2]["Authorization"] == "Bearer tok"


def test_ml_acesso_negado():
    with pytest.raises(AcessoNegado):
        MercadoLivre(session=SessaoFalsa(Resp(403, {"message": "forbidden"}))).itens(["MLB1"])


# ---------- rodada completa (simulada) ----------

class MLFalso:
    def __init__(self, infos):
        self.infos = infos

    def itens(self, ids):
        return {i: self.infos[i] for i in ids if i in self.infos}

    def catalogo(self, pid, titulo=None, imagem=None):
        return self.infos[pid]


class TGFalso:
    def __init__(self):
        self.enviados = []

    def enviar_oferta(self, chat, legenda, imagem=None):
        self.enviados.append(("oferta", chat, legenda))

    def enviar_texto(self, chat, texto, html=False, botoes=None):
        self.enviados.append(("texto", chat, texto))
        self.botoes = botoes


def cenario():
    produtos = [prod("MLB1"), prod("MLB2"), prod("MLB3")]
    infos = {
        "MLB1": info(70, 100, "MLB1"),  # 30%
        "MLB2": info(50, 100, "MLB2"),  # 50% — melhor
        "MLB3": InfoProduto("MLB3", "Chupeta Nuk", 10, 50, None, True),  # bloqueada
    }
    return produtos, MLFalso(infos)


def test_rodada_normal_posta_a_melhor():
    produtos, ml = cenario()
    tg, e = TGFalso(), est.novo()
    cfg = Config(canal="@canal", admin_chat="123", max_por_rodada=1)
    enviadas = rodar("normal", cfg, ml, tg, e, produtos, agora=AGORA)
    assert [o.id for o in enviadas] == ["MLB2"]
    assert tg.enviados[0][:2] == ("oferta", "@canal")
    assert tg.enviados[1:] == []  # 25/11: sem o texto para copiar (o WhatsApp é automático)
    assert "MLB2" in e["postados"] and "MLB3" not in e["precos"]
    # Na rodada seguinte não repete a MLB2, posta a MLB1
    enviadas = rodar("normal", cfg, ml, TGFalso(), e, produtos, agora=AGORA + timedelta(minutes=20))
    assert [o.id for o in enviadas] == ["MLB1"]


def test_limite_por_hora():
    produtos = [prod(f"MLB{i}") for i in range(1, 6)]
    ml = MLFalso({f"MLB{i}": info(50, 100, f"MLB{i}") for i in range(1, 6)})
    e, cfg = est.novo(), Config(canal="@c", max_por_rodada=1, max_por_hora=2)
    feitos = [len(rodar("normal", cfg, ml, TGFalso(), e, produtos, agora=AGORA + timedelta(minutes=m)))
              for m in (0, 20, 40, 65)]
    assert feitos == [1, 1, 0, 1]


def test_sorteio_pula_rodada():
    import random as _r
    produtos, ml = cenario()
    cfg = Config(canal="@c", chance_postar=0.0)
    assert rodar("normal", cfg, ml, TGFalso(), est.novo(), produtos, agora=AGORA, rng=_r.Random(1)) == []


def test_rodada_fora_do_horario():
    produtos, ml = cenario()
    tg, e = TGFalso(), est.novo()
    madrugada = AGORA.replace(hour=3)
    assert rodar("normal", Config(canal="@c"), ml, tg, e, produtos, agora=madrugada) == []
    assert tg.enviados == [] and e["precos"]  # preços registrados mesmo assim


def test_limite_diario():
    produtos, ml = cenario()
    e = est.novo()
    e["contagem_dia"] = {AGORA.date().isoformat(): 25}
    assert rodar("normal", Config(canal="@c"), ml, TGFalso(), e, produtos, agora=AGORA) == []


def test_modo_teste_manda_so_para_admin():
    produtos, ml = cenario()
    tg, e = TGFalso(), est.novo()
    rodar("teste", Config(canal="@canal", admin_chat="123"), ml, tg, e, produtos, agora=AGORA.replace(hour=3))
    assert tg.enviados and all(chat == "123" for _, chat, _ in tg.enviados)
    assert "[TESTE]" in tg.enviados[0][2]
    assert e["postados"] == {}


def test_modo_teste_sem_oferta_manda_exemplo():
    produtos = [prod("MLB1")]
    ml = MLFalso({"MLB1": info(99, 100, "MLB1")})
    tg = TGFalso()
    rodar("teste", Config(admin_chat="123"), ml, tg, est.novo(), produtos, agora=AGORA)
    assert tg.enviados and "R$ 99,00" in tg.enviados[0][2]


# ---------- cofre do token ----------

def test_cofre(tmp_path):
    from bot import cofre
    arq = tmp_path / "t.enc"
    cofre.guardar("TG-refresh-123", "segredo", arq)
    assert b"TG-refresh" not in arq.read_bytes()
    assert cofre.ler("segredo", arq) == "TG-refresh-123"
    assert cofre.ler("outro", arq) is None
    assert cofre.ler("segredo", tmp_path / "nao-existe") is None


def test_conectar_ml_guarda_token_novo(tmp_path, monkeypatch):
    from bot import cofre, main
    arq = tmp_path / "t.enc"
    monkeypatch.setattr(cofre, "ARQ_TOKEN", arq)
    monkeypatch.setattr(cofre.guardar, "__defaults__", (arq,))
    monkeypatch.setattr(cofre.ler, "__defaults__", (arq,))
    cofre.guardar("velho", "s")
    monkeypatch.setattr(main, "renovar_token", lambda c, s, r: ("acesso", "novo" if r == "velho" else "x"))
    ml, modo = main.conectar_ml(Config(ml_client_id="c", ml_client_secret="s"))
    assert ml.token == "acesso" and modo == "com token"
    assert cofre.ler("s") == "novo"


# ---------- descoberta e link de afiliado ----------

def test_afiliado():
    from bot import afiliado
    url = afiliado.montar("https://www.mercadolivre.com.br/p/MLB123?x=1#y", "chocalho", "999")
    assert url == "https://www.mercadolivre.com.br/p/MLB123?matt_word=chocalho&matt_tool=999"
    with pytest.raises(ValueError):
        afiliado.montar("https://x", "", "")


class SessaoRotas:
    def __init__(self, rotas):
        self.rotas, self.chamadas = rotas, []

    def get(self, url, params=None, headers=None, timeout=None):
        caminho = url.replace("https://api.mercadolibre.com", "")
        self.chamadas.append(caminho)
        status, dados = self.rotas.get(caminho, (404, {"message": "not found"}))
        return Resp(status, dados)


def test_catalogo_menor_preco_e_cache():
    s = SessaoRotas({
        "/products/MLB9": (200, {"name": "Fralda Huggies XG", "pictures": [{"url": "https://i/a-I.jpg"}],
                                 "buy_box_winner": None}),
        "/products/MLB9/items": (200, {"results": [{"price": 194.99, "original_price": 197.75},
                                                   {"price": 180.0, "original_price": 250.0}]}),
    })
    ml = MercadoLivre("t", session=s)
    i = ml.catalogo("MLB9")
    assert (i.titulo, i.preco, i.preco_original, i.disponivel) == ("Fralda Huggies XG", 180.0, 250.0, True)
    assert i.imagem == "https://i/a-O.jpg"
    s.chamadas.clear()
    ml.catalogo("MLB9", "Fralda", "img")
    assert s.chamadas == ["/products/MLB9/items"]  # usou o cache, sem pedir nome/foto
    assert ml.catalogo("MLB8", "X", None).disponivel is False  # ninguém vendendo


def test_descobrir():
    from bot import descoberta
    s = SessaoRotas({
        "/categories/MLB1384": (200, {"children_categories": [
            {"id": "MLB1396", "name": "Roupas"}, {"id": "MLB39965", "name": "Alimentos"}]}),
        "/categories/MLB1132": (200, {"children_categories": [{"id": "MLB1166", "name": "Pelúcias"}]}),
        "/highlights/MLB/category/MLB1384": (200, {"content": [
            {"id": "MLB2", "position": 2, "type": "PRODUCT"}, {"id": "MLB1", "position": 1, "type": "ITEM"},
            {"id": "MLB7", "position": 3, "type": "USER_PRODUCT"}]}),
        "/highlights/MLB/category/MLB1396": (200, {"content": [{"id": "MLB3", "position": 1, "type": "PRODUCT"}]}),
        "/highlights/MLB/category/MLB1166": (403, {"message": "forbidden"}),
    })
    achados = descoberta.descobrir(MercadoLivre("t", session=s), por_categoria=5, log=lambda m: None)
    assert achados == {
        "MLB2": {"tipo": "catalogo", "categoria": "outros", "pos": 0},
        "MLB3": {"tipo": "catalogo", "categoria": "roupa", "pos": 0},
    }
    assert "/highlights/MLB/category/MLB39965" not in s.chamadas  # categoria excluída


def test_montar_lista_e_descoberta_periodica(monkeypatch):
    from bot import main
    cfg = Config(matt_word="w", matt_tool="1")
    e = est.novo()
    chamadas = []
    monkeypatch.setattr(main, "descobrir", lambda ml, n, log: chamadas.append(1) or
                        {"MLB5": {"tipo": "catalogo", "categoria": "brinquedo"}})
    assert main.atualizar_descoberta(cfg, None, e, AGORA)
    assert not main.atualizar_descoberta(cfg, None, e, AGORA + timedelta(hours=5))
    assert main.atualizar_descoberta(cfg, None, e, AGORA + timedelta(hours=21))
    assert len(chamadas) == 2
    planilha = [Produto("MLB9", "item", "x", "", "fralda", None, 2)]
    lista = main.montar_lista(cfg, planilha, e)
    assert [p.id for p in lista] == ["MLB9", "MLB5"]
    assert lista[0].link_afiliado == "https://produto.mercadolivre.com.br/MLB-9?matt_word=w&matt_tool=1"
    assert lista[1].link_afiliado == "https://www.mercadolivre.com.br/p/MLB5?matt_word=w&matt_tool=1"


# ---------- ciclo ----------

def test_proximo_horario():
    from bot.ciclo import proximo_horario
    d = lambda h, m, dia=6: datetime(2026, 11, dia, h, m, tzinfo=FUSO)
    assert proximo_horario(d(10, 0), 8, 22) == d(10, 20)
    assert proximo_horario(d(21, 50), 8, 22) == d(8, 2, 7)  # passou das 22h: amanhã cedo
    assert proximo_horario(d(3, 0), 8, 22) == d(8, 2)  # madrugada: hoje às 8h


# ---------- lote do Linkbuilder ----------

def test_lote_fluxo_completo():
    from bot import lote
    e = est.novo()
    roupa = avaliar(Produto("MLB2", "catalogo", "", "x?matt_word=w", "roupa", None, 0),
                    info(80, 100, "MLB2"), e, AGORA)  # 20%, mas roupa pesa mais
    brinq = avaliar(Produto("MLB1", "catalogo", "", "x?matt_word=w", "brinquedo", None, 0),
                    info(78, 100, "MLB1"), e, AGORA)  # 22%
    urls = lote.montar_lote(e, [(brinq, "MLB111"), (roupa, "MLB222"), (brinq, "MLB111")], 10, AGORA)
    assert urls == [lote.url_linkbuilder("MLB222"), lote.url_linkbuilder("MLB111")]
    assert e["lote"]["ids"] == ["MLB2", "MLB1"]
    ok, msg = lote.aplicar_resposta(e, "https://meli.la/AAA")
    assert not ok and "não salvei" in msg
    ok, msg = lote.aplicar_resposta(e, "aqui:\nhttps://meli.la/AAA\nhttps://meli.la/BBB")
    assert ok and e["links"] == {"MLB2": "https://meli.la/AAA", "MLB1": "https://meli.la/BBB"}
    assert e["lote"] is None


def test_modo_oficial_so_posta_com_link_e_manda_lote():
    from bot import main
    e = est.novo()
    produtos = [Produto("MLB1", "catalogo", "", "https://x/p/MLB1?matt_word=w&matt_tool=1", "fralda", None, 0),
                Produto("MLB2", "catalogo", "", "https://meli.la/ok", "fralda", None, 0)]
    infos = {"MLB1": info(50, 100, "MLB1"), "MLB2": info(70, 100, "MLB2")}
    infos["MLB1"].item_id = "MLB999"
    tg = TGFalso()
    enviadas = main.rodar("normal", Config(canal="@c", admin_chat="123", max_por_rodada=5),
                          MLFalso(infos), tg, e, produtos, agora=AGORA)
    assert [o.id for o in enviadas] == ["MLB2"]  # MLB1 tem desconto maior, mas não tem link oficial
    assert e["lote"]["ids"] == ["MLB1"]
    assert any("Linkbuilder" in t[2] for t in tg.enviados)
    # Com lote pendente, não manda outro
    n = len(tg.enviados)
    main.rodar("normal", Config(canal="@c", admin_chat="123"), MLFalso(infos), tg, e, produtos,
               agora=AGORA + timedelta(minutes=20))
    assert not any("Linkbuilder" in t[2] for t in tg.enviados[n:])
    # Lote antigo maior que 30 (feito antes do limite) é refeito
    e["lote"]["ids"] = ["MLB1"] * 40
    main.rodar("normal", Config(canal="@c", admin_chat="123"), MLFalso(infos), tg, e, produtos,
               agora=AGORA + timedelta(minutes=40))
    assert e["lote"]["ids"] == ["MLB1"] and e["lotes_dia"][AGORA.date().isoformat()] == 2
    # Respondeu: o próximo sai, até o limite do dia
    e["lote"] = None
    e["lotes_dia"] = {AGORA.date().isoformat(): 3}
    n = len(tg.enviados)
    main.rodar("normal", Config(canal="@c", admin_chat="123"), MLFalso(infos), tg, e, produtos,
               agora=AGORA + timedelta(minutes=60))
    assert not any("Linkbuilder" in t[2] for t in tg.enviados[n:])


class TGCmd:
    """Telegram falso para os comandos."""
    def __init__(self, updates=()):
        self.updates, self.textos, self.ofertas = list(updates), [], []

    def atualizacoes(self, offset=None):
        return self.updates

    def enviar_texto(self, chat, t, html=False, botoes=None, responder_a=None):
        self.textos.append((chat, t))
        self.respostas = getattr(self, "respostas", []) + [responder_a]
        return {"message_id": 500 + len(self.textos)}

    def editar_texto(self, chat, message_id, texto, html=True):
        self.editados = getattr(self, "editados", []) + [(chat, message_id, texto)]

    def enviar_oferta(self, chat, legenda, imagem=None):
        self.ofertas.append((chat, legenda))

    def membros(self, chat):
        return 120


class PaginaFalsa:
    def __init__(self, texto):
        self.texto = texto

    def get(self, url, headers=None, timeout=None):
        class R: pass
        r = R(); r.text = self.texto
        return r


HTML_SOCIAL = 'x"item_id":"MLB555"y"product_id":"MLB9"z ... "item_id":"MLB777" "product_id":"MLB8"'


def cfg_cmd():
    return Config(canal="@canal", admin_chat="123")


def test_resolver_meli():
    from bot import comandos
    assert comandos.resolver_meli("https://meli.la/x", PaginaFalsa(HTML_SOCIAL)) == ("catalogo", "MLB9")
    assert comandos.resolver_meli("https://meli.la/x", PaginaFalsa('"item_id":"MLB5"')) == ("item", "MLB5")
    assert comandos.resolver_meli("https://meli.la/x", PaginaFalsa("nada")) is None


def test_comando_link_avulso_posta_e_passa_a_acompanhar():
    from bot import comandos
    e, tg = est.novo(), TGCmd()
    ml = MLFalso({"MLB9": InfoProduto("MLB9", "Body Bebê Kit 3", 50, 80, "img", True)})
    r = comandos.tratar_texto("olha esse https://meli.la/AbC", tg, ml, e, cfg_cmd(), AGORA,
                              session=PaginaFalsa(HTML_SOCIAL))
    assert r.startswith("✅ Postado") and tg.ofertas[0][0] == "@canal"
    assert e["links"]["MLB9"] == "https://meli.la/AbC" and "MLB9" in e["manuais"]
    assert "MLB9" in e["postados"]
    # Entra na lista de acompanhamento do bot
    from bot.main import montar_lista
    assert "MLB9" in [p.id for p in montar_lista(Config(matt_word="w", matt_tool="1"), [], e)]


def test_comando_link_bloqueado_nbcal():
    from bot import comandos
    e, tg = est.novo(), TGCmd()
    ml = MLFalso({"MLB9": InfoProduto("MLB9", "Mamadeira Anticólica 260ml", 30, 60, None, True)})
    r = comandos.tratar_texto("https://meli.la/AbC", tg, ml, e, cfg_cmd(), AGORA, session=PaginaFalsa(HTML_SOCIAL))
    assert r.startswith("🚫") and not tg.ofertas


def test_comando_lote_tem_prioridade():
    from bot import comandos
    e, tg = est.novo(), TGCmd()
    e["lote"] = {"dia": "x", "ids": ["MLB1", "MLB2"], "urls": ["u", "v"]}
    r = comandos.tratar_texto("https://meli.la/A https://meli.la/B", tg, MLFalso({}), e, cfg_cmd(), AGORA)
    assert "salvos" in r and e["links"] == {"MLB1": "https://meli.la/A", "MLB2": "https://meli.la/B"}
    assert not tg.ofertas


def test_comando_cupom_e_ajuda():
    from bot import comandos
    e, tg = est.novo(), TGCmd()
    r = comandos.tratar_texto("Cupom: 20% OFF em brinquedos, código BRINCA20", tg, None, e, cfg_cmd(), AGORA)
    assert r.startswith("✅") and tg.textos[0][0] == "@canal" and "BRINCA20" in tg.textos[0][1]
    assert "#publi" not in tg.textos[0][1]
    assert "Compartilhar" in comandos.tratar_texto("https://www.mercadolivre.com.br/x/p/MLB1", tg, None, e,
                                                   cfg_cmd(), AGORA)
    assert "O que você pode me mandar" in comandos.tratar_texto("oi", tg, None, e, cfg_cmd(), AGORA)


def test_processar_membros_e_resumo():
    from bot import comandos
    e = est.novo()
    e["membros_hist"] = {"2026-11-04": 100}
    entra = {"old_chat_member": {"status": "left"}, "new_chat_member": {"status": "member"}}
    sai = {"old_chat_member": {"status": "member"}, "new_chat_member": {"status": "left"}}
    tg = TGCmd([{"update_id": 7, "chat_member": entra}, {"update_id": 8, "chat_member": entra},
                {"update_id": 9, "chat_member": sai},
                {"update_id": 10, "message": {"chat": {"id": 999}, "text": "oi"}},
                {"update_id": 11, "message": {"chat": {"id": 123}, "text": "resumo"}}])
    est.registrar_post(e, "MLB1", 50, AGORA, "Fralda Pampers G", 0.4)
    comandos.processar(tg, None, e, cfg_cmd(), AGORA, log=lambda m: None)
    assert e["tg_offset"] == 12 and e["membros_dia"][AGORA.date().isoformat()] == {"entrou": 2, "saiu": 1}
    resumo = tg.textos[-1][1]
    assert tg.textos[-1][0] == "123" and "120" in resumo and "2 entraram" in resumo and "-40% Fralda" in resumo
    # Resumo automático: só na última hora, uma vez por dia
    tg2 = TGCmd()
    comandos.talvez_resumo_diario(tg2, e, cfg_cmd(), AGORA.replace(hour=15), log=lambda m: None)
    assert not tg2.textos
    comandos.talvez_resumo_diario(tg2, e, cfg_cmd(), AGORA.replace(hour=21), log=lambda m: None)
    comandos.talvez_resumo_diario(tg2, e, cfg_cmd(), AGORA.replace(hour=21, minute=40), log=lambda m: None)
    assert len(tg2.textos) == 1


# ---------- ranking, ritmo e chamadas ----------

def test_pontuacao_e_ritmo():
    from bot.ofertas import limite_hora, meta_ate_agora, pontuacao
    e = est.novo()
    roupa = avaliar(Produto("A", "catalogo", "", "l", "roupa", None, 0), info(80, 100, "A"), e, AGORA)
    brinq = avaliar(Produto("B", "catalogo", "", "l", "brinquedo", None, 0), info(76, 100, "B"), e, AGORA)
    assert pontuacao(roupa) < pontuacao(brinq)  # comissão não pesa mais: 24% de desconto ganha de 20%
    assert pontuacao(brinq, 0) > pontuacao(brinq, 10)  # top 3 dos mais vendidos ganha bônus
    assert meta_ate_agora(50, 21) == 50 and meta_ate_agora(50, 8) < meta_ate_agora(50, 12)
    # O almoço "pesa" mais que uma hora comum
    assert meta_ate_agora(50, 12) - meta_ate_agora(50, 11) > meta_ate_agora(50, 10) - meta_ate_agora(50, 9)
    assert limite_hora(4, 20) == 6 and limite_hora(4, 10) == 4


def test_ritmo_guarda_posts_para_a_noite():
    produtos = [prod(f"MLB{i}") for i in range(1, 30)]
    ml = MLFalso({f"MLB{i}": info(50, 100, f"MLB{i}") for i in range(1, 30)})
    e = est.novo()
    cfg = Config(canal="@c", max_por_rodada=5, max_por_hora=10, max_por_dia=20)
    cedo = rodar("normal", cfg, ml, TGFalso(), e, produtos, agora=AGORA.replace(hour=8, minute=5))
    assert 0 < len(cedo) <= 2  # 8h: só a "cota" da primeira hora


def test_chamada_por_categoria():
    import random as _r
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    o.categoria = "brinquedo"
    o.titulo = "Produto generico qualquer"
    textos = {mensagens._abertura(o, _r.Random(i)) for i in range(40)}
    assert any(t in mensagens.CHAMADAS["brinquedo"] for t in textos)
    assert any(t in mensagens.ABERTURAS for t in textos)
    # Categoria do ML que o título não confirma não vira frase (porta-dentes na categoria "quarto")
    o.categoria, o.titulo = "quarto", "Porta Dentes Infantil Com Porta Moedas E Aplicativo Cor Azul"
    textos = {mensagens._abertura(o, _r.Random(i)) for i in range(80)}
    assert not any(t in mensagens.CHAMADAS["quarto"] for t in textos)
    assert any("dentinho" in t or "Fada do Dente" in t for t in textos)
    o.titulo = "Produto generico qualquer"
    assert not any(mensagens._abertura(o, _r.Random(i)) in mensagens.CHAMADAS["quarto"] for i in range(40))
    o.titulo = "Lençol Avulso Infantil Estampado"
    assert any(mensagens._abertura(o, _r.Random(i)) in mensagens.CHAMADAS["quarto"] for i in range(80))


def test_abertura_combina_com_o_produto():
    import random as _r
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    o.titulo, o.categoria = "Banheira Bebê Dobrável Com Suporte", "higiene"
    textos = {mensagens._abertura(o, _r.Random(i)) for i in range(80)}
    _, frases = mensagens._frases_do_produto(o.titulo)
    assert any(t in frases for t in textos)
    assert "🪇 Chacoalhou o preço da banheira!" in textos or any("da banheira" in t for t in textos)
    assert not any("fralda" in t.lower() for t in textos)  # nada de frase de outro produto
    # Sem preço "de": nenhuma frase dizendo que o preço caiu
    o.preco_de = None
    sem_de = {mensagens._abertura(o, _r.Random(i)) for i in range(80)}
    assert not any(t in mensagens.ABERTURAS_PRECO or "preço" in t for t in sem_de)
    assert mensagens._frases_do_produto("Fralda Turma da Mônica M 50 un")[0] == "da fralda"
    assert mensagens._frases_do_produto("Kit Berço Protetor Trança")[1][0].startswith("🛏️")
    # Produto principal vem primeiro no título: berço com mosquiteiro é berço
    assert mensagens._frases_do_produto("Berço Co-sleeper Com Mosquiteiro")[0] == "do berço"
    assert mensagens._frases_do_produto("Cadeirinha De Descanso Musical")[0] == "da cadeirinha de descanso"
    assert mensagens._frases_do_produto("Trocador De Fraldas Portátil")[0] == "do trocador"


# ---------- página (vitrine) ----------

def test_vitrine(tmp_path):
    from bot import vitrine
    e = est.novo()
    o = avaliar(Produto("MLB1", "catalogo", "", "https://meli.la/A", "roupa", None, 0), info(60, 100, "MLB1"), e, AGORA)
    o.titulo = "Body <bebê> & cia"
    vitrine.guardar(e, [o], AGORA)
    arq = tmp_path / "index.html"
    assert vitrine.talvez_publicar(e, "@chocalho", AGORA, arq, log=lambda m: None)
    h = arq.read_text()
    assert "https://t.me/chocalho" in h and "Body &lt;bebê&gt; &amp; cia" in h and "%" not in h.split("<body>")[1].split("<script>")[0]
    assert "https://meli.la/A" in h and "#publi" in h and 'data-f="roupa"' in h and "R$ 100,00" in h
    assert "[[" not in h  # todos os campos do modelo foram preenchidos
    # Mesma hora: não reescreve; hora seguinte sem mudança: também não
    assert not vitrine.talvez_publicar(e, "@chocalho", AGORA, arq, log=lambda m: None)
    assert not vitrine.talvez_publicar(e, "@chocalho", AGORA + timedelta(hours=1), arq, log=lambda m: None)
    o.preco = 55
    vitrine.guardar(e, [o], AGORA)
    assert vitrine.talvez_publicar(e, "@chocalho", AGORA + timedelta(hours=1), arq, log=lambda m: None)


def test_vitrine_selos_e_shopee():
    from types import SimpleNamespace
    from bot import vitrine
    e = est.novo()
    # 10 dias a R$ 100, hoje a R$ 80: baixou de verdade (preço normal R$ 100)
    for d in range(10, 0, -1):
        est.registrar_preco(e, "MLB9", 100.0, AGORA - timedelta(days=d))
    est.registrar_preco(e, "MLB9", 80.0, AGORA)
    item = {"id": "MLB9", "preco": 80.0}
    assert vitrine.selo(e, item, AGORA) == ("baixou", 100.0)
    # preço sempre igual: sem selo, mesmo com "de" alto no anúncio
    for d in range(10, -1, -1):
        est.registrar_preco(e, "MLB8", 50.0, AGORA - timedelta(days=d))
    assert vitrine.selo(e, {"id": "MLB8", "preco": 50.0}, AGORA) == (None, None)
    # pouco histórico: sem selo
    est.registrar_preco(e, "MLB7", 30.0, AGORA)
    assert vitrine.selo(e, {"id": "MLB7", "preco": 30.0}, AGORA) == (None, None)
    o = SimpleNamespace(id="SHP1", titulo="Kit massinha", preco=19.9, preco_de=None, a_partir=True,
                        imagem="https://x/y.jpg", categoria="brinquedo")
    vitrine.guardar_shopee(e, o, "https://s.shopee.com.br/site", AGORA)
    vitrine.guardar_shopee(e, o, "https://s.shopee.com.br/site", AGORA)
    assert len(e["vitrine_shopee"]) == 1
    h = vitrine.gerar_html(e, "@chocalho", "https://chat.whatsapp.com/ABC", AGORA)
    assert "Shopee" in h and "a partir de" in h and "https://s.shopee.com.br/site" in h and "chat.whatsapp.com" in h
    # some depois de 36 h
    vitrine.guardar_shopee(e, SimpleNamespace(**{**o.__dict__, "id": "SHP2"}), "l", AGORA + timedelta(hours=40))
    assert [i["id"] for i in e["vitrine_shopee"]] == ["SHP2"]


def test_intervalo_aleatorio_entre_posts(monkeypatch):
    import random as _r
    from bot import main
    esperas = []
    monkeypatch.setattr(main, "dormir", lambda seg: esperas.append(seg))
    produtos = [prod(f"MLB{i}") for i in range(1, 6)]
    ml = MLFalso({f"MLB{i}": info(50, 100, f"MLB{i}") for i in range(1, 6)})
    cfg = Config(canal="@c", max_por_rodada=3, max_por_hora=10, max_por_dia=50,
                 intervalo_min=4, intervalo_max=8, atraso_max=3)
    enviadas = main.rodar("normal", cfg, ml, TGFalso(), est.novo(), produtos, agora=AGORA, rng=_r.Random(3))
    assert len(enviadas) == 3 and len(esperas) == 3  # atraso inicial + 2 intervalos
    assert 0 <= esperas[0] <= 180 and all(240 <= x <= 480 for x in esperas[1:])
    assert esperas[1] != esperas[2]


# ---------- cupons: esgotado e validade ----------

def test_extrair_codigo_e_validade():
    from bot import comandos
    assert comandos.extrair_codigo("15% OFF em fraldas, código fralda15") == "FRALDA15"
    assert comandos.extrair_codigo("R$ 20 OFF acima de R$ 99 com BEBE20 no app") == "BEBE20"
    assert comandos.extrair_codigo("10% OFF em tudo") is None
    v = comandos.extrair_validade
    assert v("válido até 10/11", AGORA) == AGORA.replace(day=10, hour=23, minute=59, second=0)
    assert v("até 10/11 às 18h", AGORA) == AGORA.replace(day=10, hour=18, minute=0, second=0)
    assert v("só hoje!", AGORA) == AGORA.replace(hour=23, minute=59, second=0)
    assert v("até 15h30", AGORA) == AGORA.replace(hour=15, minute=30, second=0)
    assert v("até 05/01", AGORA.replace(month=12)).year == AGORA.year + 1
    assert v("sem data", AGORA) is None


def test_cupom_esgotou_e_vence():
    from bot import comandos
    e, tg = est.novo(), TGCmd()
    r = comandos.tratar_texto("cupom 20% OFF em brinquedos, código BRINCA20, até 10/11", tg, None, e,
                              cfg_cmd(), AGORA)
    assert "esgotou BRINCA20" in r and "10/11" in r
    c = e["cupons"]["BRINCA20"]
    assert c["status"] == "ativo" and c["post"] == 501 and c["validade"].startswith("2026-11-10T23:59")
    comandos.tratar_texto("cupom 10% OFF em roupas, código ROUPA10", tg, None, e, cfg_cmd(), AGORA)
    assert "Me diga qual" in comandos.tratar_texto("esgotou", tg, None, e, cfg_cmd(), AGORA)
    r = comandos.tratar_texto("Esgotou brinca20", tg, None, e, cfg_cmd(), AGORA)
    assert r.startswith("✅") and e["cupons"]["BRINCA20"]["status"] == "esgotado"
    assert tg.editados[-1][1] == 501 and "ESGOTADO" in tg.editados[-1][2]
    assert tg.respostas[-1] == 501 and "esgotou" in tg.textos[-1][1]
    # Validade: ROUPA10 não tem data; um cupom "só hoje" vence às 23h59
    comandos.tratar_texto("cupom R$ 15 OFF em fraldas, código FRALDA15, só hoje", tg, None, e, cfg_cmd(), AGORA)
    comandos.verificar_cupons(tg, cfg_cmd(), e, AGORA.replace(hour=22), log=lambda m: None)
    assert e["cupons"]["FRALDA15"]["status"] == "ativo"
    comandos.verificar_cupons(tg, cfg_cmd(), e, AGORA + timedelta(days=1), log=lambda m: None)
    assert e["cupons"]["FRALDA15"]["status"] == "encerrado" and "ENCERRADO" in tg.editados[-1][2]
    assert e["cupons"]["ROUPA10"]["status"] == "ativo"
    comandos.verificar_cupons(tg, cfg_cmd(), e, AGORA + timedelta(days=11), log=lambda m: None)
    assert e["cupons"] == {} and e["posts_cupom"] == {}  # antigos são esquecidos


# ---------- canal de cupons do Mercado Livre (posts reais) ----------

POST_ML_1 = """Meio-dia: entrada, prato principal e sobremesa servidos juntos!

🎟️ SEMPREOFF 👉 R$300 OFF
Tecnologia | Compra mínima: R$2.199
Válido somente em 06.11, em até 90% da categoria.
🔗 https://bit.ly/4A8Qi2M

🎟️ MOMENTOPROMO 👉 30% OFF
Compra mín: R$1 | Desconto máx: R$500
Válido até 31.12, ou enquanto durarem os estoques, em produtos elegíveis.
🔗 https://bit.ly/4jVaBMn

🎟️ GANHOUOFF 👉 30% OFF
Compra mín: R$1 | Desconto máx: R$500
Válido até 28.12, ou enquanto durarem os estoques, em produtos elegíveis.
🔗 https://bit.ly/4fh8yyT

Buchinho cheio, agora é só dar aquela arrasada!"""

POST_ML_LOTE = """🚚📦 Descarregando o segundo lote:

🎟️ OFFPRACONSTRU 👉 20% OFF
Indústria e Comércio
Compra mín: R$79 | Desconto máx: R$80

🎟️ MODAKIDS 👉 15% OFF
Moda Infantil
Compra mín: R$99 | Desconto máx: R$50

🎟️ SAUDEMELI 👉 10% OFF
Saúde
Compra mín: R$79 | Desconto máx: R$40

Compartilhe!
🔗 https://bit.ly/4BHIUNj"""

POST_ML_UPDATE = """Confirmado: cupons aumentaram o percentual de desconto:

🎟️ CLIENTESTOP: 10% → 15% OFF
📱 Tecnologia

🎟️ MOMENTOPROMO: 30% → 35% OFF

Compartilhe agora!
🔗 https://bit.ly/4AcBZu8
Válidos até hoje (05/11), em até 90% das respectivas categorias."""

POST_ML_OFERTAS = """Virou o dia, ofertas exclusivas:

💻 Notebook Lenovo IdeaPad Core 3, 8GB/128GB
💰 De ~~R$ 3.999~~ por R$ 3.389 | Pix: R$ 3.287,33
🔗 https://bit.ly/4ir6PJA"""


def test_parse_cupons_ml():
    from bot import cupons_ml
    c = {x["codigo"]: x for x in cupons_ml.parse(POST_ML_1, AGORA)}
    assert list(c) == ["SEMPREOFF", "MOMENTOPROMO", "GANHOUOFF"]
    assert c["SEMPREOFF"]["categoria"] == "Tecnologia" and c["SEMPREOFF"]["minimo"] == "R$2.199"
    assert c["SEMPREOFF"]["validade"] == AGORA.replace(day=6, hour=23, minute=59, second=0)
    assert c["MOMENTOPROMO"]["categoria"] is None and c["MOMENTOPROMO"]["maximo"] == "R$500"
    assert c["MOMENTOPROMO"]["validade"].month == 12 and c["MOMENTOPROMO"]["link"] == "https://bit.ly/4jVaBMn"
    lote_ = {x["codigo"]: x for x in cupons_ml.parse(POST_ML_LOTE, AGORA)}
    assert lote_["MODAKIDS"]["categoria"] == "Moda Infantil" and lote_["MODAKIDS"]["link"] == "https://bit.ly/4BHIUNj"
    up = {x["codigo"]: x for x in cupons_ml.parse(POST_ML_UPDATE, AGORA)}
    assert up["CLIENTESTOP"]["antes"] == "10%" and up["CLIENTESTOP"]["desconto"] == "15% OFF"
    assert up["CLIENTESTOP"]["categoria"] == "Tecnologia"
    assert up["MOMENTOPROMO"]["validade"] == AGORA.replace(hour=23, minute=59, second=0)
    assert cupons_ml.parse(POST_ML_OFERTAS, AGORA) == []
    assert cupons_ml.relevante({"categoria": None}) and cupons_ml.relevante({"categoria": "Moda Infantil"})
    assert not cupons_ml.relevante({"categoria": "Tecnologia"})
    assert cupons_ml.relevante({"categoria": "Tecnologia"}, "todas")


def test_tratar_mensagens_do_canal_ml():
    from bot import comandos, cupons_ml
    e, tg = est.novo(), TGCmd()
    log = lambda m: None
    n = cupons_ml.tratar_mensagem(POST_ML_1, tg, cfg_cmd(), e, AGORA, log=log)
    assert n == 2  # Tecnologia fica de fora
    canal = [t for c, t in tg.textos if c == "@canal"]
    assert "MOMENTOPROMO" in canal[0] and "GANHOUOFF" in canal[0] and "SEMPREOFF" not in canal[0]
    assert "Ativar o cupom" in canal[0] and "Cupons do Mercado Livre" in canal[0]
    # Repetido: não posta de novo
    assert cupons_ml.tratar_mensagem(POST_ML_1, tg, cfg_cmd(), e, AGORA, log=log) == 0
    # Atualização de um cupom já postado: edita e avisa
    cupons_ml.tratar_mensagem(POST_ML_UPDATE, tg, cfg_cmd(), e, AGORA, log=log)
    assert "35% OFF</b> ⬆️" in tg.editados[-1][2] and "Melhorou" in tg.textos[-1][1]
    assert "Desconto máx.: R$500" in tg.editados[-1][2]  # mantém as regras do post original
    # Esgotar um cupom risca só ele no post
    comandos.tratar_texto("esgotou ganhouoff", tg, None, e, cfg_cmd(), AGORA)
    texto = tg.editados[-1][2]
    assert "<s><b>🎟️ GANHOUOFF" in texto and "❌ esgotou" in texto and "Cupons do Mercado Livre" in texto
    # Vencido: GANHOUOFF esgotado, MOMENTOPROMO (atualizado: até hoje) encerra à noite
    cupons_ml.tratar_mensagem(POST_ML_LOTE, tg, cfg_cmd(), e, AGORA, log=log)
    comandos.verificar_cupons(tg, cfg_cmd(), e, AGORA + timedelta(days=1), log=log)
    assert e["cupons"]["MOMENTOPROMO"]["status"] == "encerrado"
    assert e["cupons"]["MODAKIDS"]["status"] == "ativo"  # sem data: continua
    # Nada de ofertas de produto
    assert cupons_ml.tratar_mensagem(POST_ML_OFERTAS, tg, cfg_cmd(), e, AGORA, log=log) == 0


def test_sessao_criptografada(tmp_path):
    from bot import cupons_ml
    arq = tmp_path / "s.enc"
    cupons_ml.guardar_seguro({"sessao": "1Babc"}, "hash123", arq)
    assert b"1Babc" not in arq.read_bytes()
    assert cupons_ml.ler_seguro("hash123", arq) == {"sessao": "1Babc"}


def test_reconfere_preco_antes_de_postar(monkeypatch):
    from bot import main
    monkeypatch.setattr(main, "dormir", lambda seg: None)
    produtos = [prod("MLB1"), prod("MLB2"), prod("MLB3")]
    infos = {"MLB1": info(50, 100, "MLB1"), "MLB2": info(60, 100, "MLB2"), "MLB3": info(70, 100, "MLB3")}

    class MLMuda(MLFalso):
        """Na segunda consulta, a MLB1 já voltou ao preço cheio."""
        def __init__(self, infos):
            super().__init__(infos)
            self.vezes = {}

        def catalogo(self, pid, titulo=None, imagem=None):
            self.vezes[pid] = self.vezes.get(pid, 0) + 1
            if pid == "MLB1" and self.vezes[pid] > 1:
                return InfoProduto("MLB1", "Fralda", 100, None, None, True)
            return self.infos[pid]

    produtos = [Produto(p.id, "catalogo", "", "https://meli.la/x", "fralda", None, 0) for p in produtos]
    cfg = Config(canal="@c", max_por_rodada=2, max_por_hora=10, max_por_dia=50, intervalo_min=4, intervalo_max=8)
    rodadas = []
    enviadas = main.rodar("normal", cfg, MLMuda(infos), TGFalso(), est.novo(), produtos, agora=AGORA,
                          tarefa=lambda: rodadas.append(1))
    assert [o.id for o in enviadas] == ["MLB2", "MLB3"]  # MLB1 acabou e foi pulada
    assert rodadas  # mensagens e cupons conferidos durante a espera entre posts


def test_vitrine_com_grupo_whatsapp(tmp_path):
    from bot import vitrine
    e = est.novo()
    o = avaliar(Produto("MLB1", "catalogo", "", "https://meli.la/A", "roupa", None, 0), info(60, 100, "MLB1"), e, AGORA)
    vitrine.guardar(e, [o], AGORA)
    arq = tmp_path / "i.html"
    assert vitrine.talvez_publicar(e, "@c", AGORA, arq, log=lambda m: None, grupo_wa="https://chat.whatsapp.com/X")
    h = arq.read_text()
    assert "Entrar no grupo do WhatsApp" in h and 'href="https://chat.whatsapp.com/' in h and 'data-wa="' in h and "t.me/c" in h
    g = (tmp_path / "grupo.html").read_text()
    assert "fbq('init','1828540891726257')" in g and "fbq('init','1828540891726257')" in h
    assert '"X"' in g and "intent://" not in g and "whatsapp://chat?code=" in g
    assert 'id="planob"' in h and "intent://" not in h and "planob-copiar" in h


def test_arte_da_oferta():
    from PIL import Image
    import io
    from bot import arte
    o = avaliar(prod(), info(70, 100), est.novo(), AGORA)
    o.titulo = "Fralda Pampers Confort Sec Tamanho G Pacote com 92 Unidades Super Absorvente Noturna Extra"
    png = arte.gerar(o, foto=Image.new("RGBA", (500, 500), (200, 220, 255, 255)))
    img = Image.open(io.BytesIO(png))
    assert img.size == (1080, 1350)
    assert Image.open(io.BytesIO(arte.gerar(o))).size == (1080, 1350)  # sem foto também funciona


def test_pacote_do_dia_monta_tudo(monkeypatch):
    import random
    from datetime import datetime
    from PIL import Image
    from bot import arte, conteudo
    monkeypatch.setattr(arte, "foto_de_capa", lambda temas, rng=None: Image.new("RGB", (1200, 1600), (240, 230, 220)))
    itens = [{"id": f"MLB{i}", "titulo": f"Brinquedo legal número {i} com nome comprido para quebrar linha",
              "preco": 20.0 + i, "de": 40.0 + i, "desconto": 0.4 - i / 100, "link": f"https://meli.la/x{i}",
              "imagem": None, "categoria": "brinquedo"} for i in range(8)]
    itens.append({"id": "MLBadulto", "titulo": "Taco de sinuca", "preco": 10, "de": 50, "desconto": 0.8,
                  "link": "https://meli.la/y", "imagem": None, "categoria": "jogo"})
    estado = {"vitrine": {"em": "x", "itens": itens}}
    enviados = []

    class TG:
        def enviar_texto(self, c, t, html=False, **k): enviados.append(("txt", t))
        def enviar_album(self, c, pngs, leg=None): enviados.append(("album", len(pngs)))
        def enviar_video(self, c, mp4, leg=None): enviados.append(("video", len(mp4)))
        def enviar_foto(self, c, png, leg=None): enviados.append(("foto", leg))
        def enviar_documento(self, c, dados, nome, leg=None, tipo=None): enviados.append(("doc", nome))

    agora = datetime(2026, 11, 9, 10, tzinfo=FUSO)
    assert conteudo.montar_e_enviar(TG(), 1, estado, agora, rng=random.Random(1))
    assert ("album", 6) in enviados  # capa + 4 produtos + final
    assert not any("sinuca" in str(x) for x in enviados)
    assert any(t == "txt" and "#publi" in str(v) and "Comenta GRUPO" in str(v) for t, v in enviados)
    stories = [v for t, v in enviados if t == "foto" and v and v.startswith("📱")]
    assert stories and "meli.la" in stories[0]
    assert len(estado["pacote_usados"]) == 5  # dia 1 do lançamento: 1 carrossel (4) + 1 post
    assert any(t == "txt" and "dia 1 de 3" in str(v) for t, v in enviados)
    assert any(t == "txt" and "Prazer, Chocalho de Ofertas" in str(v) for t, v in enviados)
    assert ("album", 5) in enviados  # post fixado: capa + 3 + final
    assert estado["temas_recentes"] == {"brinquedos": "2026-11-09"}  # categoria com mais promoções

    # Dia 2: temático vira Reel (com capa), e o tema muda (brinquedos foi ontem)
    enviados.clear()
    assert conteudo.montar_e_enviar(TG(), 1, estado, datetime(2026, 11, 10, 10, tzinfo=FUSO), rng=random.Random(1))
    assert any(t == "video" for t, v in enviados) and ("doc", "capa_reel.png") in enviados

    # Dia normal (segunda): 1 carrossel + 2 posts + Reel
    enviados.clear()
    estado.pop("pacote_usados"); estado.pop("temas_recentes")
    assert conteudo.montar_e_enviar(TG(), 1, estado, datetime(2026, 11, 16, 10, tzinfo=FUSO), rng=random.Random(1))
    assert sum(1 for t, v in enviados if t == "album") == 1
    assert any(t == "video" for t, v in enviados)
    assert sum(1 for t, v in enviados if t == "foto" and v and "post do produto" in v) == 2


def test_pacote_pausa_sem_fotos(monkeypatch):
    from datetime import datetime
    from bot import arte, conteudo
    monkeypatch.setattr(arte, "foto_de_capa", lambda temas, rng=None: None)
    itens = [{"id": f"MLB{i}", "titulo": "Brinquedo", "preco": 20.0, "de": 40.0, "desconto": 0.5,
              "link": "https://meli.la/x", "imagem": None, "categoria": "brinquedo"} for i in range(5)]
    msgs = []

    class TG:
        def enviar_texto(self, c, t, html=False, **k): msgs.append(t)

    assert not conteudo.montar_e_enviar(TG(), 1, {"vitrine": {"itens": itens}}, datetime(2026, 11, 9, 10, tzinfo=FUSO))
    assert "pausado" in msgs[0]


def test_variedade_nicho_e_essenciais():
    from bot.ofertas import essencial, tipo_produto
    from bot.filtros import motivo_bloqueio
    assert motivo_bloqueio("Taco De Sinuca Bilhar Profissional Com Capa")
    assert tipo_produto("Babá Eletrônica Monitor 2.4") == tipo_produto("Baba Eletronica Baby Monitor Vb603")
    assert tipo_produto("Banheira Plástica Acqua Trio") == "banheira"
    assert essencial("Fralda Pom Pom Protek G 68 Unidades") and not essencial("Guitarra Infantil")


def test_areas_novas_filtros_e_comando():
    from bot.filtros import fora_da_faixa, motivo_bloqueio
    from bot import descoberta

    assert motivo_bloqueio("Jogo GTA V PS5 Mídia Física")
    assert motivo_bloqueio("Camisa Flamengo Tailandesa 2026")
    assert fora_da_faixa("Console Nintendo Switch OLED", "game") is None
    assert fora_da_faixa("Booster Cartas Pokémon Escarlate", "game") is None
    assert fora_da_faixa("Óculos de Natação Speedo Vanquisher", "esporte", "infantil")
    assert fora_da_faixa("Óculos de Natação Infantil Speedo", "esporte", "infantil") is None

    class MLAreas:
        def mais_vendidos(self, c):
            return [("catalogo", f"MLB{c}x{k}") for k in range(3)]

    achados = descoberta.descobrir_areas(MLAreas(), log=lambda m: None)
    cats = {d["categoria"] for d in achados.values()}
    assert {"roupa", "game", "livro", "escola", "esporte", "casa", "festa"} <= cats
    assert fora_da_faixa("Headset Gamer RGB Nintendo Switch", "game")
    assert fora_da_faixa("Lanterna Tática LED Recarregável", "roupa", "infantil")


def test_buscar_pegar_e_vigiar():
    from bot import busca, lote

    class MLBusca:
        def categoria_da_busca(self, termo):
            return "MLB1387", "Cadeiras de Bebê para Carro"

        def mais_vendidos(self, c):
            return [("catalogo", "MLB2"), ("catalogo", "MLB9")]

        def buscar_produtos(self, termo, limite=10):
            return [("MLB1", "Cadeirinha A"), ("MLB2", "Cadeirinha B")]

        def catalogo(self, pid, titulo=None, imagem=None):
            nomes = {"MLB1": "Cadeirinha Isofix A", "MLB2": "Cadeirinha Isofix B", "MLB9": "Cadeirinha Isofix C"}
            return InfoProduto(pid, nomes[pid], 100, 150 if pid == "MLB2" else None, None, True, item_id=pid + "0")

    e = est.novo()
    txt = busca.buscar("cadeirinha isofix", MLBusca(), e)
    assert "1. Cadeirinha Isofix B" in txt and "top 1 mais vendidos" in txt
    tg = TGFalso()
    assert busca.pegar("1 2", tg, e, cfg_cmd(), AGORA) is None
    assert len(e["lote_extra"]["ids"]) == 2 and e["manuais"]["MLB2"]["pedido"]
    ok, msg = lote.aplicar_resposta(e, "https://meli.la/aaa https://meli.la/bbb")
    assert ok and e["links"]["MLB2"] == "https://meli.la/aaa"
    assert "Vigiando" in busca.vigiar("Carrinho Travel System", e)
    busca.atualizar_vigias(MLBusca(), e, AGORA)
    assert e["manuais"]["MLB1"]["vigia"] == "carrinho travel system"
    assert "Parei" in busca.parar("carrinho travel system", e)


POST_LISTA = """Listão Cupom Mercado Livre #anúncio

R$ 50 OFF em R$ 349: MELIMAISPREDD (Exclusivo Meli+)
✅ Ative aqui para ajudar o grupo: https://mercadolivre.com.br/sec/31qRqvp

10% OFF em R$79, Limitado a R$100: HOJEMESMO
12% OFF, limite de R$200 (Tecnologia): CUPOMTECH
20%OFF (Móveis e Bebês e Pets): MOVEIS0511 BEBESPETS0511
15%OFF (Moda e Beleza): MODABELEZA0511
25% OFF Limitado a R$40 (Full) - FULL0411 (quem resgatou ontem)
👇Grupo só com cupom Mercado Livre: https://chat.whatsapp.com/XYZ"""


def test_parse_lista_de_terceiros():
    from bot import cupons_ml
    c = {x["codigo"]: x for x in cupons_ml.parse_lista(POST_LISTA, AGORA)}
    assert set(c) == {"MELIMAISPREDD", "HOJEMESMO", "CUPOMTECH", "MOVEIS0511", "BEBESPETS0511", "MODABELEZA0511"}
    assert c["MELIMAISPREDD"]["desconto"] == "R$50 OFF" and c["MELIMAISPREDD"]["minimo"] == "R$349"
    assert c["MELIMAISPREDD"]["nota"] == "Exclusivo Meli+"
    assert c["HOJEMESMO"]["minimo"] == "R$79" and c["HOJEMESMO"]["maximo"] == "R$100"
    assert c["BEBESPETS0511"]["validade"] == AGORA.replace(hour=23, minute=59, second=0)
    assert all(x["link"] is None for x in c.values())  # nunca repassa o link de quem postou
    assert cupons_ml.relevante(c["BEBESPETS0511"]) and not cupons_ml.relevante(c["CUPOMTECH"])


def test_canais_configurados(monkeypatch):
    from bot import cupons_ml
    monkeypatch.setenv("TG_CANAL_CUPONS", "https://t.me/+abc")
    monkeypatch.setenv("CUPONS_CANAIS_EXTRA", "https://t.me/cupombr, @outro")
    cs = cupons_ml.canais_configurados()
    assert [(c, k) for c, k, _ in cs] == [("https://t.me/+abc", "cupons_ml_ultimo"),
                                          ("cupombr", "cupons_extra_ultimo:cupombr"),
                                          ("outro", "cupons_extra_ultimo:outro")]
    assert cs[1][2] is cupons_ml.parse_lista


def test_cupom_de_terceiros_postado_sem_link():
    from bot import cupons_ml
    e, tg = est.novo(), TGCmd()
    n = cupons_ml.tratar_mensagem(POST_LISTA, tg, cfg_cmd(), e, AGORA, log=lambda m: None,
                                  parser=cupons_ml.parse_lista)
    canal = [t for c, t in tg.textos if c == "@canal"][0]
    assert n == 5 and "BEBESPETS0511" in canal and "CUPOMTECH" not in canal
    assert "mercadolivre.com.br/sec" not in canal and "whatsapp" not in canal
    assert "Exclusivo Meli+" in canal


def test_fila_whatsapp(tmp_path, monkeypatch):
    import json
    from bot import whatsapp
    monkeypatch.delenv("WA_FILA", raising=False)
    assert whatsapp.enfileirar("oi") is False  # sem fila configurada, não faz nada
    monkeypatch.setenv("WA_FILA", str(tmp_path / "fila"))
    assert whatsapp.enfileirar("*Oferta*", "https://img/x.jpg", AGORA)
    itens = [json.loads(p.read_text()) for p in (tmp_path / "fila").glob("*.json")]
    assert itens == [{"texto": "*Oferta*", "imagem": "https://img/x.jpg", "criado": AGORA.isoformat(), "loja": "ml",
                      "pontos": 9.0}]


def test_cupons_vao_para_fila_do_whatsapp(tmp_path, monkeypatch):
    from bot import cupons_ml
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    e, tg = est.novo(), TGCmd()
    cupons_ml.tratar_mensagem(POST_LISTA, tg, cfg_cmd(), e, AGORA, log=lambda m: None, parser=cupons_ml.parse_lista)
    textos = [p.read_text() for p in tmp_path.glob("*.json")]
    assert len(textos) == 1 and "BEBESPETS0511" in textos[0] and "mercadolivre.com.br/sec" not in textos[0]


def test_cupom_de_lista_que_melhorou_atualiza_o_post():
    from bot import cupons_ml
    e, tg = est.novo(), TGCmd()
    cupons_ml.tratar_mensagem(POST_LISTA, tg, cfg_cmd(), e, AGORA, log=lambda m: None, parser=cupons_ml.parse_lista)
    novo = POST_LISTA.replace("R$ 50 OFF em R$ 349", "R$70 OFF em R$ 349")
    n = cupons_ml.tratar_mensagem(novo, tg, cfg_cmd(), e, AGORA, log=lambda m: None, parser=cupons_ml.parse_lista)
    assert n == 0  # não posta de novo, só atualiza
    avisos = [t for c, t in tg.textos if c == "@canal" and "Melhorou" in t]
    assert avisos and "R$70 OFF" in avisos[-1]
    # Repetido sem mudança: nada acontece
    antes = len(tg.textos)
    cupons_ml.tratar_mensagem(novo, tg, cfg_cmd(), e, AGORA, log=lambda m: None, parser=cupons_ml.parse_lista)
    assert len(tg.textos) == antes


def test_itens_de_casa_que_vazam_das_categorias_de_bebe():
    from bot.filtros import fora_da_faixa
    fora = ["Extensor de Torneira Cromado e Inox com Mangueira Flexível de 15 cm Para Pia",
            "Jogo De Lençol Queen 3 Peças 400 Fios Com Elástico Hotel",
            "Banheira Portátil Dobrável para Spa e Gelo de Alta Qualidade",
            "Kit 2 Redes Nylon Resistente Proteção Pássaros Morcegos",
            "Tenda Mosquiteiro Dobrável Para Cama Casal Solteiro",
            "Jogo De Mantimento 5 Potes Personalizado"]
    for t in fora:
        assert fora_da_faixa(t, "higiene"), t
    dentro = ["Banheira De Bebê Dobrável Portátil Com Termômetro",
              "Berço Co-sleeper Acoplado à Cama de Casal",
              "Fralda Pampers Confort Sec M 80 Unidades",
              "Rede de Proteção para Banho Bebê Toki Baby",
              "Jogo Banco Imobiliário Grande Estrela"]
    for t in dentro:
        assert fora_da_faixa(t, "higiene") is None, t


def test_cupom_na_oferta_so_quando_faz_sentido():
    from types import SimpleNamespace as N
    from bot import cupom_oferta as co, cupons, mensagens
    e = est.novo()
    blocos = [
        ("GERAL30", "<b>🎟️ GERAL30</b> 👉 <b>30% OFF</b>\nCompra mín.: R$1 · Desconto máx.: R$500", None),
        ("AUTO70", "<b>🎟️ AUTO70</b> 👉 <b>R$70 OFF</b>\n📂 Automotivo", None),
        ("BEBES20", "<b>🎟️ BEBES20</b> 👉 <b>20% OFF</b>\n📂 Móveis e Bebês e Pets\nCompra mín.: R$79 · Desconto máx.: R$60", None),
        ("SITETODO10", "<b>🎟️ SITETODO10</b> 👉 <b>R$10 OFF</b>\nCompra mín.: R$79", None),
        ("MELI50", "<b>🎟️ MELI50</b> 👉 <b>R$50 OFF</b>\n⭐ Exclusivo Meli+\nCompra mín.: R$100", None),
    ]
    cupons.publicar(TGCmd(), cfg_cmd(), e, "t", blocos, AGORA)
    banheira = N(titulo="Banheira", preco=389.9, preco_de=499.9, categoria="higiene", link="x", desconto=.2)
    cp = co.melhor_cupom(e, banheira, AGORA)
    assert cp["codigo"] == "BEBES20" and cp["economia"] == 60 and cp["preco"] == 329.9  # 20% limitado a R$60
    barato = N(titulo="Babador", preco=21.6, preco_de=30, categoria="alimentacao", link="x", desconto=.2)
    assert co.melhor_cupom(e, barato, AGORA) is None  # abaixo do mínimo de todos
    lego = N(titulo="LEGO", preco=99.0, preco_de=120, categoria="brinquedo", link="x", desconto=.2)
    assert co.melhor_cupom(e, lego, AGORA)["codigo"] == "SITETODO10"  # só o do site todo vale
    banheira.cupom = cp
    texto = mensagens.montar_whatsapp(banheira)
    assert "BEBES20" in texto and "R$ 329,90" in texto and "elegível" in texto


def test_resumo_traz_o_whatsapp(tmp_path):
    import json
    from bot import comandos
    hoje, ontem = AGORA.date().isoformat(), (AGORA.date() - timedelta(days=1)).isoformat()
    arq = tmp_path / "wa.json"
    arq.write_text(json.dumps({"dia": hoje, "enviados": 3, "membros": {ontem: 40, hoje: 47},
                               "apagados": {hoje: 2}, "conectado": True}))
    txt = "\n".join(comandos._resumo_whatsapp(AGORA, arq))
    assert "47" in txt and "+7 desde ontem" in txt and "Posts no grupo hoje: <b>3</b>" in txt
    assert "apagados: 2" in txt and "Conectado" in txt
    assert comandos._resumo_whatsapp(AGORA, tmp_path / "nao_existe.json") == []


def test_pagina_de_numeros(tmp_path):
    import json
    from bot import numeros
    e = est.novo()
    for k in range(5):
        dia = AGORA - timedelta(days=4 - k)
        e.setdefault("membros_hist", {})[dia.date().isoformat()] = 100 + k * 3
        est.registrar_post(e, f"MLB{k}", 50.0, dia, "Banheira Dobrável", 0.3)
    wa = tmp_path / "wa.json"
    hoje = AGORA.date().isoformat()
    wa.write_text(json.dumps({"dia": hoje, "enviados": 2, "membros": {hoje: 15}, "conectado": True}))
    arq = tmp_path / "docs" / "numeros.html"
    assert numeros.talvez_publicar(e, AGORA, arquivo=arq, arquivo_wa=wa)
    h = arq.read_text()
    assert "noindex" in h and "Números do Chocalho" in h and ">112<" in h  # último total do Telegram
    assert "▲ +3 desde ontem" in h and "Conectado" in h and "polyline" in h
    assert not numeros.talvez_publicar(e, AGORA, arquivo=arq, arquivo_wa=wa)  # menos de 10 min depois
    assert e["hist_dia"][hoje]["posts"] == 1


def test_shopee_assina_e_converte():
    import hashlib, json
    from bot import shopee

    class R:
        def __init__(self, j): self._j = j
        def json(self): return self._j

    class S:
        def post(self, url, data, headers, timeout):
            self.url, self.data, self.headers = url, data, headers
            return R({"data": {"productOfferV2": {"nodes": [
                {"itemId": 123, "productName": "Body Bebê Algodão", "priceMin": "35.00",
                 "priceDiscountRate": 30, "commissionRate": "0.08", "sales": 1500, "ratingStar": "4.8",
                 "imageUrl": "https://x/img.jpg", "offerLink": "https://s.shopee.com.br/abc", "shopType": [1]},
                {"itemId": 9, "productName": "Sem link", "priceMin": "10"}]}}})

    s = S()
    cli = shopee.Shopee("111", "segredo", session=s)
    ps = cli.buscar('body "bebê"')
    assert len(ps) == 1 and ps[0].id == "SHP123" and ps[0].preco_de == 50.0 and ps[0].loja_oficial
    assert ps[0].link == "https://s.shopee.com.br/abc"  # link da Shopee intacto
    cab = s.headers["Authorization"]
    ts = cab.split("Timestamp=")[1].split(",")[0]
    esperado = hashlib.sha256(f"111{ts}{s.data.decode()}segredo".encode()).hexdigest()
    assert cab.startswith("SHA256 Credential=111, ") and cab.endswith(f"Signature={esperado}")
    assert '\\"bebê\\"' in json.loads(s.data)["query"] or 'bebê' in json.loads(s.data)["query"]


def _produto_shopee(**k):
    from bot.shopee import ProdutoShopee
    base = dict(id="SHP1", titulo="Brinquedo Educativo Montessori Infantil", preco=34.99, preco_de=99.0,
                desconto=0.65, comissao=0.08, vendas=7733, nota=4.9, imagem="https://x/i.jpg",
                link="https://s.shopee.com.br/a", loja="Loja", loja_oficial=True, preco_max=49.9,
                link_produto="https://shopee.com.br/product/1/2")
    base.update(k)
    return ProdutoShopee(**base)


def test_shopee_regras_e_post():
    from bot import shopee_ofertas as so
    assert so.aprovado(_produto_shopee()) is None
    assert so.aprovado(_produto_shopee(nota=4.5)) == "nota baixa"
    assert so.aprovado(_produto_shopee(vendas=300)) == "poucas vendas"
    assert so.aprovado(_produto_shopee(comissao=0.03)) is None  # 3% passa (decisão de 17/11)
    assert so.aprovado(_produto_shopee(comissao=0.02)) == "comissão baixa"
    assert so.aprovado(_produto_shopee(titulo="Mamadeira Anticólica Infantil"))  # NBCAL
    e = est.novo()
    o = so.para_oferta(_produto_shopee(), e, AGORA, "https://s.shopee.com.br/tg", "https://s.shopee.com.br/wa")
    t = mensagens.montar_telegram(o, random.Random(1))
    w = mensagens.montar_whatsapp(o, random.Random(1))
    assert "A partir de <b>R$ 34,99</b>" in t and "De " not in t  # sem o "de" inflado da Shopee
    assert "Ver oferta na Shopee" in t and "s.shopee.com.br/tg" in t
    assert "s.shopee.com.br/wa" in w and "+7 mil vendidos" in w and "⭐ 4,9" in w
    # "de/por" só com queda vista pelo próprio bot
    est.registrar_preco(e, "SHP1", 50.0, AGORA - timedelta(days=5))
    o2 = so.para_oferta(_produto_shopee(preco_max=0), e, AGORA)
    assert o2.preco_de == 50.0 and "De <s>R$ 50,00</s>" in mensagens.montar_telegram(o2, random.Random(1))


def test_shopee_rodar_posta_por_cima(monkeypatch, tmp_path):
    from bot import shopee_ofertas as so
    monkeypatch.setenv("SHOPEE_ATIVO", "1")
    monkeypatch.setenv("WA_FILA", str(tmp_path))

    class Shp:
        def buscar(self, termo, **k):
            return [_produto_shopee(id="SHP1"), _produto_shopee(id="SHP2", titulo="Body Bebê Algodão Kit 3"),
                    _produto_shopee(id="SHP3", titulo="Fralda Descartável Infantil", nota=4.2)]

        def link_curto(self, url, subs):
            return f"https://s.shopee.com.br/{subs[0]}"

    class Tg:
        def __init__(self): self.posts = []
        def enviar_oferta(self, chat, legenda, imagem=None): self.posts.append(legenda)

    class Cfg:
        hora_inicio, hora_fim, repost_dias, intervalo_min, intervalo_max, canal = 8, 22, 3, 0, 0, "@c"

    e, tg = est.novo(), Tg()
    agora = AGORA.replace(hour=20)
    feitas = so.rodar(Cfg, tg, e, agora, rng=random.Random(1), shp=Shp(), log=lambda m: None)
    # SHP2 (body: roupa, categoria em falta no dia) passa na frente pelo rodízio; SHP3: nota baixa
    assert [o.id for o in feitas] == ["SHP2", "SHP1"] and len(tg.posts) == 2
    assert e["contagem_dia"] == {}  # não gasta o limite do Mercado Livre
    assert e["hist_dia"][agora.date().isoformat()]["shopee"] == 2
    import json
    itens = [json.loads(p.read_text()) for p in tmp_path.glob("*.json")]
    assert {i["loja"] for i in itens} == {"shopee"} and all("s.shopee.com.br/whatsapp" in i["texto"] for i in itens)
    assert so.rodar(Cfg, tg, e, agora, rng=random.Random(1), shp=Shp(), log=lambda m: None) == []  # sem repetir


def test_cupom_marcado_como_geral_pelo_admin():
    from types import SimpleNamespace as N
    from bot import comandos, cupom_oferta as co, cupons
    e = est.novo()
    blocos = [
        ("CORREHOJE", "<b>🎟️ CORREHOJE</b> 👉 <b>20% OFF</b>\nCompra mín.: R$79 · Desconto máx.: R$60", None),
        ("SITETODO10", "<b>🎟️ SITETODO10</b> 👉 <b>R$10 OFF</b>\nCompra mín.: R$79", None),
    ]
    cupons.publicar(TGCmd(), cfg_cmd(), e, "t", blocos, AGORA)
    almofada = N(titulo="Almofada de banho", preco=81.01, preco_de=147.9, categoria="higiene", link="x", desconto=.45)
    assert co.melhor_cupom(e, almofada, AGORA)["codigo"] == "SITETODO10"  # sem a marca, o geral fica de fora
    r = comandos.tratar_texto("geral correhoje", None, None, e, cfg_cmd(), AGORA)
    assert "CORREHOJE" in r and e["cupons"]["CORREHOJE"]["geral"]
    cp = co.melhor_cupom(e, almofada, AGORA)
    assert cp["codigo"] == "CORREHOJE" and cp["economia"] == 16.2 and cp["preco"] == 64.81
    barato = N(titulo="Babador", preco=40.0, preco_de=50, categoria="alimentacao", link="x", desconto=.2)
    assert co.melhor_cupom(e, barato, AGORA) is None  # o mínimo de R$79 continua valendo
    assert "Não achei" in comandos.tratar_texto("geral NAOEXISTE", None, None, e, cfg_cmd(), AGORA)
    comandos.tratar_texto("restrito CORREHOJE", None, None, e, cfg_cmd(), AGORA)
    assert co.melhor_cupom(e, almofada, AGORA)["codigo"] == "SITETODO10"


def _pagina_social(pid, preco, promocoes=None, rotulo=None, outro=False):
    import json
    price = {"current_price": {"value": preco}, "previous_price": {"value": preco * 2}}
    if rotulo:
        price["discount_label"] = {"text": rotulo}
    comps = [{"type": "title", "title": {"text": "Produto"}}, {"type": "price", "price": price}]
    if promocoes is not None:
        comps.append({"type": "promotions", "promotions": promocoes})
    card = {"metadata": {"id": "MLB999", "product_id": "MLB777" if outro else pid}, "components": comps}
    return '<html><script>{"polycards":' + json.dumps([card]) + ',"x":1}</script></html>'


def test_cupom_lido_da_pagina_do_anuncio():
    from types import SimpleNamespace as N
    from bot import cupom_oferta as co, mensagens
    preco_cupom = [{"type": "coupon", "text": "{1} com Cupom",
                    "values": [{"key": "1", "type": "price", "price": {"value": 127.08}}]}]
    cp = co.ler_cupom_pagina(_pagina_social("MLB1", 138.13, preco_cupom), "MLB1", 138.13)
    assert cp == {"origem": "pagina", "preco": 127.08, "economia": 11.05, "desconto": ""}
    # card de outro produto: não usa
    assert co.ler_cupom_pagina(_pagina_social("MLB1", 138.13, preco_cupom, outro=True), "MLB1", 138.13) is None
    # só percentual
    cp = co.ler_cupom_pagina(_pagina_social("MLB1", 62.89, [{"type": "coupon", "text": "8% OFF com Cupom"}]),
                             "MLB1", 62.89)
    assert cp["preco"] is None and cp["desconto"] == "8% OFF"
    # preço do card já com cupom (rótulo "44% OFF com Cupom") e menor que o nosso
    cp = co.ler_cupom_pagina(_pagina_social("MLB1", 72.66, rotulo="44% OFF com Cupom"), "MLB1", 80.0)
    assert cp["preco"] == 72.66 and cp["economia"] == 7.34
    # sem cupom / economia irrisória / página sem JSON
    assert co.ler_cupom_pagina(_pagina_social("MLB1", 83.18, None, "51% OFF"), "MLB1", 83.18) is None
    assert co.ler_cupom_pagina(_pagina_social("MLB1", 79.5, rotulo="com Cupom"), "MLB1", 80.0) is None
    assert co.ler_cupom_pagina("<html>bloqueado</html>", "MLB1", 80.0) is None
    # texto do post
    o = N(titulo="Barraca", preco=138.13, preco_de=197.83, desconto=.3, categoria="brinquedo", link="https://meli.la/x",
          cupom={"origem": "pagina", "preco": 127.08, "economia": 11.05, "desconto": ""})
    t = mensagens.montar_telegram(o)
    assert "Com cupom do anúncio: <b>R$ 127,08</b>" in t and "Ative o cupom na página" in t and "elegível" not in t
    o.cupom = {"origem": "pagina", "preco": None, "economia": 0.0, "desconto": "8% OFF"}
    assert "Tem cupom de *8% OFF* no anúncio" in mensagens.montar_whatsapp(o)


def test_bot_nao_abre_link_de_afiliado_para_ler_cupom(monkeypatch):
    """Decisão do Leonardo (16/11): o bot nunca abre o meli.la dele. Sem CUPOM_DA_PAGINA=1, vale só o cupom do canal."""
    from types import SimpleNamespace as N
    from bot import cupom_oferta as co, cupons

    class NaoAbre:
        def get(self, *a, **k):
            raise AssertionError("o bot abriu o link de afiliado")

    monkeypatch.delenv("CUPOM_DA_PAGINA", raising=False)
    e = est.novo()
    o = N(id="MLB1", titulo="Barraca", preco=138.13, categoria="brinquedo", link="https://meli.la/x")
    assert co.cupom_da_pagina(o, NaoAbre()) is None
    assert co.escolher_cupom(e, o, AGORA, NaoAbre()) is None
    cupons.publicar(TGCmd(), cfg_cmd(), e, "t",
                    [("SITETODO10", "<b>🎟️ SITETODO10</b> 👉 <b>R$10 OFF</b>\nCompra mín.: R$79", None)], AGORA)
    assert co.escolher_cupom(e, o, AGORA, NaoAbre())["codigo"] == "SITETODO10"


def test_escolhe_entre_cupom_do_anuncio_e_do_canal(monkeypatch):
    from types import SimpleNamespace as N
    from bot import cupom_oferta as co, cupons

    monkeypatch.setenv("CUPOM_DA_PAGINA", "1")  # só para testar a leitura; em produção fica desligado

    class Sessao:
        def __init__(self, texto):
            self.texto = texto

        def get(self, *a, **k):
            return N(text=self.texto)

    e = est.novo()
    cupons.publicar(TGCmd(), cfg_cmd(), e, "t",
                    [("SITETODO10", "<b>🎟️ SITETODO10</b> 👉 <b>R$10 OFF</b>\nCompra mín.: R$79", None)], AGORA)
    o = N(id="MLB1", titulo="Barraca", preco=138.13, categoria="brinquedo", link="https://meli.la/x")
    pag = _pagina_social("MLB1", 138.13, [{"type": "coupon", "text": "{1} com Cupom",
                                           "values": [{"type": "price", "price": {"value": 120.0}}]}])
    assert co.escolher_cupom(e, o, AGORA, Sessao(pag))["origem"] == "pagina"  # 18,13 > 10
    pag = _pagina_social("MLB1", 138.13, [{"type": "coupon", "text": "{1} com Cupom",
                                           "values": [{"type": "price", "price": {"value": 134.0}}]}])
    assert co.escolher_cupom(e, o, AGORA, Sessao(pag))["codigo"] == "SITETODO10"  # canal economiza mais
    assert co.escolher_cupom(e, o, AGORA, Sessao("<html></html>"))["codigo"] == "SITETODO10"
    o.link = "https://produto.mercadolivre.com.br/x?matt_word=y"  # link direto: nem abre a página
    assert co.escolher_cupom(e, o, AGORA, Sessao(pag))["codigo"] == "SITETODO10"


def test_bone_adulto_bloqueado():
    from bot.filtros import fora_da_faixa, motivo_bloqueio
    assert motivo_bloqueio("Boné New Era 9FORTY Aba Curva Yankees")
    assert fora_da_faixa("Boné Aba Reta Juvenil Snapback", "roupa")
    assert fora_da_faixa("Boné Infantil Dinossauro Ajustável", "roupa") is None
    assert fora_da_faixa("Boneca Bebê Reborn Menina", "brinquedo") is None


def test_mesmo_produto_outro_anuncio_nao_repete():
    from datetime import datetime, timedelta, timezone
    from bot import estado as est
    from bot.ofertas import parecido
    fuso = timezone(timedelta(hours=-3))
    agora = datetime(2026, 11, 11, 15, 0, tzinfo=fuso)
    e = {"postados": {"MLB1": {"quando": (agora - timedelta(days=1)).isoformat(),
                               "titulo": "Kit 3 Mantas Cobertor Microfibra Infantil Bebê Estampado", "preco": 40.0}},
         "shopee": {"titulos": {"SHP9": {"quando": (agora - timedelta(days=2)).isoformat(),
                                         "titulo": "Babá Eletrônica Baby Monitor Vb603 Visão Noturna"}}}}
    assert est.repetido(e, "Kit 3 Mantas Cobertor Microfibra Infantil Bebê Estampa Azul", agora)
    assert est.repetido(e, "Baba Eletronica Baby Monitor Vb603 Visao Noturna Dual Audio", agora)
    assert not est.repetido(e, "Mochila Escolar Infantil Dinossauro", agora)
    # outro anúncio do mesmo produto só sai antes do prazo se estiver 5% abaixo do menor preço já postado (17/11)
    assert est.repetido(e, "Kit 3 Mantas Cobertor Microfibra Infantil Bebê", agora, preco=39.0)
    assert not est.repetido(e, "Kit 3 Mantas Cobertor Microfibra Infantil Bebê", agora, preco=37.0)
    # depois de 3 dias pode voltar
    assert not est.repetido(e, "Kit 3 Mantas Cobertor Microfibra Infantil Bebê", agora + timedelta(days=3))
    assert not parecido("Patinete Infantil 3 Rodas Led", "Boneca Reborn Realista")


def test_preco_tipico_usa_mediana_e_ignora_pico():
    e = est.novo()
    for dias, preco in [(20, 100.0), (6, 140.0), (4, 100.0)]:  # pico de 2 dias antes da "promoção"
        est.registrar_preco(e, "MLB9", preco, AGORA - timedelta(days=dias))
    tipico, dias = est.preco_tipico(e, "MLB9", AGORA)
    assert tipico == 100.0 and dias == 20
    assert est.preco_tipico(e, "MLB0", AGORA) == (None, 0)


def test_queda_real_pesa_na_pontuacao():
    from bot.ofertas import pontuacao
    e = est.novo()
    est.registrar_preco(e, "MLB1", 70.0, AGORA - timedelta(days=10))  # sempre 70: "-30%" é de fachada
    fachada = avaliar(prod(), info(70, 100), e, AGORA)
    assert round(fachada.queda_real, 2) == 0 and fachada.dias_hist == 10
    e2 = est.novo()
    est.registrar_preco(e2, "MLB1", 100.0, AGORA - timedelta(days=10))  # era 100 de verdade
    real = avaliar(prod(), info(70, 100), e2, AGORA)
    assert pontuacao(real) > pontuacao(fachada) * 2
    e3 = est.novo()
    est.registrar_preco(e3, "MLB1", 70.0, AGORA - timedelta(days=2))  # pouco histórico: não mexe
    novo = avaliar(prod(), info(70, 100), e3, AGORA)
    assert pontuacao(novo) == pytest.approx(pontuacao(avaliar(prod(), info(70, 100), est.novo(), AGORA)))


def test_quem_sai_dos_mais_vendidos_continua_acompanhado():
    from bot.main import acompanhar_quem_saiu
    e = est.novo()
    e["descobertos"] = {"MLB1": {"tipo": "catalogo", "categoria": "brinquedo", "pos": 2},
                        "MLB2": {"tipo": "catalogo", "categoria": "roupa", "pos": 1, "regra": "infantil"}}
    acompanhar_quem_saiu(e, {"MLB1": {"tipo": "catalogo", "categoria": "brinquedo", "pos": 0}}, AGORA)
    assert list(e["acompanhados"]) == ["MLB2"] and e["acompanhados"]["MLB2"]["regra"] == "infantil"
    # depois de 30 dias para de acompanhar; se voltar aos mais vendidos, sai da lista de acompanhados
    acompanhar_quem_saiu(e, {"MLB2": {}}, AGORA)
    assert "MLB2" not in e["acompanhados"]


def test_shopee_acompanha_e_traz_queda_real():
    from bot import shopee_ofertas as so
    e = est.novo()
    so._marcar_acompanhado(e, _produto_shopee(id="SHP7"), AGORA - timedelta(days=12))
    est.registrar_preco(e, "SHP7", 50.0, AGORA - timedelta(days=12))

    class Shp:
        def item(self, iid):
            assert iid == "7"
            return _produto_shopee(id="SHP7", preco=40.0)

    caiu = so.acompanhar(Shp(), e, AGORA, log=lambda m: None)
    assert [p.id for p in caiu] == ["SHP7"]
    assert e["precos"]["SHP7"]["historico"][-1][1] == 40.0
    assert e["shopee"]["acompanhados"]["SHP7"]["visto"].startswith(AGORA.date().isoformat())


def test_cupom_sem_data_vale_ate_o_fim_do_dia_seguinte():
    from datetime import timedelta
    from bot import cupons
    e = est.novo()
    tg = TGCmd()
    cupons.publicar(tg, cfg_cmd(), e, "t", [("SEMDATA10", "<b>🎟️ SEMDATA10</b> 👉 10% OFF", None)], AGORA)
    fim = (AGORA + timedelta(days=1)).replace(hour=23, minute=59, second=0, microsecond=0)
    assert e["cupons"]["SEMDATA10"]["validade"] == fim.isoformat(timespec="minutes")
    # cupom antigo, gravado sem validade: ganha o prazo pela data do post e encerra depois dele
    e["cupons"]["SEMDATA10"]["validade"] = None
    cupons.verificar(tg, cfg_cmd(), e, fim - timedelta(minutes=5))
    assert e["cupons"]["SEMDATA10"]["status"] == "ativo"
    cupons.verificar(tg, cfg_cmd(), e, fim + timedelta(minutes=1))
    assert e["cupons"]["SEMDATA10"]["status"] == "encerrado"


def test_foto_de_capa_evita_as_ja_usadas(tmp_path, monkeypatch):
    import random
    from bot import arte
    monkeypatch.setattr(arte, "USADAS", tmp_path / "usadas.json")
    fotos = sorted((arte.CAPAS / "passeio").glob("*.jpg"))
    for f in fotos[:-1]:
        arte.registrar_capa(f"passeio/{f.name}", "2026-01-01")
    for _ in range(5):
        assert arte.foto_de_capa(["passeio"], random.Random()).nome == f"passeio/{fotos[-1].name}"
    arte.registrar_capa(f"passeio/{fotos[-1].name}", "2026-02-01")
    assert arte.foto_de_capa(["passeio"]).nome == f"passeio/{fotos[0].name}"  # todas usadas: a mais antiga


def test_capas_novas_desenham():
    from PIL import Image
    from bot import tiktok
    foto = Image.new("RGB", (1200, 1600), (230, 220, 210))
    for estilo in ("faixas", "grandes", "classico"):
        img = tiktok.capa(foto, "Eles crescem\nrápido demais", "roupinhas de 0 a 6 meses", estilo=estilo, destaque=["rápido"])
        assert img.size == (1080, 1350)


def test_titulo_da_capa_prefere_duas_linhas():
    from PIL import Image, ImageDraw
    from bot import tiktok
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for tamanhos, larg in (((88, 84, 78, 72, 66, 60), 900), ((122, 112, 104, 96, 88, 80, 74), 936)):
        _, _, linhas = tiktok._linhas_caps(d, "O segredo daquele cheirinho de bebê", tamanhos, larg, max_linhas=4)
        assert len(linhas) == 2


def test_titulo_curto_na_previa_do_whatsapp():
    from bot.whatsapp import titulo_previa
    t = titulo_previa("Bicicleta Infantil Aro 12 Freio Tambor 1 Marcha Cestinha Nathor C/ Rodinha Menina de 90cm a 1m")
    assert t == "Bicicleta Infantil Aro 12 Freio Tambor 1 Marcha"
    assert len(titulo_previa("Capa Colchão Impermeável Antialérgica Protetor Material Hospitalar Segura Xixi")) <= 48
    assert not titulo_previa("Kit Brinquedos Educativos Montessori Para Bebês de 1 Ano com Caixa").endswith(" de")
    assert titulo_previa("Banheira Dobrável") == "Banheira Dobrável"


def test_whatsapp_oferta_com_previa_do_link(tmp_path, monkeypatch):
    import json
    from bot import whatsapp
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    from bot import ofertas
    o = ofertas.Oferta(id="MLB1", titulo="Banheira Dobrável", preco=99.9, preco_de=None, desconto=0,
                       abaixo_do_habitual=None, menor_preco_historico=False, link="https://meli.la/abc",
                       imagem="https://img/x.jpg", categoria="higiene")
    assert whatsapp.enfileirar_oferta(o, "*Oferta*\n👉 https://meli.la/abc\n_#publi_", AGORA)
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["preview"]["link"] == "https://meli.la/abc" and item["preview"]["imagem"] == "https://img/x.jpg"
    assert item["preview"]["titulo"] == "Banheira Dobrável"
    assert item["imagem"] == "https://img/x.jpg"  # reserva, se a prévia falhar


def test_tipo_do_dia_vale_para_ml_e_shopee():
    from bot.ofertas import tipo_produto, tipos_do_dia
    assert tipo_produto("Maleta 48 Carrinhos + Tapete Pista 40x60") == tipo_produto(
        "Kit 48 Carrinhos Miniatura Nanotoyzzz Metal Fricção 1:64") == "carrinho de brinquedo"
    assert tipo_produto("Kit 3 Brinquedo Sensorial Ventosa") == "sensorial"
    e = est.novo()
    e["shopee"] = {"titulos": {"SHP1": {"titulo": "Kit 48 Carrinhos Miniatura Metal", "quando": AGORA.isoformat()}}}
    assert "carrinho de brinquedo" in tipos_do_dia(e, AGORA)
    assert "carrinho de brinquedo" not in tipos_do_dia(e, AGORA + timedelta(days=1))


def test_sutia_bloqueado():
    assert motivo_bloqueio("Kits Sutiãs Infantil Juvenil Algodão Cotton Liso")
    assert motivo_bloqueio("Sutiã Infantil Top Menina")
    assert motivo_bloqueio("Body Bebê Algodão Kit 3") is None


def test_baby_doll_adulto_bloqueado():
    from bot.filtros import fora_da_faixa
    for t in ["Baby Doll Short Doll Americano Gola V Liso Pijama Feminino",
              "Kit 4 Conjuntos Femininos Baby Doll Pijama Short Doll Estampado Sem Bojo",
              "Camiseta Baby Look Feminina Lisa", "Pijama Plus Size Feminino"]:
        assert fora_da_faixa(t, "", "infantil"), t
    for t in ["Pijama Infantil Bebê Menina Manga Curta com Estampas Fofas",
              "Baby Doll Infantil Menina Estampado", "Kit 2 Pijamas Manga Longa Bebê Menino"]:
        assert fora_da_faixa(t, "", "infantil") is None, t


def test_instagram_nao_vaza_token():
    from bot.instagram import Instagram, InstagramErro

    class Resp:
        status_code = 400
        headers = {"content-type": "application/json"}
        text = ""

        def json(self):
            return {"error": {"message": "token SEGREDO123 inválido", "code": 190}}

    class Sessao:
        def get(self, *a, **k):
            return Resp()

    ig = Instagram("SEGREDO123", "42", session=Sessao())
    try:
        ig.conta()
    except InstagramErro as e:
        assert "SEGREDO123" not in str(e) and "190" in str(e)
    else:
        raise AssertionError("deveria falhar")


def test_instagram_publica_carrossel():
    from bot.instagram import Instagram

    class R:
        def __init__(self, j): self.j, self.status_code, self.headers, self.text = j, 200, {"content-type": "application/json"}, ""
        def json(self): return self.j

    class S:
        def __init__(self): self.posts, self.n = [], 0
        def post(self, url, data, timeout):
            self.posts.append((url.rsplit("/", 1)[-1], {k: v for k, v in data.items() if k != "access_token"}))
            self.n += 1
            return R({"id": f"id{self.n}"})
        def get(self, url, params, timeout):
            return R({"status_code": "FINISHED", "permalink": "https://instagram.com/p/x"})

    s = S()
    mid, link = Instagram("tok", "123", session=s).publicar_carrossel(["https://a/1.jpg", "https://a/2.jpg"], "Legenda",
                                                                     dormir=lambda x: None)
    assert link == "https://instagram.com/p/x" and mid == "id4"
    assert s.posts[0] == ("media", {"image_url": "https://a/1.jpg", "is_carousel_item": "true"})
    assert s.posts[2] == ("media", {"media_type": "CAROUSEL", "children": "id1,id2", "caption": "Legenda"})
    assert s.posts[3] == ("media_publish", {"creation_id": "id3"})


class _IGFalso:
    """Imita a API do Instagram: 'saves' e 'ig_reels_avg_watch_time' falham sempre."""
    user_id = "42"

    def __init__(self):
        self.chamadas = []

    def _get(self, caminho, **params):
        from bot.instagram import InstagramErro
        self.chamadas.append((caminho, params))
        if caminho.endswith("/insights"):
            nomes = params["metric"].split(",")
            if "saves" in nomes or "ig_reels_avg_watch_time" in nomes:
                raise InstagramErro("HTTP 400: métrica inválida (código 100)")
            if params.get("breakdown"):
                return {"data": [{"name": n, "total_value": {"value": 5, "breakdowns": [
                    {"results": [{"dimension_values": ["FOLLOWER"], "value": 4},
                                 {"dimension_values": ["NON_FOLLOWER"], "value": 1}]}]}} for n in nomes]}
            if caminho.startswith("42/"):
                return {"data": [{"name": n, "total_value": {"value": 10}} for n in nomes]}
            return {"data": [{"name": n, "values": [{"value": 7}]} for n in nomes]}
        if caminho == "42/stories":
            return {"data": []}
        if caminho == "42/media":
            return {"data": [
                {"id": "p1", "media_product_type": "FEED", "media_type": "CAROUSEL_ALBUM",
                 "timestamp": "2026-11-12T15:00:00+0000", "caption": "Kit enxoval\ncom 10 peças", "permalink": "x"},
                {"id": "p2", "media_product_type": "REELS", "media_type": "VIDEO",
                 "timestamp": "2026-11-10T15:00:00+0000", "permalink": "y"},
                {"id": "velho", "media_product_type": "FEED", "timestamp": "2026-09-01T15:00:00+0000"},
            ], "paging": {}}
        if caminho == "42":
            return {"username": "chocalhodeofertas", "followers_count": 9, "follows_count": 3, "media_count": 9}
        raise AssertionError(caminho)

    metricas = None  # preenchido abaixo com o método real


def _ig_falso():
    from bot.instagram import Instagram
    ig = _IGFalso()
    ig.metricas = Instagram.metricas.__get__(ig)
    ig.posts_desde = Instagram.posts_desde.__get__(ig)
    ig.stories = Instagram.stories.__get__(ig)
    ig.conta = Instagram.conta.__get__(ig)
    ig.CAMPOS_MIDIA = Instagram.CAMPOS_MIDIA
    return ig


def test_insights_ig_coleta_dia_e_registra_ausentes(tmp_path):
    from datetime import datetime
    from bot import insights_ig
    agora = datetime(2026, 11, 13, 8, 5, tzinfo=insights_ig.FUSO)
    assert insights_ig.rodar(ig=_ig_falso(), agora=agora, pasta=tmp_path) == 0
    dados = json.loads((tmp_path / "2026-11-12.json").read_text())
    assert dados["dia"] == "2026-11-12" and dados["conta"]["seguidores"] == 9
    assert dados["conta_no_dia"]["metricas"]["reach"] == 10
    assert "saves" in dados["conta_no_dia"]["ausentes"]  # falhou e ficou registrado
    assert dados["conta_no_dia"]["metricas"]["follows_and_unfollows"]["FOLLOWER"] == 4
    assert [p["id"] for p in dados["posts"]] == ["p1", "p2"]  # o de setembro fica de fora
    assert dados["posts"][0]["legenda"] == "Kit enxoval com 10 peças"
    assert dados["posts"][1]["formato"] == "REELS" and "ig_reels_avg_watch_time" in dados["posts"][1]["ausentes"]
    assert dados["posts"][1]["metricas"]["reach"] == 7
    assert dados["conta_no_dia"]["janela"]["inicio"].startswith("2026-11-12T00:00:00-03:00")


def test_insights_ig_nao_coleta_o_mesmo_dia_duas_vezes(tmp_path):
    from datetime import datetime
    from bot import insights_ig
    agora = datetime(2026, 11, 13, 8, 5, tzinfo=insights_ig.FUSO)
    ig = _ig_falso()
    insights_ig.rodar(ig=ig, agora=agora, pasta=tmp_path)
    n = len(ig.chamadas)
    insights_ig.rodar(ig=ig, agora=agora, pasta=tmp_path)
    assert len(ig.chamadas) == n + 1  # só a checagem de stories


class _TGFalso:
    def __init__(self):
        self.textos, self.edicoes, self.toques = [], [], []

    def enviar_texto(self, chat, texto, html=False, botoes=None, responder_a=None, acoes=None):
        self.textos.append((texto, acoes))
        return {"message_id": len(self.textos)}

    def editar_texto(self, chat, mid, texto, html=True):
        self.edicoes.append((mid, texto))

    def responder_toque(self, cid, texto=None):
        self.toques.append(texto)


class _PubIG:
    def __init__(self):
        self.publicados = []

    def publicar_carrossel(self, urls, legenda):
        self.publicados.append(("carrossel", urls, legenda))
        return "m1", "https://instagram.com/p/x"

    def publicar_imagem(self, url, legenda):
        self.publicados.append(("post", [url], legenda))
        return "m2", "https://instagram.com/p/y"


class _Head:
    def head(self, *a, **k):
        return type("R", (), {"status_code": 200})()


def _png_teste():
    from PIL import Image
    import io as _io
    b = _io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(b, "PNG")
    return b.getvalue()


def _toque(pid, acao, chat="99"):
    return {"id": "c1", "data": f"ig:{acao}:{pid}", "message": {"chat": {"id": int(chat)}}}


@pytest.fixture
def ig_ligado(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_TOKEN", "t")
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1")


def _oferta_pub(id_="MLB1", preco=50.0):
    from types import SimpleNamespace
    return SimpleNamespace(id=id_, titulo="Kit body bebê 5 peças", preco=preco)


def test_instagram_pub_aprovado_publica_no_horario(tmp_path, ig_ligado):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from bot import instagram_pub as pub
    fuso = ZoneInfo("America/Sao_Paulo")
    tg, ig, estado = _TGFalso(), _PubIG(), {"vitrine": {"itens": [{"id": "MLB1", "preco": 49.9}]}}
    agora = datetime(2026, 11, 13, 10, 0, tzinfo=fuso)
    pid = pub.oferecer(tg, "99", estado, agora, "carrossel", [_png_teste(), _png_teste()], "legenda", [_oferta_pub()], "18h", pasta=tmp_path)
    assert (tmp_path / pid / "01.jpg").exists() and tg.textos[-1][1][0][1] == f"ig:ok:{pid}"
    assert "às 18h" in tg.textos[-1][0]
    # sem aprovar, nada sai
    pub.publicar_pendentes(tg, "99", estado, agora.replace(hour=19), ig=ig, session=_Head(), pasta=tmp_path)
    assert not ig.publicados
    pub.tratar_toque(tg, "99", estado, _toque(pid, "ok"), agora)
    assert estado["ig_fila"][pid]["status"] == "aprovado"
    pub.publicar_pendentes(tg, "99", estado, agora.replace(hour=17), ig=ig, session=_Head(), pasta=tmp_path)
    assert not ig.publicados  # ainda não é a hora
    pub.publicar_pendentes(tg, "99", estado, agora.replace(hour=18, minute=10), ig=ig, session=_Head(), pasta=tmp_path)
    assert ig.publicados[0][0] == "carrossel" and ig.publicados[0][1][0].endswith(f"/ig-tmp/{pid}/01.jpg")
    assert estado["ig_fila"][pid]["status"] == "publicado"
    assert "Publicado no Instagram" in tg.edicoes[-1][1]


def test_instagram_pub_barra_preco_que_subiu(tmp_path, ig_ligado):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from bot import instagram_pub as pub
    fuso = ZoneInfo("America/Sao_Paulo")
    tg, ig = _TGFalso(), _PubIG()
    estado = {"vitrine": {"itens": [{"id": "MLB1", "preco": 59.9}]}}
    agora = datetime(2026, 11, 13, 10, 0, tzinfo=fuso)
    pid = pub.oferecer(tg, "99", estado, agora, "post", [_png_teste()], "leg", [_oferta_pub()], "20h30", pasta=tmp_path)
    pub.tratar_toque(tg, "99", estado, _toque(pid, "ok"), agora)
    pub.publicar_pendentes(tg, "99", estado, agora.replace(hour=20, minute=40), ig=ig, session=_Head(), pasta=tmp_path)
    assert not ig.publicados and estado["ig_fila"][pid]["status"] == "barrado"
    assert "subiu" in tg.textos[-1][0]


def test_instagram_pub_recusa_toque_alheio_e_expira(tmp_path, ig_ligado):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from bot import instagram_pub as pub
    fuso = ZoneInfo("America/Sao_Paulo")
    tg, ig, estado = _TGFalso(), _PubIG(), {}
    agora = datetime(2026, 11, 13, 10, 0, tzinfo=fuso)
    a = pub.oferecer(tg, "99", estado, agora, "post", [_png_teste()], "x", [_oferta_pub()], pasta=tmp_path)
    b = pub.oferecer(tg, "99", estado, agora, "post", [_png_teste()], "y", [_oferta_pub("MLB2")], pasta=tmp_path)
    pub.tratar_toque(tg, "99", estado, _toque(a, "ok", chat="12345"), agora)  # outra conversa
    assert estado["ig_fila"][a]["status"] == "pendente"
    pub.tratar_toque(tg, "99", estado, _toque(b, "nao"), agora)
    assert estado["ig_fila"][b]["status"] == "recusado"
    amanha = agora + timedelta(days=1)
    pub.publicar_pendentes(tg, "99", estado, amanha, ig=ig, session=_Head(), pasta=tmp_path)
    assert estado["ig_fila"][a]["status"] == "expirado" and not ig.publicados
    pub.publicar_pendentes(tg, "99", estado, agora + timedelta(days=3), ig=ig, session=_Head(), pasta=tmp_path)
    assert not (tmp_path / a).exists() and not (tmp_path / b).exists()


def test_instagram_pub_sem_token_nao_oferece(tmp_path, monkeypatch):
    from datetime import datetime
    from bot import instagram_pub as pub
    monkeypatch.delenv("INSTAGRAM_TOKEN", raising=False)
    estado = {}
    assert pub.oferecer(_TGFalso(), "99", estado, datetime(2026, 11, 13), "post", [_png_teste()], "x",
                        [_oferta_pub()], pasta=tmp_path) is None
    assert not estado


def test_tipos_novos_vao_na_frente():
    from types import SimpleNamespace as NS
    from bot.ofertas import priorizar_tipos_novos, tipo_produto
    assert tipo_produto("Totoka Plus Carrinho De Passeio Infantil") == "carrinho de bebe"
    assert tipo_produto("Sugador Aspirador Nasal Elétrico Infantil") == tipo_produto("Kit Aspirador Nasal Manual Buba")
    assert tipo_produto("Mosquiteiro Para Carrinho Bebê Conforto") == "mosquiteiro"
    e = est.novo()
    est.registrar_post(e, "MLB1", 50.0, AGORA - timedelta(hours=30), "Kit 4 Travas de Segurança Para Gaveta", 0.3)
    ofs = [NS(titulo="Kit 3 Travas De Geladeira E Gavetas Segurança"), NS(titulo="Xilofone Para Bebês Fisher-price")]
    assert [o.titulo[:3] for o in priorizar_tipos_novos(ofs, e, AGORA)] == ["Xil", "Kit"]
    # depois de 2 dias o tipo volta a concorrer normalmente
    assert priorizar_tipos_novos(ofs, e, AGORA + timedelta(days=2))[0].titulo.startswith("Kit")


def test_espelho_classifica_links():
    from bot import espelho
    assert espelho.classificar("https://www.mercadolivre.com.br/p/MLB19876543?matt_tool=1") == ("ml", "catalogo", "MLB19876543")
    assert espelho.classificar("https://produto.mercadolivre.com.br/MLB-4123456789-body-bebe") == ("ml", "item", "MLB4123456789")
    assert espelho.classificar("https://shopee.com.br/Body-Bebe-i.123456.22334455667") == ("shopee", "22334455667")
    assert espelho.classificar("https://shopee.com.br/opaanlp/1648150131/58252119510") == ("shopee", "58252119510")
    assert espelho.classificar("https://shopee.com.br/product/1648150131/58252119510?x=1") == ("shopee", "58252119510")
    assert espelho.classificar("https://www.amazon.com.br/dp/B0ABC") is None
    msg = "🔥 BAIXOU!\n\nKit 3 Bodies Bebê Manga Longa Algodão\n\nDe: R$ 89\nPor: R$ 49\n🛒 https://meli.la/abc"
    assert espelho.titulo_da_mensagem(msg) == "Kit 3 Bodies Bebê Manga Longa Algodão"


def test_espelho_coleta_e_vira_candidato(monkeypatch):
    from bot import espelho
    monkeypatch.setenv("FONTES_OFERTAS_TG", "@promosbaby, Canal Teste")
    e = est.novo()
    lidos = []

    def ler(lista):
        lidos.append(lista)
        return [[(10, "Body bebê https://meli.la/x1"), (11, "Fralda https://s.shopee.com.br/abc")],
                RuntimeError("não entrou")]

    destinos = {"https://meli.la/x1": "https://www.mercadolivre.com.br/p/MLB555?wid=",
                "https://s.shopee.com.br/abc": "https://shopee.com.br/Fralda-i.123456.777777"}
    n = espelho.coletar(None, e, AGORA, log=lambda m: None, ler=ler, expandir_url=lambda u, s=None: destinos[u],
                        ler_pagina_url=lambda u, s=None: (destinos[u], None))
    assert n == 2 and lidos[0] == [("@promosbaby", None), ("Canal Teste", None)]
    assert e["espelho"]["fontes"]["@promosbaby"] == 11
    assert espelho.candidatos_ml(e, AGORA)["MLB555"]["regra"] == "infantil"
    assert espelho.ids_shopee(e, AGORA) == ["SHP777777"]
    assert espelho.eh_do_espelho(e, "MLB555")
    # link repetido não conta de novo; depois de 48 h o candidato expira
    assert espelho.coletar(None, e, AGORA, log=lambda m: None, ler=lambda l: [[(12, "https://meli.la/x1")], []],
                           expandir_url=lambda u, s=None: destinos[u],
                           ler_pagina_url=lambda u, s=None: (destinos[u], None)) == 0
    assert espelho.candidatos_ml(e, AGORA + timedelta(hours=49)) == {}


def test_espelho_shopee_confere_pela_api():
    from bot import espelho, shopee_ofertas as so
    e = est.novo()
    espelho._estado(e)["shopee"] = {"SHP7": {"ate": (AGORA + timedelta(hours=5)).isoformat()},
                                    "SHP8": {"ate": (AGORA + timedelta(hours=5)).isoformat()}}

    class Shp:
        def item(self, iid):
            return _produto_shopee(id="SHP" + iid, titulo="Body Bebê Algodão" if iid == "7" else "Jaqueta de couro feminina")

    achados = so.do_espelho(Shp(), e, AGORA, log=lambda m: None)
    assert [p.id for p in achados] == ["SHP7"]
    assert e["espelho"]["shopee"]["SHP8"]["fora"]


def test_espelho_shopee_nao_trava_nos_mais_antigos():
    """01/12: os 15 primeiros (recusados/postados) ocupavam as vagas e o resto nunca era conferido."""
    from bot import espelho, shopee_ofertas as so
    e = est.novo()
    ate = (AGORA + timedelta(hours=5)).isoformat()
    reg = {f"SHP{i}": {"ate": ate, "fora": "poucas vendas"} for i in range(1, 16)}
    reg.update({f"SHP{i}": {"ate": ate} for i in range(16, 21)})
    espelho._estado(e)["shopee"] = reg
    so._estado(e)["postados"]["SHP16"] = AGORA.isoformat()
    vistos = []

    class Shp:
        def item(self, iid):
            vistos.append(iid)
            return _produto_shopee(id="SHP" + iid, titulo="Body Bebê Algodão")

    achados = so.do_espelho(Shp(), e, AGORA, log=lambda m: None)
    assert sorted(p.id for p in achados) == ["SHP17", "SHP18", "SHP19", "SHP20"]
    assert sorted(vistos) == ["17", "18", "19", "20"]  # recusados e já postados não gastam consulta


def test_espelho_link_sem_produto_usa_o_nome(monkeypatch):
    from bot import espelho
    e = est.novo()
    monkeypatch.setenv("FONTES_OFERTAS_TG", "@canal")

    class ML:
        def buscar_produtos(self, termo, limite=10):
            return [("MLB321", "Kit 3 Bodies Bebê Manga Longa Algodão Branco")]

    msg_ml = "Kit 3 Bodies Bebê Manga Longa Algodão\nPor R$ 49\nhttps://meli.la/abc"
    msg_shp = "Banheira Dobrável Infantil Com Termômetro\nR$ 89\nhttps://s.shopee.com.br/xyz"
    destinos = {"https://meli.la/abc": "https://www.mercadolivre.com.br/social/fulano?matt_word=x",
                "https://s.shopee.com.br/xyz": "https://s.shopee.com.br/xyz"}
    n = espelho.coletar(ML(), e, AGORA, log=lambda m: None, ler=lambda l: [[(1, msg_ml), (2, msg_shp)]],
                        expandir_url=lambda u, s=None: destinos[u], ler_pagina_url=lambda u, s=None: (destinos[u], None))
    assert n == 2
    assert "MLB321" in espelho.candidatos_ml(e, AGORA)
    assert list(espelho.titulos_shopee(e, AGORA)) == ["Banheira Dobrável Infantil Com Termômetro"]


def test_espelho_ignora_chamada_em_caixa_alta():
    from bot import espelho
    from bot.filtros import fora_da_faixa
    assert espelho.titulo_da_mensagem("CORRE QUE A SHOPEE TÁ COM DESCONTO\nBanheira Dobrável Infantil 35L") == "Banheira Dobrável Infantil 35L"
    assert fora_da_faixa("Hipoglós Creme Preventivo de Assaduras, 120g", "outros", "infantil") is None
    assert fora_da_faixa("Kit Com 5 Carrinhos Sortidos Hot Wheels Coloridos Mattel", "outros", "infantil") is None


def test_preco_por_unidade_so_quando_esta_claro():
    f = mensagens.preco_por_unidade
    assert f("Fralda Pampers Confort Sec XG 104 Unidades", 93.60) == (pytest.approx(0.90), "por fralda")
    assert f("Fralda Babysec 2 pacotes de 52 unidades", 110)[0] == pytest.approx(110 / 104)
    assert f("Lenços Umedecidos Huggies 384 unidades", 38.40) == (pytest.approx(10.0), "a cada 100 lenços")
    # na dúvida, não mostra nada
    assert f("Kit 3 Pacotes Fralda Pom Pom G 48 unidades", 120) is None      # 48 no total ou em cada pacote?
    assert f("Kit 10 Fraldas De Pano Cremer Luxo Bordada", 60) is None       # fralda de pano
    assert f("Bolsa Porta Fraldas com 3 unidades", 50) is None
    assert f("Fralda Pampers P 36 unidades + Lenços umedecidos 48 unidades", 50) is None
    assert f("Fralda Premium XG 104 Unidades", 2000) is None                 # preço por fralda absurdo
    assert f("Carrinho de Bebê Travel System", 900) is None


def test_preco_por_unidade_aparece_na_mensagem():
    from bot import ofertas
    o = ofertas.Oferta(id="MLB1", titulo="Fralda Pampers Confort Sec XG 104 Unidades", preco=93.60, preco_de=120.0,
                       desconto=0.22, abaixo_do_habitual=None, menor_preco_historico=False,
                       link="https://meli.la/x", imagem=None, categoria="fralda")
    assert "🧮 Sai a *R$ 0,90* por fralda" in mensagens.montar_whatsapp(o, random.Random(1))
    assert "🧮 Sai a <b>R$ 0,90</b> por fralda" in mensagens.montar_telegram(o, random.Random(1))
    o.titulo = "Banheira Dobrável Infantil"
    assert "🧮" not in mensagens.montar_whatsapp(o, random.Random(1))


def test_comando_bloquear_e_desbloquear():
    from bot import comandos, filtros
    e = est.novo()
    e["postados"]["MLB7"] = {"quando": AGORA.isoformat(), "preco": 30.0, "titulo": "Baby Doll Short Doll Feminino"}
    try:
        r = comandos.tratar_texto("bloquear Baby Doll", None, None, e, cfg_cmd(), AGORA)
        assert e["bloqueados"] == ["baby doll"] and "1 teriam sido barrados" in r
        assert motivo_bloqueio("Kit Baby-Doll Feminino Estampado") == "bloqueado por você: baby doll"
        assert motivo_bloqueio("Body Bebê Algodão") is None
        assert "já estava" in comandos.tratar_texto("bloquear baby doll", None, None, e, cfg_cmd(), AGORA)
        assert "baby doll" in comandos.tratar_texto("bloqueados", None, None, e, cfg_cmd(), AGORA)
        assert "3 letras" in comandos.tratar_texto("bloquear ab", None, None, e, cfg_cmd(), AGORA)
        assert "liberada" in comandos.tratar_texto("desbloquear BABY DOLL", None, None, e, cfg_cmd(), AGORA)
        assert e["bloqueados"] == [] and motivo_bloqueio("Kit Baby Doll Feminino") is None
    finally:
        filtros.definir_bloqueios([])


def test_comando_fila_do_whatsapp(tmp_path, monkeypatch):
    from bot import comandos, whatsapp
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    assert "vazia" in comandos.tratar_texto("fila", None, None, est.novo(), cfg_cmd(), AGORA)
    for nome, loja in (("Banheira Dobrável Infantil", "ml"), ("Kit Body Bebê", "shopee"), ("Mochila Escolar", "ml")):
        whatsapp.enfileirar(f"*🪇 Chacoalhou o preço!*\n\n🛁 {nome}\n\nPor *R$ 50,00*\n\n👉 https://meli.la/x", None, AGORA, loja)
    r = comandos.tratar_texto("fila", None, None, est.novo(), cfg_cmd(), AGORA)
    assert "1. [ML] 🛁 Banheira Dobrável Infantil" in r and "2. [Shopee] 🛁 Kit Body Bebê" in r
    assert "Kit Body" in comandos.tratar_texto("tirar 2", None, None, est.novo(), cfg_cmd(), AGORA)
    assert len(list(tmp_path.glob("*.json"))) == 2
    assert "2 item" in comandos.tratar_texto("limpar fila", None, None, est.novo(), cfg_cmd(), AGORA)
    assert not list(tmp_path.glob("*.json"))


def test_aviso_de_bot_parado_uma_vez_por_dia():
    from bot import comandos
    tg, e, cfg = TGCmd(), est.novo(), cfg_cmd()
    agora = AGORA.replace(hour=15, minute=0)
    e["postados"]["MLB1"] = {"quando": (agora - timedelta(hours=1)).isoformat(), "preco": 10.0, "titulo": "x"}
    assert not comandos.avisar_se_parado(tg, cfg, e, agora)            # postou há 1 h: tudo certo
    e["postados"]["MLB1"]["quando"] = (agora - timedelta(hours=4)).isoformat()
    e["shopee"] = {"postados": {"SHP1": (agora - timedelta(hours=5)).isoformat(timespec="minutes")}}
    assert comandos.avisar_se_parado(tg, cfg, e, agora) and "4 h" in tg.textos[-1][1]
    assert not comandos.avisar_se_parado(tg, cfg, e, agora)            # só 1 aviso por dia
    e["aviso_parado"] = None
    assert not comandos.avisar_se_parado(tg, cfg, e, agora.replace(hour=9))   # começo do dia não conta


def test_selo_menor_preco_so_com_base():
    from bot.ofertas import selo_menor_preco
    e = est.novo()
    for dias, preco in [(40, 120.0), (20, 100.0), (18, 110.0)]:
        est.registrar_preco(e, "MLB1", preco, AGORA - timedelta(days=dias))
    assert selo_menor_preco(e, "MLB1", 95.0, AGORA) == 30        # menor da janela de 30 dias
    assert selo_menor_preco(e, "MLB1", 100.0, AGORA) == 30       # empata com o menor (visto só 2 dias) e já esteve mais caro
    assert selo_menor_preco(e, "MLB1", 105.0, AGORA) is None     # já esteve mais barato (100)
    est.registrar_preco(e, "MLB1", 98.0, AGORA)                  # hoje mais cedo já esteve a 98
    assert selo_menor_preco(e, "MLB1", 100.0, AGORA) is None
    e2 = est.novo()
    est.registrar_preco(e2, "MLB2", 100.0, AGORA - timedelta(days=16))
    assert selo_menor_preco(e2, "MLB2", 100.0, AGORA) is None    # preço parado: sem selo
    assert selo_menor_preco(e2, "MLB2", 90.0, AGORA) == 16       # 16 dias de histórico: diz 16, não 30
    e3 = est.novo()
    est.registrar_preco(e3, "MLB3", 100.0, AGORA - timedelta(days=9))
    assert selo_menor_preco(e3, "MLB3", 80.0, AGORA) is None     # menos de 14 dias acompanhando
    assert selo_menor_preco(e3, "MLB9", 80.0, AGORA) is None


def test_selo_aparece_no_post():
    e = est.novo()
    est.registrar_preco(e, "MLB1", 100.0, AGORA - timedelta(days=20))
    o = avaliar(prod(), info(70, 100), e, AGORA)
    assert o.selo_dias == 20
    assert "📉 Menor preço que o Chocalho viu em 20 dias" in mensagens.montar_whatsapp(o, random.Random(1))
    assert "📉" not in mensagens.montar_whatsapp(avaliar(prod(), info(70, 100), est.novo(), AGORA), random.Random(1))


def test_queda_real_vira_oferta_sem_de_no_anuncio():
    e = est.novo()
    est.registrar_preco(e, "MLB1", 100.0, AGORA - timedelta(days=10))
    assert avaliar(prod(), info(95), e, AGORA) is None              # só 5% abaixo do normal: não é oferta
    o = avaliar(prod(), info(85), e, AGORA)                         # 15% abaixo do normal, sem "de" no anúncio
    assert o and o.preco_de is None and o.preco_normal == 100.0
    assert "📉 Baixou: vinha custando R$ 100,00 no histórico do Chocalho" in mensagens.montar_whatsapp(o, random.Random(1))
    e2 = est.novo()
    est.registrar_preco(e2, "MLB1", 100.0, AGORA - timedelta(days=3))
    assert avaliar(prod(), info(85), e2, AGORA) is None             # pouco histórico: não vale ainda
    com_de = avaliar(prod(), info(70, 100), e, AGORA)               # com "de" do anúncio, mostra só o de/por
    assert com_de.preco_normal is None


def test_desconto_minimo_por_tipo_de_oferta(monkeypatch):
    from bot import cupom_oferta, espelho
    from bot.main import avaliar_oferta, desconto_minimo
    cfg = Config(min_desconto=0.20)
    e = est.novo()
    e["descobertos"] = {"MLB1": {"tipo": "item", "categoria": "fralda", "pos": 1},
                        "MLB2": {"tipo": "item", "categoria": "fralda", "pos": 9}}
    espelho._estado(e)["ml"]["MLB3"] = {"ate": (AGORA + timedelta(hours=5)).isoformat(timespec="minutes")}
    assert desconto_minimo(cfg, e, "MLB1") == 0.15     # entre os 3 mais vendidos
    assert desconto_minimo(cfg, e, "MLB2") == 0.20
    assert desconto_minimo(cfg, e, "MLB3") == 0.10     # veio de um canal de ofertas
    assert avaliar_oferta(cfg, e, prod("MLB1"), info(84, 100, "MLB1"), AGORA)          # 16% e é top 3
    assert avaliar_oferta(cfg, e, prod("MLB2"), info(84, 100, "MLB2"), AGORA) is None  # 16% e não é top
    # cupom do canal que completa os 20%: 12% do anúncio + cupom levando a R$ 75
    monkeypatch.setattr(cupom_oferta, "melhor_cupom", lambda est_, o, ag: {"codigo": "X", "preco": 75.0, "economia": 13.0})
    assert avaliar_oferta(cfg, e, prod("MLB2"), info(88, 100, "MLB2"), AGORA)
    monkeypatch.setattr(cupom_oferta, "melhor_cupom", lambda est_, o, ag: {"codigo": "X", "preco": 85.0, "economia": 3.0})
    assert avaliar_oferta(cfg, e, prod("MLB2"), info(88, 100, "MLB2"), AGORA) is None


def test_shopee_busca_por_categoria_com_rodizio():
    from bot import shopee_ofertas as so
    chamadas = []

    class Shp:
        def buscar(self, termo="", ordem=2, pagina=1, limite=50, categoria=None):
            chamadas.append((termo, categoria, pagina))
            return [_produto_shopee(id=f"SHP{len(chamadas)}", titulo=f"Brinquedo Infantil Modelo {len(chamadas)}")]

    e = est.novo()
    so.buscar_candidatos(Shp(), e, AGORA, log=lambda m: None)
    cats = [c for c in chamadas if c[1]]
    assert len(chamadas) == so.TERMOS_POR_RODADA + 2 and cats == [("", 100683, 1), ("", 100684, 1)]
    chamadas.clear()
    e["shopee"]["cat"] = len(so.CATEGORIAS)          # deu a volta: começa a página 2
    so.buscar_candidatos(Shp(), e, AGORA, log=lambda m: None)
    assert [c for c in chamadas if c[1]][0] == ("", 100683, 2)
    chamadas.clear()
    so.buscar_candidatos(Shp(), e, AGORA, log=lambda m: None, termos=["fralda"])   # busca pedida: sem categorias
    assert chamadas == [("fralda", None, 1)]


def test_shopee_espelho_aceita_200_vendas():
    from bot import shopee_ofertas as so
    p = _produto_shopee(vendas=250)
    assert so.aprovado(p) == "poucas vendas" and so.aprovado(p, so.VENDAS_MIN_ESPELHO) is None
    assert so.aprovado(_produto_shopee(vendas=150), so.VENDAS_MIN_ESPELHO) == "poucas vendas"


def test_shopee_busca_sem_palavra_nao_manda_keyword():
    from bot.shopee import Shopee
    vistos = []

    class S(Shopee):
        def _chamar(self, consulta, **k):
            vistos.append(consulta)
            return {"productOfferV2": {"nodes": []}}

    s = S("1", "x")
    s.buscar("", categoria=100684, pagina=2)
    s.buscar("fralda")
    assert "keyword" not in vistos[0] and "productCatId:100684" in vistos[0] and "page:2" in vistos[0]
    assert 'keyword:"fralda"' in vistos[1]


# ---------- bloco 3: meia-noite, calendário, histórico sem vai-e-vem, resumos e gráfico ----------

def test_janela_da_meia_noite(monkeypatch):
    from bot import ciclo, horario
    from bot.ofertas import vagas_da_rodada
    monkeypatch.delenv("DATAS_MEIA_NOITE", raising=False)
    d = lambda dia, h, m=0, mes=11: datetime(2026, mes, dia, h, m, tzinfo=FUSO)  # noqa: E731
    assert not horario.meia_noite(d(26, 23, 29)) and horario.meia_noite(d(26, 23, 30))   # véspera da Black Friday
    assert horario.meia_noite(d(27, 0, 59)) and not horario.meia_noite(d(27, 1, 0))
    assert not horario.meia_noite(d(27, 23, 40))                                          # a virada seguinte não conta
    assert horario.meia_noite(d(11, 23, 45, mes=12)) and horario.meia_noite(d(12, 0, 10, mes=12))  # 12.12
    assert horario.ativo(d(26, 23, 40), 8, 22) and not horario.ativo(d(25, 23, 40), 8, 22)
    assert horario.ativo(d(20, 9), 8, 22) and not horario.ativo(d(20, 22), 8, 22)
    # O ciclo acorda às 23h30 na véspera e volta ao normal depois da 1h
    assert ciclo.proximo_horario(d(26, 21, 50), 8, 22) == d(26, 23, 30)
    assert ciclo.proximo_horario(d(26, 23, 50), 8, 22) == d(27, 0, 10)
    assert ciclo.proximo_horario(d(27, 0, 50), 8, 22) == d(27, 8, 2)
    assert ciclo.proximo_horario(d(20, 21, 50), 8, 22) == d(21, 8, 2)
    # Na janela vale só o limite por hora (com reforço), fora da conta do dia
    assert vagas_da_rodada(d(27, 0, 10), 2, 4, 50, 0, 0) == 2
    assert vagas_da_rodada(d(26, 23, 40), 2, 4, 50, 5, 50) == 1 and vagas_da_rodada(d(26, 23, 40), 2, 4, 50, 6, 50) == 0
    assert vagas_da_rodada(d(20, 9), 2, 4, 50, 0, 50) == 0                                 # dia normal: limite do dia vale
    monkeypatch.setenv("DATAS_MEIA_NOITE", "")
    assert not horario.meia_noite(d(26, 23, 40)) and horario.proxima_janela(d(1, 9)) is None


def test_rodada_posta_na_virada_da_black_friday(monkeypatch):
    monkeypatch.delenv("DATAS_MEIA_NOITE", raising=False)
    produtos, ml = cenario()
    cfg = Config(canal="@canal", max_por_rodada=1)
    virada = datetime(2026, 11, 27, 0, 10, tzinfo=FUSO)
    assert [o.id for o in rodar("normal", cfg, ml, TGFalso(), est.novo(), produtos, agora=virada)] == ["MLB2"]
    comum = datetime(2026, 11, 20, 0, 10, tzinfo=FUSO)
    assert rodar("normal", cfg, ml, TGFalso(), est.novo(), produtos, agora=comum) == []


def test_calendario_sazonal():
    from datetime import date
    from bot import sazonal
    from bot.ofertas import Oferta, pontuacao
    assert sazonal.carnaval(2027) == date(2027, 2, 9) and sazonal.pascoa(2026) == date(2026, 4, 5)
    assert sazonal.epocas(date(2026, 12, 1)) == ["Natal", "verão"]
    assert "volta às aulas" in sazonal.epocas(date(2027, 1, 10)) and "Carnaval" in sazonal.epocas(date(2027, 2, 1))
    assert sazonal.epocas(date(2027, 4, 20)) == []
    natal, janeiro = date(2026, 12, 1), date(2027, 1, 10)
    assert sazonal.peso("Boneca Fashion Com Acessórios", natal) == 1.2
    assert sazonal.peso("Jogo de Lençol Para Berço", natal, "quarto") == 1.0          # "jogo" de cama não é brinquedo
    assert sazonal.peso("Fralda Descartável M 80 un", natal, "fralda") == 1.0
    assert sazonal.peso("Mochila Escolar Infantil", janeiro) == 1.35 and sazonal.peso("Mochila Escolar Infantil", natal) == 1.0
    assert sazonal.peso("Piscina Inflável 1000 Litros", janeiro) == 1.2
    assert sazonal.peso("Boneca", None) == 1.0
    assert "mochila infantil" in sazonal.termos_shopee(janeiro) and sazonal.termos_shopee(date(2027, 4, 20)) == []
    o = Oferta(id="MLB1", titulo="Mochila Escolar Infantil", preco=70, preco_de=100, desconto=0.3,
               abaixo_do_habitual=None, menor_preco_historico=False, link="x", imagem=None, categoria="escola")
    assert pontuacao(o, None, datetime(2027, 1, 10, 9, tzinfo=FUSO)) == pytest.approx(pontuacao(o) * 1.35)
    assert pontuacao(o, None, AGORA) == pontuacao(o)


def test_shopee_busca_termo_da_epoca():
    from bot import shopee_ofertas as so

    class Shp:
        def __init__(self): self.termos = []
        def buscar(self, termo, **k):
            self.termos.append(termo)
            return []

    e, shp = est.novo(), Shp()
    so.buscar_candidatos(shp, e, datetime(2027, 1, 10, 9, tzinfo=FUSO), log=lambda m: None)
    so.buscar_candidatos(shp, e, datetime(2027, 1, 10, 9, 20, tzinfo=FUSO), log=lambda m: None)
    da_epoca = [t for t in shp.termos if t in ("mochila infantil", "lancheira infantil")]
    assert da_epoca == ["mochila infantil", "lancheira infantil"]      # uma por rodada, em rodízio


def test_historico_sem_vai_e_vem():
    """Produto que alterna entre dois preços no ML: cada preço fica uma vez por dia e vale o menor do dia."""
    from bot.ofertas import selo_menor_preco
    e = est.novo()
    for dias in range(20, 0, -1):
        for preco in (323.48, 309.0, 323.48, 309.0, 323.48):
            est.registrar_preco(e, "MLB1", preco, AGORA - timedelta(days=dias))
    hist = e["precos"]["MLB1"]["historico"]
    assert len(hist) == 40 and hist[-1][1] == 323.48                 # 2 por dia; o último é o preço em vigor
    assert est.preco_tipico(e, "MLB1", AGORA) == (309.0, 20)         # o "normal" é o preço baixo de todo dia
    assert selo_menor_preco(e, "MLB1", 309.0, AGORA) is None         # aparece todo dia: não é menor preço "novo"
    assert selo_menor_preco(e, "MLB1", 289.0, AGORA) == 20           # queda de verdade ganha o selo
    assert avaliar(prod(), info(309.0), e, AGORA) is None            # e não vira "baixou" só por alternar
    o = avaliar(prod(), info(270.0), e, AGORA)
    assert o and o.preco_normal == 309.0
    # Dados antigos (gravados antes desta regra) são enxugados ao carregar
    e2 = {"precos": {"MLB2": {"min": 10, "historico": [["2026-11-01", 10], ["2026-11-01", 12], ["2026-11-01", 10],
                                                       ["2026-11-01", 12], ["2026-11-02", 12], ["2026-11-02", 10]]}}}
    est.compactar_precos(e2)
    assert e2["precos"]["MLB2"]["historico"] == [["2026-11-01", 10], ["2026-11-01", 12], ["2026-11-02", 12], ["2026-11-02", 10]]
    serie = est.serie_diaria(e2, "MLB2", datetime(2026, 11, 4, 9, tzinfo=FUSO))
    assert [p for _, p in serie] == [10, 10, 10]                      # dia 3 sem registro repete o preço em vigor


def test_selo_do_site_usa_a_mesma_regra():
    from bot import vitrine
    e = est.novo()
    est.registrar_preco(e, "MLB1", 100.0, AGORA - timedelta(days=9))
    assert vitrine.selo(e, {"id": "MLB1", "preco": 97.0}, AGORA) == (None, None)   # 9 dias: ainda sem "menor preço"
    assert vitrine.selo(e, {"id": "MLB1", "preco": 85.0}, AGORA) == ("baixou", 100.0)
    e2 = est.novo()
    est.registrar_preco(e2, "MLB1", 100.0, AGORA - timedelta(days=20))
    assert vitrine.selo(e2, {"id": "MLB1", "preco": 95.0}, AGORA) == ("menor", 20)
    assert vitrine._selo_txt({"selo": "menor30", "selo_dias": 20}) == "Menor preço em 20 dias"


def test_tabela_de_fraldas(monkeypatch, tmp_path):
    from bot import resumos
    assert resumos.tamanho_fralda("Fralda Pampers Confort Sec Tamanho G, 92 Un") == "G"
    assert resumos.tamanho_fralda("Huggies Fralda Descartável Máxima Proteção XG - 16 Un") == "XG"
    assert resumos.tamanho_fralda("Fralda Descartável Turma da Mônica Baby Recém-Nascido RN Pacote 36 Unidades") == "RN"
    assert resumos.tamanho_fralda("Fralda Protect & Sec 90 Unidades Tamanho Médio Personal Baby") == "M"
    assert resumos.tamanho_fralda("Fralda Infantil Tamanhos P M G 50 Unidades") is None      # mais de um tamanho
    assert resumos.tamanho_fralda("Fralda P/ Bebê 30 Unidades") is None                      # "P/" é "para"
    assert resumos.item_fralda("MLB1", "ml", "Trocador de Fralda Portátil M", 30, "https://meli.la/a") is None
    produtos = [prod("MLB1"), prod("MLB2"), prod("MLB3"), prod("MLB4"), prod("MLB5")]
    produtos[4].link_afiliado = "https://www.mercadolivre.com.br/p/MLB5?matt_word=x"       # sem link oficial
    infos = {
        "MLB1": InfoProduto("MLB1", "Fralda Marca A Tamanho M 80 Unidades", 64.0, None, None, True),
        "MLB2": InfoProduto("MLB2", "Fralda Marca B M 50 Unidades", 35.0, None, None, True),
        "MLB3": InfoProduto("MLB3", "Fralda Marca A Tamanho G 60 Unidades", 60.0, None, None, True),
        "MLB4": InfoProduto("MLB4", "Fralda Marca C RN 36 Unidades", 18.0, None, None, True),
        "MLB5": InfoProduto("MLB5", "Fralda Marca D Tamanho G 100 Unidades", 50.0, None, None, True),
    }
    e = est.novo()
    resumos.guardar_fraldas_ml(e, produtos, infos, AGORA, lambda link: "matt_word=" not in link)
    assert {i["id"] for i in e["fraldas_ml"]["itens"]} == {"MLB1", "MLB2", "MLB3", "MLB4"}

    class Shp:
        def buscar(self, termo, **k):
            return [_produto_shopee(id="SHP1", titulo="Fralda Marca E Tamanho G 100 Unidades", preco=70.0, preco_max=0),
                    _produto_shopee(id="SHP2", titulo="Fralda Marca F Tamanho M 100 Unidades", preco=20.0, nota=4.0),
                    _produto_shopee(id="SHP3", titulo="Fralda Marca G Tamanho P 40 Unidades", preco=20.0, preco_max=45.0)]

    links = lambda shp, p, log: ("https://s.shopee.com.br/tg", "https://s.shopee.com.br/wa")  # noqa: E731
    escolhidas = resumos.tabela_fraldas(e, AGORA, Shp(), lambda m: None, links)
    assert [(i["tam"], i["id"]) for i in escolhidas] == [("RN", "MLB4"), ("M", "MLB2"), ("G", "SHP1")]
    texto = resumos.montar_fraldas(escolhidas, AGORA, "whatsapp", {"M": 0.80, "G": 0.70})
    assert "*M* · *R$ 0,70* por fralda ⬇️ ontem era R$ 0,80" in texto and "*G* · *R$ 0,70* por fralda\n" in texto
    assert "https://s.shopee.com.br/wa" in texto and "na Shopee" in texto and "#publi" in texto
    # Só sai ligado, uma vez por dia, a partir das 10h
    tg, cfg = TGCmd(), cfg_cmd()
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    monkeypatch.setenv("SHOPEE_ATIVO", "1")
    assert not resumos.talvez_fraldas(tg, cfg, e, AGORA, Shp(), lambda m: None, links) and not tg.textos   # desligado
    monkeypatch.setenv("FRALDAS_ATIVO", "1")
    assert not resumos.talvez_fraldas(tg, cfg, e, AGORA.replace(hour=9), Shp(), lambda m: None, links)
    assert resumos.talvez_fraldas(tg, cfg, e, AGORA, Shp(), lambda m: None, links)
    assert tg.textos[0][0] == "@canal" and "s.shopee.com.br/tg" in tg.textos[0][1] and len(list(tmp_path.glob("*.json"))) == 1
    assert not resumos.talvez_fraldas(tg, cfg, e, AGORA, Shp(), lambda m: None, links)                     # já saiu hoje
    assert e["fraldas_tabela"]["valores"]["RN"] == 0.5


def test_top_5_do_dia(monkeypatch, tmp_path):
    from types import SimpleNamespace as N
    from bot import resumos
    e = est.novo()
    agora = AGORA.replace(hour=21, minute=4)
    nomes = ["Fralda Descartável M", "Banheira Dobrável", "Mochila Escolar", "Boneca de Pano", "Tapete de Atividades",
             "Cadeira de Alimentação"]
    for k, (nome, de) in enumerate(zip(nomes, [100, 90, 80, 75, 72, 71])):
        o = N(id=f"MLB{k}", titulo=nome, preco=70.0, preco_de=float(de), link=f"https://meli.la/{k}", imagem=None,
              categoria="higiene", selo_dias=20 if k == 5 else None)
        resumos.registrar(e, o, agora, "ml", "catalogo")
    shp_o = N(id="SHP9", titulo="Livro Infantil Colorir", preco=20.0, preco_de=None, link="https://s.shopee.com.br/tg",
              link_wa="https://s.shopee.com.br/wa", imagem=None, categoria="livro", vendas=9000, nota=4.9, a_partir=True)
    resumos.registrar(e, shp_o, agora, "shopee")
    resumos.registrar(e, shp_o, agora, "shopee")                       # o mesmo produto não entra duas vezes
    assert len(e["posts_dia"]["itens"]) == 7
    top = resumos.escolher_top(e["posts_dia"]["itens"])
    # 3 do ML + a da Shopee; como sobrou vaga, completa com mais uma do ML (a do selo vem antes)
    assert [i["id"] for i in top] == ["MLB0", "MLB1", "MLB2", "MLB5", "SHP9"]
    assert [i["id"] for i in resumos.escolher_top(e["posts_dia"]["itens"], n=4)] == ["MLB0", "MLB1", "MLB2", "SHP9"]
    # Confere o preço na hora: quem subiu ou acabou sai; quem baixou entra com o preço novo
    precos = {"MLB0": 75.0, "MLB1": 65.0, "MLB2": None, "MLB3": 70.0, "MLB4": 70.0, "MLB5": 70.0, "SHP9": 20.0}
    top = resumos.escolher_top(e["posts_dia"]["itens"], conferir=lambda i: precos[i["id"]], log=lambda m: None)
    assert [i["id"] for i in top] == ["MLB1", "MLB5", "MLB3", "MLB4", "SHP9"] and top[0]["preco"] == 65.0
    texto = resumos.montar_top(top, agora, "whatsapp")
    assert texto.startswith("*🪇 As 5 melhores ofertas de hoje no Chocalho*") and "1️⃣" in texto and "5️⃣" in texto
    assert "De ~R$ 90,00~ por *R$ 65,00* (-28%) · Mercado Livre" in texto and "A partir de *R$ 20,00* · Shopee" in texto
    assert "📉 Menor preço que o Chocalho viu em 20 dias" in texto and "https://s.shopee.com.br/wa" in texto
    assert "Preços conferidos às 21h04" in texto and "Ver oferta na Shopee" in resumos.montar_top(top, agora, "telegram")
    # Postagem: só ligado, às 21h, uma vez
    ml = MLFalso({f"MLB{k}": InfoProduto(f"MLB{k}", nomes[k], 70.0, None, None, True) for k in range(6)})

    class Shp:
        def item(self, item_id):
            return _produto_shopee(id=f"SHP{item_id}", preco=20.0)

    tg, cfg = TGCmd(), cfg_cmd()
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    assert not resumos.talvez_top(tg, cfg, e, agora, ml, Shp(), lambda m: None)
    monkeypatch.setenv("TOP5_ATIVO", "1")
    assert not resumos.talvez_top(tg, cfg, e, agora.replace(hour=20), ml, Shp(), lambda m: None)
    assert resumos.talvez_top(tg, cfg, e, agora, ml, Shp(), lambda m: None)
    assert tg.textos[0][0] == "@canal" and "As 5 melhores" in tg.textos[0][1] and len(list(tmp_path.glob("*.json"))) == 1
    assert not resumos.talvez_top(tg, cfg, e, agora, ml, Shp(), lambda m: None)
    # No dia seguinte a lista começa do zero
    resumos.registrar(e, shp_o, agora + timedelta(days=1), "shopee")
    assert len(e["posts_dia"]["itens"]) == 1


def test_rodada_guarda_post_do_dia_e_fraldas():
    produtos, ml = cenario()
    e = est.novo()
    rodar("normal", Config(canal="@canal", max_por_rodada=1), ml, TGFalso(), e, produtos, agora=AGORA)
    assert [i["id"] for i in e["posts_dia"]["itens"]] == ["MLB2"] and e["posts_dia"]["itens"][0]["tipo"] == "item"
    assert e["fraldas_ml"]["itens"] == []


def test_grafico_de_preco(monkeypatch):
    from types import SimpleNamespace as N
    from bot import grafico
    e = est.novo()
    for dias, preco in [(25, 89.9), (18, 94.9), (10, 89.9)]:
        est.registrar_preco(e, "MLB1", preco, AGORA - timedelta(days=dias))
    serie = grafico.serie_diaria(e, "MLB1", AGORA)
    assert len(serie) == 26 and serie[0][1] == 89.9 and serie[8][1] == 94.9 and serie[-1][1] == 89.9
    o = N(id="MLB1", titulo="Fralda Marca A Tamanho G 92 Un", preco=64.9, imagem="https://img/x.jpg", selo_dias=25, loja="ml")
    png = grafico.da_oferta(o, e, AGORA)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert grafico.gerar(o.titulo, serie, "shopee", formato="4x5")[:4] == b"\x89PNG"
    assert grafico.da_oferta(N(id="MLB9", titulo="x", preco=10, imagem=None), e, AGORA) is None        # sem histórico
    e9 = est.novo()
    est.registrar_preco(e9, "MLB1", 100.0, AGORA - timedelta(days=5))
    assert grafico.da_oferta(o, e9, AGORA) is None                                                     # menos de 14 dias

    class Tg:
        def __init__(self): self.chamadas = []
        def enviar_oferta(self, chat, legenda, imagem=None): self.chamadas.append("normal")
        def enviar_oferta_com_grafico(self, chat, legenda, imagem, png): self.chamadas.append("album")

    tg = Tg()
    grafico.enviar_oferta(tg, "@c", "legenda", o, e, AGORA)                 # desligado: post normal
    monkeypatch.setenv("GRAFICO_ATIVO", "1")
    grafico.enviar_oferta(tg, "@c", "legenda", o, e, AGORA)                 # ligado e com selo: álbum
    o.selo_dias = None
    grafico.enviar_oferta(tg, "@c", "legenda", o, e, AGORA)                 # sem selo: post normal
    assert tg.chamadas == ["normal", "album", "normal"]


def test_telegram_album_com_grafico():
    from bot.telegram import Telegram

    class S:
        def post(self, url, data=None, files=None, json=None, timeout=None):
            self.url, self.data, self.files = url, data, files
            return Resp(200, {"ok": True, "result": [{"message_id": 1}, {"message_id": 2}]})

    s = S()
    Telegram("T", session=s).enviar_oferta_com_grafico("@c", "<b>oi</b>", "https://img/x.jpg", b"png")
    midia = json.loads(s.data["media"])
    assert s.url.endswith("sendMediaGroup") and midia[0]["media"] == "https://img/x.jpg" and midia[0]["parse_mode"] == "HTML"
    assert midia[1]["media"] == "attach://grafico" and "grafico" in s.files


def test_colchao_de_solteiro_fica_de_fora():
    from bot.filtros import fora_da_faixa
    assert fora_da_faixa("Colchão Solteiro 188x88cm Espuma D20 Gazin", "quarto")
    assert fora_da_faixa("Jogo de Cama Solteiro Infantil Dinossauros 3 Peças", "quarto") is None
    assert fora_da_faixa("Berço 3 em 1 Vira Cama de Solteiro", "quarto") is None


def test_origem_do_espelho_aparece_para_o_admin():
    from types import SimpleNamespace as N
    from bot import comandos, espelho, resumos
    e = est.novo()
    e["espelho"] = {"ml": {"MLB1": {"fonte": "babypromokids", "ate": "2099-01-01"}}, "shopee": {}}
    assert espelho.fonte(e, "MLB1") == "babypromokids" and espelho.fonte(e, "MLB2") is None
    o = N(id="MLB1", titulo="Banheira Dobrável", preco=70.0, preco_de=100.0, link="https://meli.la/a", imagem=None,
          categoria="higiene", desconto=0.3)
    resumos.registrar(e, o, AGORA, "ml")
    assert e["posts_dia"]["itens"][0]["fonte"] == "babypromokids"
    tg = TGCmd()
    comandos.enviar_copias(tg, "123", avaliar(prod(), info(70, 100), est.novo(), AGORA), random.Random(1), fonte="babypromokids")
    assert "Copiada do canal @babypromokids" in tg.textos[-1][1]
    texto = comandos.montar_resumo(e, cfg_cmd(), TGCmd(), AGORA)
    assert "Copiadas de outros canais hoje: <b>1</b>" in texto and "@babypromokids → Banheira Dobrável (ML)" in texto


def test_link_de_anuncio_pausado_e_descartado():
    from bot import lote
    e = est.novo()
    e["lote"] = {"dia": "2026-11-05", "ids": ["MLB1", "MLB2"],
                 "urls": ["https://produto.mercadolivre.com.br/MLB-111-produto-_JM",
                          "https://produto.mercadolivre.com.br/MLB-222-produto-_JM"]}
    ok, _ = lote.aplicar_resposta(e, "https://meli.la/AAA https://meli.la/BBB")
    assert ok and e["links_item"] == {"MLB1": "MLB111", "MLB2": "MLB222"}
    # MLB1: o anúncio do link continua ativo, mas outro vendedor está mais barato → o post usa o preço do anúncio do link
    i1 = InfoProduto("MLB1", "Banheira", 60.0, 100.0, None, True, "MLB999",
                     ativos={"MLB999": (60.0, 100.0), "MLB111": (70.0, 100.0)})
    assert lote.conferir_anuncio(e, "MLB1", i1) and i1.preco == 70.0 and i1.item_id == "MLB111"
    # MLB2: o anúncio do link pausou → link descartado, produto volta para o lote
    i2 = InfoProduto("MLB2", "Berço", 300.0, 400.0, None, True, "MLB888", ativos={"MLB888": (300.0, 400.0)})
    assert not lote.conferir_anuncio(e, "MLB2", i2)
    assert "MLB2" not in e["links"] and "MLB2" not in e["links_item"]
    # Sem anúncio anotado (link antigo) ou sem consulta ao catálogo: segue como antes
    assert lote.conferir_anuncio(e, "MLB3", i2)
    assert lote.conferir_anuncio(e, "MLB1", InfoProduto("MLB1", "Banheira", 60.0, None, None, True))


def test_rodada_nao_posta_link_de_anuncio_pausado():
    produtos = [Produto("MLB1", "catalogo", "https://www.mercadolivre.com.br/p/MLB1", "https://meli.la/AAA", "higiene", None, 0)]
    infos = {"MLB1": InfoProduto("MLB1", "Banheira Dobrável Infantil", 50.0, 100.0, None, True, "MLB888",
                                 ativos={"MLB888": (50.0, 100.0)})}
    e = est.novo()
    e["links"] = {"MLB1": "https://meli.la/AAA"}
    e["links_item"] = {"MLB1": "MLB111"}
    cfg = Config(canal="@canal", max_por_rodada=1, link_modo="oficial", matt_word="chocalho", matt_tool="1")
    assert rodar("normal", cfg, MLFalso(infos), TGFalso(), e, produtos, agora=AGORA) == []
    assert "MLB1" not in e["links"] and e["aguardando_link"] == 1


def test_instagram_pausado(monkeypatch, tmp_path):
    from bot import instagram_pub, insights_ig
    monkeypatch.setenv("INSTAGRAM_TOKEN", "t")
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1")
    monkeypatch.delenv("INSTAGRAM_PAUSADO", raising=False)
    assert instagram_pub.ativo()
    monkeypatch.setenv("INSTAGRAM_PAUSADO", "1")
    assert not instagram_pub.ativo()
    # coleta de métricas não chama a API quando pausado
    assert insights_ig.rodar(pasta=tmp_path) == 0
    # fila aprovada fica parada, sem tocar na API
    estado = {"ig_fila": {"x": {"criado_em": "2026-11-15T10:00:00"}}}
    from datetime import datetime
    assert instagram_pub.publicar_pendentes(None, "1", estado, datetime(2026, 11, 15, 12, 0)) is None
    assert "x" in estado["ig_fila"]


def test_anuncio_do_link_alem_dos_20_primeiros():
    from bot import lote
    e = est.novo()
    e["links"], e["links_item"] = {"MLB1": "https://meli.la/AAA"}, {"MLB1": "MLB111"}
    i = InfoProduto("MLB1", "Banheira", 60.0, 100.0, None, True, "MLB999", ativos={"MLB999": (60.0, 100.0)}, total=71)
    assert lote.conferir_anuncio(e, "MLB1", i) and "MLB1" in e["links"]              # sem como procurar: não descarta
    assert lote.conferir_anuncio(e, "MLB1", i, procurar=lambda p, it, t: (70.0, 100.0)) and i.preco == 70.0
    i = InfoProduto("MLB1", "Banheira", 60.0, 100.0, None, True, "MLB999", ativos={"MLB999": (60.0, 100.0)}, total=71)
    assert not lote.conferir_anuncio(e, "MLB1", i, procurar=lambda p, it, t: None) and "MLB1" not in e["links"]

    class S:
        def __init__(self): self.offsets = []
        def get(self, url, params=None, headers=None, timeout=None):
            self.offsets.append(params.get("offset"))
            achou = [{"item_id": "MLB111", "price": 70.0, "original_price": 100.0}] if params.get("offset") == 40 else []
            return Resp(200, {"results": achou, "paging": {"total": 71}})

    s = S()
    assert MercadoLivre("t", session=s).procurar_anuncio("MLB1", "MLB111", 71) == (70.0, 100.0) and s.offsets == [20, 40]


def test_cosmetico_de_adulto_e_artesanato_ficam_de_fora():
    from bot.filtros import fora_da_faixa
    assert fora_da_faixa("Clear Men Shampoo Anticaspa Ice Cool Menthol 400ml", "higiene") == "cosmético de adulto"
    assert fora_da_faixa("Kit Nutri Rose Shampoo 250ml + Cond 125ml + Leave-in 30ml", "higiene") == "produto de cabelo sem ser infantil"
    assert fora_da_faixa("Amigurumi Chenille Círculo - 100 Gramas - 110 Metros Cor 1317", "brinquedo") == "material de artesanato"
    assert fora_da_faixa("Shampoo Infantil Cabelos Cacheados 200ml", "higiene") is None
    assert fora_da_faixa("Shampoo Johnson's Baby Regular 400ml", "higiene") is None
    assert fora_da_faixa("Shampoo Mustela 200ml", "higiene") is None
    assert fora_da_faixa("Manta Bebê Chenille Azul", "quarto") is None
    assert fora_da_faixa("Sabonete Líquido Glicerina Da Cabeça Aos Pés 250ml", "higiene") is None


def test_whatsapp_fila_leva_os_pontos(monkeypatch, tmp_path):
    from types import SimpleNamespace as N
    from bot import whatsapp
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    forte = N(titulo="A", preco=50.0, preco_de=100.0, imagem=None, preco_normal=None)
    real = N(titulo="B", preco=80.0, preco_de=None, imagem=None, preco_normal=100.0, selo_dias=20)
    assert whatsapp.forca(forte) == 0.3 and whatsapp.forca(real) == 0.35 and whatsapp.forca(N(preco=10.0)) == 0
    whatsapp.enfileirar_oferta(forte, "oferta https://meli.la/a", AGORA)
    whatsapp.enfileirar("cupom novo", None, AGORA)
    pontos = sorted(json.loads(f.read_text())["pontos"] for f in tmp_path.glob("*.json"))
    assert pontos == [0.3, 9.0]


def test_alerta_de_oferta_forte(monkeypatch):
    from types import SimpleNamespace as N
    from bot import comandos
    e, tg, cfg = est.novo(), TGCmd(), cfg_cmd()
    for dias in range(10, 0, -1):
        est.registrar_preco(e, "MLB1", 100.0, AGORA - timedelta(days=dias))
        est.registrar_preco(e, "MLB2", 100.0, AGORA - timedelta(days=dias))
    forte = N(id="MLB1", titulo="Cadeira de Alimentação", preco=75.0, link="https://meli.la/a", selo_dias=None)
    fraca = N(id="MLB2", titulo="Banheira", preco=90.0, link="https://meli.la/b", selo_dias=None)
    nova = N(id="MLB3", titulo="Sem histórico", preco=10.0, link="https://meli.la/c", selo_dias=None)
    assert comandos.motivo_oferta_forte(e, forte, AGORA) == "25% abaixo do que vinha custando (R$ 100,00) nos últimos 10 dias"
    assert comandos.motivo_oferta_forte(e, fraca, AGORA) is None and comandos.motivo_oferta_forte(e, nova, AGORA) is None
    fraca.selo_dias = 20                                         # menor preço em 20 dias e 10% abaixo: também avisa
    assert comandos.motivo_oferta_forte(e, fraca, AGORA) == "menor preço que o Chocalho viu em 20 dias"
    assert comandos.alertar_oferta_forte(tg, cfg, e, forte, AGORA) and "Oferta forte" in tg.textos[-1][1]
    assert "25% abaixo" in tg.textos[-1][1] and "https://meli.la/a" in tg.textos[-1][1] and tg.textos[-1][0] == cfg.admin_chat
    assert not comandos.alertar_oferta_forte(tg, cfg, e, forte, AGORA)          # o mesmo produto não avisa duas vezes no dia
    monkeypatch.setenv("ALERTA_MAX_DIA", "1")
    assert not comandos.alertar_oferta_forte(tg, cfg, e, fraca, AGORA)          # limite do dia
    monkeypatch.setenv("ALERTA_MAX_DIA", "0")
    assert not comandos.alertar_oferta_forte(tg, cfg, est.novo(), forte, AGORA) # desligado


def test_comando_cupom_shopee(monkeypatch, tmp_path):
    from bot import comandos
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    monkeypatch.delenv("SHOPEE_CUPONS_LINK", raising=False)
    e, tg, cfg = est.novo(), TGCmd(), cfg_cmd()
    r = comandos.tratar_texto("cupom shopee R$ 20 OFF acima de R$ 150, código BEBE20, até 20/11", tg, None, e, cfg, AGORA)
    assert "Cupom da Shopee postado no canal e na fila do grupo" in r and "esgotou BEBE20" in r
    canal = [t for c, t in tg.textos if c == "@canal"][-1]
    assert "Cupom da Shopee" in canal and "BEBE20" in canal and "https://s.shopee.com.br/8fTxwjM742" in canal
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["loja"] == "shopee" and item["pontos"] == 9.0 and "Ative aqui: https://s.shopee.com.br/8fTxwjM742" in item["texto"]
    assert "Escreva o cupom" in comandos.tratar_texto("cupom shopee", tg, None, e, cfg, AGORA)
    # o comando antigo (cupom do Mercado Livre) continua igual
    assert "Cupom postado no canal" in comandos.tratar_texto("cupom 10% OFF em fraldas, código FRALDA10", tg, None, e, cfg, AGORA)


def test_cupons_shopee_do_dia(monkeypatch, tmp_path):
    from bot import resumos
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    e, tg, cfg = est.novo(), TGCmd(), cfg_cmd()
    assert not resumos.talvez_cupons_shopee(tg, cfg, e, AGORA) and not tg.textos          # desligado
    monkeypatch.setenv("CUPONS_SHOPEE_ATIVO", "1")
    assert not resumos.talvez_cupons_shopee(tg, cfg, e, AGORA.replace(hour=8))            # antes das 9h
    assert resumos.talvez_cupons_shopee(tg, cfg, e, AGORA)
    assert "Cupons da Shopee de hoje" in tg.textos[0][1] and "s.shopee.com.br/8fTxwjM742" in tg.textos[0][1]
    assert not resumos.talvez_cupons_shopee(tg, cfg, e, AGORA)                            # uma vez por dia
    assert "👉 https://s.shopee.com.br/8fTxwjM742" in resumos.montar_cupons_shopee("https://s.shopee.com.br/8fTxwjM742", "whatsapp")


def test_busca_sob_pedido(monkeypatch):
    from bot import busca_publica as bp, comandos
    e = est.novo()
    e["links"] = {"MLB1": "https://meli.la/a", "MLB2": "https://meli.la/b", "MLB3": "https://meli.la/c", "MLB4": "https://meli.la/d"}
    e["cache"] = {"MLB1": ["Fralda Marca A Tamanho G 60 Unidades", None], "MLB2": ["Fralda Marca B G 100 Unidades", None],
                  "MLB3": ["Trocador de Fralda Portátil", None], "MLB4": ["Fralda Marca C Tamanho M 50 Unidades", None],
                  "MLB5": ["Fralda Sem Link G 10 Unidades", None]}
    for pid, preco in [("MLB1", 60.0), ("MLB2", 80.0), ("MLB3", 30.0), ("MLB4", 40.0), ("MLB5", 5.0)]:
        est.registrar_preco(e, pid, preco, AGORA)
    infos = {"MLB1": InfoProduto("MLB1", "Fralda Marca A Tamanho G 60 Unidades", 57.0, 70.0, None, True),
             "MLB2": InfoProduto("MLB2", "Fralda Marca B G 100 Unidades", 80.0, None, None, True)}
    ml = MLFalso(infos)

    class Shp:
        def buscar(self, termo, **k):
            return [_produto_shopee(id="SHP1", titulo="Fralda Infantil Marca S Tamanho G 80 Unidades", preco=70.0),
                    _produto_shopee(id="SHP2", titulo="Fralda Infantil Marca R Tamanho G", preco=10.0, nota=4.0)]
        def link_curto(self, url, subs=None):
            return "https://s.shopee.com.br/" + subs[0]

    itens = bp.do_mercado_livre("fralda g", e, ml, lambda m: None)
    assert [(i["id"], i["preco"]) for i in itens] == [("MLB2", 80.0), ("MLB1", 57.0)]      # só tamanho G, com link; por fralda
    texto = bp.procurar("Fralda G", e, AGORA, ml, Shp(), lambda m: None)
    assert "🔎 <b>Fralda G</b>: o que achei agora" in texto and "https://meli.la/b" in texto and "(R$ 0,80 por fralda)" in texto
    assert "De <s>R$ 70,00</s> por <b>R$ 57,00</b>" in texto and "https://s.shopee.com.br/busca" in texto and "SHP2" not in texto
    assert "Marca R" not in texto and "Trocador" not in texto and "#publi" in texto
    assert "não divulga mamadeiras" in bp.procurar("mamadeira", e, AGORA, ml, Shp())
    assert "Não achei agora" in bp.procurar("unicornio roxo", e, AGORA, ml, None)
    assert e["buscas_termos"]["fralda g"]["n"] == 1 and e["buscas_termos"]["unicornio roxo"]["sem"] == 1
    assert "fralda g (1x)" in comandos.montar_resumo(e, cfg_cmd(), TGCmd(), AGORA)
    # admin testa com "achar"; os outros só recebem resposta com a busca aberta
    tg = TGCmd()
    assert "o que achei agora" in comandos.tratar_texto("achar fralda g", tg, ml, e, cfg_cmd(), AGORA)
    msg = {"chat": {"id": 555, "type": "private"}, "text": "fralda g"}
    monkeypatch.delenv("BUSCA_PUBLICA", raising=False)
    assert not bp.atender(msg, tg, ml, e, AGORA, shp=Shp()) and not tg.textos
    monkeypatch.setenv("BUSCA_PUBLICA", "1")
    assert bp.atender(msg, tg, ml, e, AGORA, shp=Shp()) and tg.textos[-1][0] == 555 and "achei agora" in tg.textos[-1][1]
    assert bp.atender({"chat": {"id": 555, "type": "private"}, "text": "/start"}, tg, ml, e, AGORA) and "Me diga o que você procura" in tg.textos[-1][1]
    assert not bp.atender({"chat": {"id": -100, "type": "group"}, "text": "fralda"}, tg, ml, e, AGORA)
    for _ in range(6):
        bp.atender(msg, tg, ml, e, AGORA, shp=Shp())
    assert "várias buscas" in tg.textos[-1][1] and "555" not in json.dumps(e["buscas"])       # limite por hora, sem guardar o número


def test_produto_para_animais_fica_de_fora():
    from bot.filtros import fora_da_faixa
    from bot import busca_publica as bp
    assert fora_da_faixa("Newpet Fralda Descartável para Cachorra Fêmea Anti-Vazamento Cuidado do Cio", "", "infantil") == "produto para animais"
    assert fora_da_faixa("Cachorro de Pelúcia Infantil 30cm", "brinquedo") is None
    assert fora_da_faixa("Patrulha Canina Boneco Chase", "brinquedo") is None
    assert bp._no_comeco("LEGO Classic Caixa Média", ["lego"])
    assert not bp._no_comeco("Kit 5/10 Saquinho Organizador Envelope De Brinquedo Quebra Cabeça Lego", ["lego"])


def test_pagina_da_fila_mostra_o_que_saiu_o_que_espera_e_o_que_ficou_de_fora():
    from bot import fila_pagina as fp

    agora = AGORA.replace(hour=14, minute=0)
    hoje = agora.date().isoformat()
    e = est.novo()
    e["posts_dia"] = {"dia": hoje, "itens": [
        {"id": "MLB1", "loja": "ml", "titulo": "Fralda Pampers G", "preco": 89.9, "hora": "12:10", "link": "https://meli.la/a",
         "link_wa": "https://meli.la/a", "fonte": "babypromokids", "selo": 20, "cupom": True},
        {"id": "S2", "loja": "shopee", "titulo": "Mochila <b>infantil</b>", "preco": 59.0, "hora": "12:40",
         "link": "https://s.shopee.com.br/t", "link_wa": "https://s.shopee.com.br/w"},
        {"id": "MLB3", "loja": "ml", "titulo": "Banheira dobrável", "preco": 120.0, "hora": "13:30", "link": "https://meli.la/c",
         "link_wa": "https://meli.la/c"},
        {"id": "MLB4", "loja": "ml", "titulo": "Carrinho de boneca", "preco": 70.0, "link": "https://meli.la/d"},
    ]}
    e["fila_link"] = {"total": 40, "itens": [{"id": "MLB9", "titulo": "Cadeirinha", "preco": 300.0, "desconto": .25,
                                              "espelho": True, "no_lote": True}]}
    e["lote"] = {"dia": hoje, "ids": ["MLB9"], "urls": ["u"]}
    wa = {"dia": hoje, "enviados": 3, "max_dia": 10, "intervalo_min": 25, "conectado": True, "ultima_loja": "ml",
          "ultimo": agora.replace(hour=13, minute=50).isoformat(),
          "historico": {"dia": hoje, "itens": [
              {"h": agora.replace(hour=12, minute=30).isoformat(), "n": "Fralda Pampers G", "l": "ml", "r": "enviado", "k": "https://meli.la/a"},
              {"h": agora.replace(hour=13, minute=0).isoformat(), "n": "Mochila", "l": "shopee", "r": "venceu", "k": "https://s.shopee.com.br/w"},
              {"h": agora.replace(hour=9, minute=5).isoformat(), "n": "🎟️ Cupons de hoje", "l": "ml", "r": "enviado", "k": None}]}}
    fila = [{"arquivo": "2.json", "nome": "Banheira dobrável", "loja": "ml", "pontos": .3,
             "criado": agora.replace(hour=13, minute=30).isoformat(), "link": "https://meli.la/c"},
            {"arquivo": "1.json", "nome": "Kit body", "loja": "shopee", "pontos": .1,
             "criado": agora.replace(hour=11, minute=20).isoformat(), "link": "https://s.shopee.com.br/z"}]
    h = fp.gerar_html(e, wa, fila, agora)
    assert "No grupo às 12:30" in h and "Não foi ao grupo: esperou mais de 3 h" in h and "Na fila do grupo" in h
    assert "Sem registro no grupo" in h                      # MLB4 nunca entrou na fila
    assert "copiada de @babypromokids" in h and "menor preço em 20 dias" in h and "com cupom" in h
    assert "Mochila &lt;b&gt;infantil&lt;/b&gt;" in h          # título escapado
    assert "Cupons, avisos e resumos no grupo hoje" in h and "🎟️ Cupons de hoje" in h
    assert "No lote enviado" in h and "E mais 39 na sequência" in h and "esperando a sua resposta" in h
    assert "meli.la" not in h and "s.shopee.com.br" not in h  # nenhum link de afiliado na página
    assert 'content="noindex' in h
    # previsão: a outra loja (Shopee) sairia primeiro às 14:15, mas vence às 14:20 → sai; a Banheira fica para 14:40
    prev = {i["nome"]: i["previsao"] for i in fp.prever(fila, wa, agora)}
    assert prev["Kit body"] == ("espera", "previsão 14:15") and prev["Banheira dobrável"] == ("espera", "previsão 14:40")
    # limite do dia atingido: nada mais sai e a página avisa
    wa["enviados"] = 10
    assert all(i["previsao"][0] == "fora" for i in fp.prever(fila, wa, agora))
    assert "já recebeu os 10 posts de hoje" in fp.gerar_html(e, wa, fila, agora)
    # aviso (cupom) passa na frente; item que venceria antes da vez fica marcado
    wa["enviados"] = 3
    fila2 = fila + [{"arquivo": "3.json", "nome": "Cupons", "loja": "ml", "pontos": 9.0, "criado": agora.isoformat(), "link": None}]
    ordem = [i["nome"] for i in fp.ordem_de_saida(fila2, "ml")]
    assert ordem[0] == "Cupons" and set(ordem[1:]) == {"Kit body", "Banheira dobrável"}
    prev2 = {i["nome"]: i["previsao"] for i in fp.prever(fila2, wa, agora)}
    assert prev2["Cupons"] == ("espera", "previsão 14:15") and prev2["Kit body"][0] == "fora"  # 14:40 > vence 14:20


def test_pagina_da_fila_vazia_e_publicar(tmp_path):
    from bot import fila_pagina as fp

    e = est.novo()
    h = fp.gerar_html(e, {}, [], AGORA)
    assert "Nada esperando agora" in h and "Nenhuma oferta saiu hoje ainda" in h and "Nenhum produto esperando link" in h
    arq = tmp_path / "docs" / "fila.html"
    assert fp.publicar(e, AGORA, arquivo=arq, arquivo_wa=tmp_path / "nao_existe.json", itens=[]) is True
    assert "Fila do Chocalho" in arq.read_text(encoding="utf-8")


def test_resumo_da_fila_de_links_e_hora_do_post():
    from types import SimpleNamespace as N
    from bot import lote, resumos

    e = est.novo()
    from bot.ofertas import Oferta

    a = Oferta("MLB1", "Cadeirinha para carro", 300.0, 400.0, .25, None, False, "https://www.mercadolivre.com.br/p/MLB1", None, "passeio")
    b = Oferta("MLB2", "Banheira de bebê", 100.0, 166.0, .40, None, False, "https://www.mercadolivre.com.br/p/MLB2", None, "higiene")
    c = Oferta("MLB3", "Já tem link", 50.0, 71.0, .30, None, False, "https://meli.la/x", None, "higiene")
    e["links"]["MLB3"] = "https://meli.la/x"
    e["lote"] = {"dia": AGORA.date().isoformat(), "ids": ["MLB2"], "urls": ["u"]}
    r = lote.resumo_fila(e, [(a, "MLB10"), (b, "MLB20"), (c, "MLB30"), (a, "MLB10")], AGORA)
    assert r["total"] == 2 and {i["id"] for i in r["itens"]} == {"MLB1", "MLB2"}
    assert next(i for i in r["itens"] if i["id"] == "MLB2")["no_lote"] is True
    o = N(id="MLB1", titulo="Cadeirinha", preco=300.0, preco_de=400.0, link="https://meli.la/a", imagem=None, categoria="passeio",
          cupom={"codigo": "X"})
    resumos.registrar(e, o, AGORA.replace(hour=9, minute=7), "ml")
    assert e["posts_dia"]["itens"][0]["hora"] == "09:07" and e["posts_dia"]["itens"][0]["cupom"] is True


def test_pagina_da_fila_com_intervalo_sorteado_e_cota_do_dia():
    from bot import fila_pagina as fp

    agora = AGORA.replace(hour=9, minute=0)
    hoje = agora.date().isoformat()
    assert [fp.cota_ate(10, agora.replace(hour=h)) for h in (7, 9, 12, 18, 22)] == [1, 2, 4, 7, 10]
    wa = {"dia": hoje, "enviados": 2, "max_dia": 10, "intervalo_min": 4, "intervalo_max": 13, "ultima_loja": "ml",
          "proximo_em": agora.replace(minute=5).isoformat()}
    fila = [{"arquivo": "1", "nome": "Body", "loja": "shopee", "pontos": .2, "criado": agora.isoformat(), "link": None}]
    # às 9h já saíram 2 de 2 permitidos até agora: o 3º só é liberado depois das 10h12
    assert fp.prever(fila, wa, agora)[0]["previsao"] == ("espera", "previsão 10:20")
    assert "4 a 13 min, espalhados pelo dia" in fp.gerar_html(est.novo(), wa, fila, agora)


def test_fralda_geriatrica_fica_de_fora():
    from bot.filtros import motivo_bloqueio
    for t in ("Fralda Geriátrica Usefral Hiper G 50 Unidades", "Kit 32 Fraldas Geriátricas Unissex ConfortMaster Pants",
              "Fralda Adulto Tena Pants Noturna", "Absorvente para incontinência urinária"):
        assert motivo_bloqueio(t), t
    for t in ("Fralda Pampers Confort Sec G 128un", "Fralda Huggies Máxima Proteção Tamanho G", "Fralda Turma da Mônica Baby"):
        assert motivo_bloqueio(t) is None, t


def test_recarga_do_chip(monkeypatch):
    from bot import comandos

    e = est.novo()
    cfg = cfg_cmd()
    assert "16/11/2026" not in comandos.registrar_recarga("recarga 31/02", e, AGORA)
    r = comandos.registrar_recarga("recarga 20/08", e, AGORA)
    assert e["chip_recarga"]["dia"] == f"{AGORA.year}-08-20" and "Aviso você com 75 e 85 dias" in r
    tg = TGCmd()
    assert comandos.lembrar_recarga(tg, cfg, e, AGORA.replace(month=11, day=1)) is False   # 73 dias
    assert comandos.lembrar_recarga(tg, cfg, e, AGORA.replace(month=11, day=3)) is True    # 75 dias
    assert comandos.lembrar_recarga(tg, cfg, e, AGORA.replace(month=11, day=4)) is False   # já avisou nesse marco
    assert comandos.lembrar_recarga(tg, cfg, e, AGORA.replace(month=11, day=13)) is True   # 85 dias
    assert comandos.registrar_recarga("recarga plano", e, AGORA).startswith("Anotado: o chip")
    assert comandos.lembrar_recarga(tg, cfg, e, AGORA.replace(month=12, day=30)) is False
    assert comandos.registrar_recarga("recarga 20/12", e, AGORA.replace(month=11, day=16))  # data futura = ano passado
    assert e["chip_recarga"]["dia"].endswith("-12-20") and e["chip_recarga"]["dia"] < AGORA.date().isoformat()


def test_whatsapp_confere_o_preco_da_fila(monkeypatch, tmp_path):
    from types import SimpleNamespace as N
    from bot import fila_pagina, whatsapp
    from bot.mercadolivre import InfoProduto

    monkeypatch.setenv("WA_FILA", str(tmp_path))
    ofertas = {"MLB1": 100.0, "MLB2": 100.0, "MLB3": 100.0, "SHP7": 50.0}
    for pid, preco in ofertas.items():
        o = N(id=pid, titulo=pid, preco=preco, preco_de=None, imagem=None, preco_normal=None)
        whatsapp.enfileirar_oferta(o, f"oferta https://x.com/{pid}", AGORA, loja="shopee" if pid.startswith("SHP") else "ml")
    whatsapp.enfileirar("cupom do dia", None, AGORA)  # aviso: não tem preço para conferir

    class ML:
        def catalogo(self, pid, titulo=None, imagem=None):
            preco = {"MLB1": 101.0, "MLB2": 110.0, "MLB3": None}[pid]
            return InfoProduto(pid, "t", preco, None, None, preco is not None)

    class Shp:
        def item(self, item_id):
            assert item_id == 7
            return N(preco=45.0)

    e = est.novo()
    assert whatsapp.conferir_fila(e, AGORA, ML(), Shp()) == 2          # MLB2 subiu 10%, MLB3 acabou
    sobrou = sorted(json.loads(f.read_text())["texto"] for f in tmp_path.glob("*.json"))
    assert sobrou == ["cupom do dia", "oferta https://x.com/MLB1", "oferta https://x.com/SHP7"]
    assert {i["r"] for i in e["wa_conferidos"]["itens"]} == {"subiu", "acabou"}
    # a página da fila mostra o motivo
    e["posts_dia"] = {"dia": AGORA.date().isoformat(), "itens": [
        {"loja": "ml", "titulo": "Dois", "preco": 100.0, "link": "https://x.com/MLB2", "link_wa": "https://x.com/MLB2"}]}
    assert "o preço subiu enquanto esperava" in fila_pagina.gerar_html(e, {}, [], AGORA)


def test_frete_gratis_e_full_no_post():
    from types import SimpleNamespace as N
    from bot import lote, main, mensagens
    from bot.mercadolivre import InfoProduto, entrega

    assert entrega({"shipping": {"free_shipping": True, "logistic_type": "fulfillment"}}) == (True, True)
    assert entrega({"shipping": {"free_shipping": False, "logistic_type": "xd_drop_off"}}) == (False, False)
    assert entrega({}) == (False, False)
    e = est.novo()
    e["links"]["MLB1"] = "https://meli.la/a"
    e.setdefault("links_item", {})["MLB1"] = "MLB10"
    info = InfoProduto("MLB1", "Banheira", 80.0, 100.0, None, True, "MLB20",
                       ativos={"MLB10": (90.0, 120.0), "MLB20": (80.0, 100.0)},
                       envio={"MLB10": (True, True), "MLB20": (False, False)})
    assert lote.conferir_anuncio(e, "MLB1", info) and info.frete == (True, True) and info.preco == 90.0
    o = N(id="MLB1", titulo="Banheira", preco=90.0, preco_de=120.0, desconto=.25, link="https://meli.la/a",
          categoria="higiene", imagem=None)
    main._com_frete(o, info)
    assert "🚚 Frete grátis · ⚡ Full (entrega rápida)" in mensagens.montar_telegram(o)
    o2 = N(**{**vars(o), "frete_gratis": True, "full": False})
    texto = mensagens.montar_whatsapp(o2)
    assert "🚚 Frete grátis" in texto and "Full" not in texto
    o3 = N(**{**vars(o), "frete_gratis": False, "full": False})
    assert "Frete" not in mensagens.montar_whatsapp(o3)


def test_radar_do_grupo_na_pagina_de_numeros():
    from bot import numeros

    hoje = AGORA.date().isoformat()
    velho = (AGORA.date() - timedelta(days=9)).isoformat()
    radar = {hoje: {"19": [3, 0, 5], "10": [0, 2, 1]}, velho: {"19": [50, 0, 0]}}  # 9 dias atrás fica fora
    horas = numeros.radar_horas(radar, AGORA)
    assert horas[19] == [3, 0, 5] and horas[10] == [0, 2, 1] and sum(h[0] for h in horas) == 3
    frase = numeros._frase_radar(horas, radar)
    assert "3 pessoas entraram e 2 saíram" in frase and "faixa das 19h" in frase and "às 10h" in frase
    assert "Para cada 10 que entraram, 7 saíram" in frase and "6 mensagens" in frase
    h = numeros.gerar_html(est.novo(), {"radar": radar, "dia": hoje, "enviados": 1}, AGORA)
    assert "Quem entra e quem sai do grupo" in h and "barra sai" in h and 'aria-current="page"' in h
    assert "fila-4e7a91c3.html" in h and "Ninguém entrou" in numeros._frase_radar(numeros.radar_horas({}, AGORA), {})


def test_carrossel_ganha_cartao_de_grafico_e_tema_black_friday():
    from bot import conteudo

    e = est.novo()
    hoje = AGORA
    # 20 dias a R$ 100 e hoje R$ 70: queda real de 30%
    for k in range(20, 0, -1):
        est.registrar_preco(e, "MLB1", 100.0, hoje - timedelta(days=k))
    est.registrar_preco(e, "MLB1", 70.0, hoje)
    for k in range(20, 0, -1):
        est.registrar_preco(e, "MLB2", 50.0, hoje - timedelta(days=k))
    item_bom = {"id": "MLB1", "preco": 70.0, "titulo": "Banheira", "categoria": "higiene"}
    item_igual = {"id": "MLB2", "preco": 50.0, "titulo": "Body", "categoria": "roupa"}
    assert round(conteudo.queda_real(e, item_bom, hoje), 2) == 0.30 and conteudo.queda_real(e, item_igual, hoje) == 0
    assert conteudo.queda_real(e, {"id": "MLB9", "preco": 1.0}, hoje) == 0  # sem histórico
    ofs = [conteudo._oferta(item_igual), conteudo._oferta(item_bom)]
    cartao = conteudo.cartao_grafico(ofs, e, hoje)
    assert len(cartao) == 1 and cartao[0].size == (1080, 1350)
    assert conteudo._oferta({"id": "SHP5", "preco": 1.0, "titulo": "x"}).loja == "shopee"
    assert conteudo.cartao_grafico([conteudo._oferta(item_igual)], e, hoje) == []  # preço não caiu: sem cartão


def test_aviso_oferta_forte_explica_post_sem_selo():
    from types import SimpleNamespace as N
    from bot import comandos
    e = est.novo()
    e["precos"]["MLB9"] = {"historico": [["2026-11-09", 15.47], ["2026-11-12", 12.73]]}
    agora = datetime.fromisoformat("2026-11-17T12:30-03:00")
    o = N(id="MLB9", selo_dias=None)
    assert "precisa de 14 dias de histórico e este produto tem 8" in comandos.nota_sem_selo(e, o, agora)
    o.selo_dias = 20
    assert comandos.nota_sem_selo(e, o, agora) == ""
    o.selo_dias = None
    e["precos"]["MLB9"]["historico"][0][0] = "2026-10-20"
    assert "não bateu a regra do selo" in comandos.nota_sem_selo(e, o, agora)


def test_rodizio_de_categorias():
    from types import SimpleNamespace as N
    from bot import ofertas
    agora = datetime.fromisoformat("2026-11-17T15:00-03:00")
    e = est.novo()
    itens = [{"categoria": "brinquedo", "titulo": "Boneca"}] * 3 + [{"categoria": "higiene", "titulo": "Shampoo"}] * 4
    e["posts_dia"] = {"dia": "2026-11-17", "itens": itens}
    carrinho = N(titulo="Carrinho de brinquedo controle remoto", categoria="brinquedo")
    pratinho = N(titulo="Pratinho com ventosa", categoria="alimentacao")
    body = N(titulo="Body manga longa bebê", categoria="outros")  # categoria vem do título
    banheira = N(titulo="Banheira dobrável", categoria="higiene")
    ordem = ofertas.equilibrar_categorias([carrinho, banheira, pratinho, body], e, agora)
    # 3 brinquedos em 7 já passa de 30%: brinquedo vai para o fim; alimentação e roupa (em falta) vão na frente
    assert ordem == [pratinho, body, banheira, carrinho]
    # de manhã (poucos posts) o teto ainda não vale
    e["posts_dia"]["itens"] = itens[:2]
    assert ofertas.equilibrar_categorias([carrinho, banheira], e, agora) == [carrinho, banheira]
    # cota cumprida: alimentação volta à ordem normal
    e["posts_dia"]["itens"] = [{"categoria": "alimentacao", "titulo": "Colher"}] * 2
    assert ofertas.equilibrar_categorias([banheira, pratinho], e, agora) == [banheira, pratinho]
    assert ofertas.categoria_efetiva("outros", "Body manga longa bebê") == "roupa"


def test_fila_do_whatsapp_nao_repete_categoria():
    from bot import fila_pagina as fp
    fila = [{"arquivo": "1.json", "nome": "Boneca", "loja": "shopee", "pontos": 0.5, "categoria": "brinquedo"},
            {"arquivo": "2.json", "nome": "Carrinho", "loja": "shopee", "pontos": 0.4, "categoria": "brinquedo"},
            {"arquivo": "3.json", "nome": "Pratinho", "loja": "shopee", "pontos": 0.2, "categoria": "alimentacao"}]
    assert [i["nome"] for i in fp.ordem_de_saida(fila, "ml", "brinquedo")] == ["Pratinho", "Boneca", "Carrinho"]
    assert [i["nome"] for i in fp.ordem_de_saida(fila, "ml", None)] == ["Boneca", "Pratinho", "Carrinho"]


def test_marcar_vai_para_o_whatsapp_com_mencao(tmp_path, monkeypatch):
    import json
    from bot import comandos
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    e = est.novo()
    agora = datetime.fromisoformat("2026-11-17T15:00-03:00")
    assert "Mande <b>marcar</b>" in comandos.tratar_texto("marcar", None, None, e, cfg_cmd(), agora)
    r = comandos.tratar_texto("marcar 🥄 Separei ofertas para a introdução alimentar!", None, None, e, cfg_cmd(), agora)
    assert "todo mundo marcado" in r
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["mencionar"] is True and item["pontos"] >= 9 and item["texto"].startswith("🥄 Separei")
    chamadas = []
    monkeypatch.setattr(comandos, "postar_link",
                        lambda *a, **k: chamadas.append(k) or "✅ Postado: Pratinho — R$ 20,00")
    r = comandos.tratar_texto("marcar https://meli.la/1AbC2dE", None, None, e, cfg_cmd(), agora)
    assert chamadas == [{"mencionar": True}] and "todo mundo marcado" in r
    assert "a próxima só amanhã" in comandos.tratar_texto("marcar oi", None, None, e, cfg_cmd(), agora)
    # ofertas normais nunca vão com menção
    from types import SimpleNamespace as N
    from bot import whatsapp
    for f in tmp_path.glob("*.json"):
        f.unlink()
    o = N(id="MLB1", titulo="Pratinho com ventosa", preco=20.0, preco_de=30.0, desconto=.33, imagem=None,
          categoria="outros", link="https://meli.la/x", cupom=None)
    whatsapp.enfileirar_oferta(o, "texto https://meli.la/x", agora)
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert "mencionar" not in item and item["categoria"] == "alimentacao"


def test_lote_troca_vendedor_vermelho_ou_laranja():
    from types import SimpleNamespace as N
    from bot import lote
    agora = datetime.fromisoformat("2026-11-17T13:30-03:00")

    class ML:
        cores = {1: "1_red", 2: "5_green", 3: "2_orange", 4: None, 5: "3_yellow"}
        consultas = []

        def reputacao(self, sid):
            self.consultas.append(sid)
            return self.cores[sid]

    ml = ML()
    e = est.novo()
    cadeira = N(id="MLB1", titulo="Cadeira de alimentação", preco=300.0, categoria="alimentacao", forca=0.5, desconto=.3,
                link="x?matt_word=y", preco_de=None)
    febre = N(id="MLB2", titulo="Compressa refrescante", preco=33.0, categoria="higiene", forca=0.4, desconto=.3,
              link="x?matt_word=y", preco_de=None)
    pinico = N(id="MLB3", titulo="Pinico sapinho", preco=23.0, categoria="higiene", forca=0.3, desconto=.3,
               link="x?matt_word=y", preco_de=None)
    infos = {
        # vermelho → troca pelo verde até 5% mais caro
        "MLB1": N(ativos={"MLBa": (300.0, None), "MLBb": (310.0, None)}, vendedores={"MLBa": 1, "MLBb": 2}),
        # laranja e a alternativa é 20% mais cara → fica de fora
        "MLB2": N(ativos={"MLBc": (33.0, None), "MLBd": (40.0, None)}, vendedores={"MLBc": 3, "MLBd": 2}),
        # sem cor (conta nova) entra normalmente
        "MLB3": N(ativos={"MLBe": (23.0, None)}, vendedores={"MLBe": 4}),
    }
    sem_link = [(cadeira, "MLBa"), (febre, "MLBc"), (pinico, "MLBe")]
    urls = lote.montar_lote(e, sem_link, 10, agora, ml, infos, log=lambda m: None)
    assert e["lote"]["ids"] == ["MLB1", "MLB3"]
    assert urls == [lote.url_linkbuilder("MLBb"), lote.url_linkbuilder("MLBe")]
    # cor fica guardada: refazer o lote não consulta de novo
    n = len(ml.consultas)
    e["lote"] = None
    lote.montar_lote(e, sem_link, 10, agora, ml, infos, log=lambda m: None)
    assert len(ml.consultas) == n
    # falha na consulta não barra ninguém
    class MLQuebrado:
        def reputacao(self, sid):
            raise RuntimeError("fora do ar")
    e2 = est.novo()
    lote.montar_lote(e2, sem_link, 10, agora, MLQuebrado(), infos, log=lambda m: None)
    assert e2["lote"]["ids"] == ["MLB1", "MLB2", "MLB3"]


def test_refaz_o_lote_de_17_11_uma_vez():
    e = est.novo()
    e["lote"] = {"dia": "2026-11-17", "ids": ["MLB62213727", "MLB26414752"], "urls": ["a", "b"]}
    e["lotes_dia"] = {"2026-11-17": 1}
    est.refazer_lote_17_11(e)
    assert e["lote"] is None and e["lotes_dia"] == {"2026-11-17": 0}
    e["lote"] = {"dia": "2026-11-17", "ids": ["MLB99"], "urls": ["c"]}
    est.refazer_lote_17_11(e)
    assert e["lote"]["ids"] == ["MLB99"]  # lote novo não é mexido


def test_filtros_fora_do_nicho_17_11():
    from bot.filtros import fora_da_faixa
    assert fora_da_faixa("Kit 10 Cadeiras Iso Fixa Escritorio, Escola, Igreja, Cozinha", "outros")
    assert fora_da_faixa("Protetor de Seios Silicone Ultra Fino Fita Up", "outros")
    assert fora_da_faixa("Cadeira de Escritório Infantil Gamer", "outros") is None
    assert fora_da_faixa("Pomada para Cuidado dos Seios com Lanolina HPA Lansinoh 30g", "outros") is None


def test_previa_com_marca_no_whatsapp(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace as N
    from PIL import Image
    from bot import arte, whatsapp
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    agora = datetime.fromisoformat("2026-11-17T15:00-03:00")
    o = N(id="MLB1", titulo="Fralda Pampers Confort Sec G 94 Unidades", preco=99.0, preco_de=130.0, desconto=.24,
          imagem="https://http2.mlstatic.com/x.jpg", categoria="outros", link="https://meli.la/x", cupom=None)
    # desligado (padrão até aprovar): prévia com a foto do anúncio, como antes
    monkeypatch.delenv("PREVIA_MARCA", raising=False)
    whatsapp.enfileirar_oferta(o, "texto https://meli.la/x", agora)
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["preview"]["imagem"] == o.imagem and item["preview"]["titulo"] == o.titulo
    for f in tmp_path.iterdir():
        f.unlink()
    # ligado: cartão com a marca vira a imagem da prévia (arquivo na fila, apagado junto com o item)
    monkeypatch.setenv("PREVIA_MARCA", "1")
    monkeypatch.setattr(arte, "baixar_foto", lambda url, session=None: Image.new("RGBA", (400, 400), (255, 255, 255, 255)))
    whatsapp.enfileirar_oferta(o, "texto https://meli.la/x", agora)
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["preview"]["imagem"] == item["imagem"] and item["imagem"].endswith(".png")
    assert item["preview"]["titulo"] == o.titulo  # título sem mexer (decisão de 17/11)
    assert Image.open(item["imagem"]).size == (1080, 1080)
    # foto não baixou: segue com a foto do anúncio
    for f in tmp_path.iterdir():
        f.unlink()
    monkeypatch.setattr(arte, "baixar_foto", lambda url, session=None: None)
    whatsapp.enfileirar_oferta(o, "texto https://meli.la/x", agora)
    item = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert item["preview"]["imagem"] == o.imagem


def test_repeticao_compara_com_o_menor_preco_ja_postado():
    """Caso real (Mini Brands, 06 a 17/11): variações a R$ 38 e R$ 76 se alternavam e cada volta contava como 'baixou'."""
    from bot import comandos, estado as est
    from types import SimpleNamespace

    e = est.novo()
    e["posts_hist"] = []
    t0 = AGORA - timedelta(days=10)
    titulo = "Kit 3 Bolas Surpresa Cápsula Mini Brands Hc-3006 Azul"
    est.anotar_post(e, "MLB1", 38.32, t0, titulo)
    est.anotar_post(e, "MLB2", 76.62, t0 + timedelta(days=2), titulo.replace("Azul", "Rosa"))
    r = est.checar_repeticao(e, "MLB3", titulo, 37.36, AGORA, dias=14)
    assert r["bloqueado"] and r["menor"] == 38.32 and r["vezes"] == 2   # antes passava (51% abaixo do último post)
    r = est.checar_repeticao(e, "MLB1", titulo, 34.0, AGORA, dias=14)
    assert not r["bloqueado"] and r["queda"] >= 0.10 and not r["mesmo_anuncio"]  # o último post foi o MLB2
    assert est.checar_repeticao(e, "MLB1", titulo, 30.0, AGORA, dias=7) is None   # fora do prazo
    assert est.checar_repeticao(e, "MLB9", "Mochila Escolar Dinossauro", 10.0, AGORA, 14) is None
    # o aviso para você diz quando saiu e por quê voltou
    txt = comandos.texto_repeticao(r)
    assert "por R$ 76,62" in txt and "abaixo do menor preço com que saiu (R$ 38,32)" in txt and "outro anúncio" in txt
    tg = TGCmd()
    o = SimpleNamespace(titulo=titulo, preco=34.0, repeticao=r)
    assert comandos.avisar_repeticao(tg, cfg_cmd(), o, "ml") is True
    assert comandos.avisar_repeticao(tg, cfg_cmd(), SimpleNamespace(titulo="x", preco=1.0, repeticao=None), "ml") is False
    # a anotação guarda só os últimos 45 dias e o post entra na conta pelo registrar_post
    est.anotar_post(e, "MLB7", 5.0, AGORA + timedelta(days=50), "Outro")
    assert [x[0] for x in e["posts_hist"]] == ["MLB7"]


def test_estado_carrega_historico_inicial_de_posts(tmp_path):
    from bot import estado as est

    (tmp_path / "posts_hist_inicial.json").write_text('[["MLB1","2026-11-06T11:05-03:00",19.97,"Trava"]]')
    (tmp_path / "estado.json").write_text("{}")
    e = est.carregar(str(tmp_path / "estado.json"))
    assert e["posts_hist"] == [["MLB1", "2026-11-06T11:05-03:00", 19.97, "Trava"]]


def test_acessorio_nao_conta_como_item_de_reposicao():
    from bot import ofertas
    for t in ["Trocador De Fralda Bebê Impermeável Dobrável", "Lixeira Para Fraldas Rister Baby 10l",
              "Cesto Para Bebes Porta Roupa Fraldas Organizador", "Pano de Boca Kit 6 Unidades Paninho Fralda de Bebe",
              "Kit 30 Caixas Massinha de Modelar + 30 Bolha de Sabão + 30 Cortador Forminha Infantil",
              "Lança Bolhas Sabão Automático Brinquedo Infantil", "Viseira Proteção Banho Bebê Anti Shampoo",
              "Mordedor para Bebê Silicone Massageador Escovinha Banana Escova Dentes"]:
        assert ofertas.reposicao(t) is None, t
        assert ofertas.limite_por_dia(t) == 1, t
    assert ofertas.reposicao("Fralda Pampers Confort Sec Tamanho G, 92 Un") == "fralda"
    assert ofertas.reposicao("Sabão Líquido para Roupas Delicadas Bebê Lavanda 3,8 Litros") == "roupa de bebe (lavar)"
    assert ofertas.reposicao("Escova de Dente Infantil Colgate Tandy 2 unidades") == "higiene bucal"


def test_itens_de_reposicao_repetem_mais():
    """Fralda, lenço, higiene (aprovado em 17/11): até 8 fraldas e 5 de cada outro item por dia; marca ou tamanho
    diferente é outro produto; o mesmo item volta em 3 dias."""
    from collections import Counter

    from bot import ofertas, estado as est

    assert ofertas.reposicao("Fralda Pampers Confort Sec Tamanho G 92 Un") == "fralda"
    assert ofertas.reposicao("Fralda de Pano Ecológica Reutilizável") is None
    assert ofertas.reposicao("Protetor Solar Infantil Sundown Kids FPS 50 120ml") == "protetor solar"
    assert ofertas.reposicao("Berço Portátil Infantil") is None
    assert ofertas.limite_por_dia("Fralda Huggies G") == 8 and ofertas.limite_por_dia("Lenço Umedecido Huggies") == 5
    assert ofertas.limite_por_dia("Babá Eletrônica") == 1
    c = Counter({"fralda": 7, "baba eletronica": 1})
    assert ofertas.cabe_no_dia(c, "Fralda Huggies XG") and not ofertas.cabe_no_dia(Counter({"fralda": 8}), "Fralda Huggies XG")
    assert not ofertas.cabe_no_dia(c, "Babá Eletrônica Baby Monitor")
    g92 = "Fralda Pampers Confort Sec Tamanho G 92 Un"
    assert ofertas.mesmo_item_reposicao(g92, "Fralda Pampers Confort Sec G 92 unidades")
    assert not ofertas.mesmo_item_reposicao(g92, "Fralda Pampers Confort Sec Tamanho XG 80 Un")   # outro tamanho
    assert not ofertas.mesmo_item_reposicao(g92, "Fralda Huggies Supreme Care G 92 Unidades")     # outra marca
    assert not ofertas.mesmo_item_reposicao("Lenço Umedecido Pampers Aloe 48 un", "Lenço Umedecido Huggies Puro 48 un")

    e = est.novo()
    e["posts_hist"] = []
    est.anotar_post(e, "MLB1", 90.0, AGORA - timedelta(hours=5), g92)
    # outro tamanho e outra marca saem no mesmo dia
    assert est.checar_repeticao(e, "MLB2", "Fralda Pampers Confort Sec Tamanho XG 80 Un", 95.0, AGORA, 4) is None
    assert est.checar_repeticao(e, "MLB3", "Fralda Huggies Supreme Care G 92 Unidades", 95.0, AGORA, 4) is None
    # o mesmo item só volta depois de 3 dias (ou 5% abaixo do menor preço com que saiu)
    assert est.checar_repeticao(e, "MLB4", "Fralda Pampers Confort Sec G 92 unidades", 90.0, AGORA, 4)["bloqueado"]
    assert not est.checar_repeticao(e, "MLB4", "Fralda Pampers Confort Sec G 92 unidades", 85.0, AGORA, 4)["bloqueado"]
    assert est.checar_repeticao(e, "MLB1", g92, 90.0, AGORA + timedelta(days=3), 4) is None
    # contagem do dia vem do histórico de posts
    hoje = ofertas.contar_tipos_do_dia(e, AGORA)
    assert hoje["fralda"] == 1


def test_comparar_titulos_reconhece_o_mesmo_produto():
    from bot.ofertas import comparar_titulos, parecido
    assert parecido("Kit Brinquedo Pato Dançante e Caranguejo Fujão Infantil com Música Luz Movimento Educativo",
                    "Pato Dançante Musical + Caranguejo Fujão Interativo Luz Som Movimento Brinquedo Bebê Infantil")
    assert parecido("Pelúcia Banguela Fúria da Noite 100cm de Satin Preto para Abraçar",
                    "Xuxão Apoio Urso Banguela Fúria Da Noite Gigante 100cm Pelúcia Preto")
    assert parecido("Kit 8 peças Mordedor para Bebe Sensorial Macio com Chocalho",
                    "Kit Chocalho Bebe E Mordedores 8 Peças Estímulo Sensorial Brinquedo")
    # medida, quantidade ou modelo diferente = outro produto
    assert not parecido("Pelúcia Banguela Fúria da Noite 100cm de Satin", "Pelucia Banguela Fúria Da Noite 25cm Fofo")
    assert not parecido("Kit 30 Caixas Massinha de Modelar + 30 Bolha de Sabão", "Kit 10 Caixas Massinha Modelar + 10 Bolha Sabão")
    assert not parecido("Bicicleta Infantil Aro 12 Nathor Menina", "Bicicleta Infantil Aro 16 Nathor Menina")
    assert not parecido("Boneco Pelúcia Chase Patrulha Canina 1328 Sunny", "Sunny Boneco Patrulha Canina 1342 Skye")
    # produtos diferentes com palavras parecidas
    assert not parecido("Kit 3 Bolas Surpresa Mini Brands", "Mini Geladeira Mini brands Brinquedo Infantil Minis + 2 Cap Surpresa")
    assert not parecido("Pinico Troninho Infantil Desfralde Buba", "Banheira Infantil Dobrável Buba")
    assert comparar_titulos("Tapete De Atividades Para Bebê Piano Musical", "Tapete De Atividades Musical Bebê Piano Rosa")["igual"]


def test_mesma_foto_conta_como_o_mesmo_produto(monkeypatch):
    from PIL import Image, ImageDraw

    from bot import foto
    monkeypatch.setenv("FOTO_IGUAL", "1")
    agora = datetime(2026, 11, 21, 15, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))

    def desenho(desloca=0, outro=False):
        img = Image.new("RGB", (400, 400), "white")
        d = ImageDraw.Draw(img)
        if outro:
            d.rectangle((40, 250, 360, 380), fill="navy")
            d.ellipse((150, 20, 250, 120), fill="orange")
        else:
            d.ellipse((60 + desloca, 60, 340 + desloca, 340), fill="red")
            d.rectangle((150 + desloca, 150, 250 + desloca, 380), fill="green")
        return img

    a, b, c = foto.impressao(desenho()), foto.impressao(desenho().resize((800, 800))), foto.impressao(desenho(outro=True))
    assert foto.distancia(a, b) <= foto.IGUAL
    assert foto.distancia(a, c) > foto.PARECIDA
    hashes = {"http://f/a.jpg": a, "http://f/b.jpg": b, "http://f/c.jpg": c}
    monkeypatch.setattr(foto, "baixar", lambda url, session=None: hashes.get(url))
    estado = est.novo_estado() if hasattr(est, "novo_estado") else {"postados": {}, "contagem_dia": {}}
    estado["posts_hist"] = [["MLB1", (agora - timedelta(days=2)).isoformat(timespec="minutes"), 100.0,
                             "Kit Brinquedo Pato Dançante e Caranguejo"]]
    foto.da_oferta(estado, "MLB1", "http://f/a.jpg", agora)
    # outro anúncio, título bem diferente, mesma foto: é repetição (e não baixou 5%)
    rep = foto.checar(estado, "SHP9", "Combo Patoguejo Ligeiro", 99.0, "http://f/b.jpg", agora, 6, log=lambda m: None)
    assert rep and rep["bloqueado"] and rep["pela_foto"]
    # foto diferente: não é repetição
    assert foto.checar(estado, "SHP8", "Combo Patoguejo Ligeiro", 99.0, "http://f/c.jpg", agora, 6, log=lambda m: None) is None
    # mais barato 5%: pode voltar
    rep = foto.checar(estado, "SHP7", "Combo Patoguejo Ligeiro", 90.0, "http://f/b.jpg", agora, 6, log=lambda m: None)
    assert rep and not rep["bloqueado"]


def test_item_de_idoso_e_marmita_sem_sinal_infantil_fica_de_fora():
    from bot.filtros import fora_da_faixa
    assert fora_da_faixa("LMKB Grade Proteção Cama Idoso E Barra Apoio Dobrável Para Cama", "outros")
    assert fora_da_faixa("Bolsa Térmica Marmitex Lancheira Lanche Academia Colorida", "outros")
    assert fora_da_faixa("Grade de Proteção Dobrável para Cama de Bebê e Idoso – Drakar", "outros") is None


# ---------- links de afiliado dos carrosséis (21/11) ----------

def test_links_carrossel_pedido_shopee_ml_e_lote(tmp_path):
    from types import SimpleNamespace
    from bot import links_carrossel as lc
    pedidos = tmp_path / "carrosseis.json"
    pedidos.write_text(json.dumps([{"id": "mala", "titulo": "A mala da maternidade", "itens": [
        {"id": "123", "nome": "Saída maternidade"},
        {"id": "MLB1", "nome": "Berço"},
        {"id": "MLB2", "nome": "Poltrona"}]}]))

    class Shp:
        def item(self, i):
            return SimpleNamespace(link_produto=f"https://shopee.com.br/p/{i}", link="padrao")

        def link_curto(self, url, subs):
            assert subs == ["tiktok"]
            return "https://s.shopee.com.br/abc"

    class ML:
        def catalogo(self, pid):
            return SimpleNamespace(item_id="MLB900", disponivel=True)

    tg = TGFalso()
    estado = {"links": {"MLB1": "https://meli.la/um"}}
    agora = datetime(2026, 11, 21, 22, tzinfo=ZoneInfo("America/Sao_Paulo"))
    lc.processar(tg, "admin", estado, ML(), agora, shp=Shp(), caminho=pedidos)
    textos = [t for _, _, t in tg.enviados]
    assert "https://s.shopee.com.br/abc" in textos[0] and "https://meli.la/um" in textos[0]
    assert "falta o link oficial" in textos[0] and "(parcial)" in textos[0]
    assert "Linkbuilder" in textos[1] and estado["lote_extra"]["ids"] == ["MLB2"]
    # não repete
    lc.processar(tg, "admin", estado, ML(), agora, shp=Shp(), caminho=pedidos)
    assert len(tg.enviados) == 2
    # o Leonardo devolve o link: sai a mensagem completa
    from bot import lote
    ok, _ = lote.aplicar_resposta(estado, "https://meli.la/dois")
    assert ok
    lc.processar(tg, "admin", estado, ML(), agora, shp=Shp(), caminho=pedidos)
    final = tg.enviados[-1][2]
    assert "https://meli.la/dois" in final and "parcial" not in final and "falta" not in final
    lc.processar(tg, "admin", estado, ML(), agora, shp=Shp(), caminho=pedidos)
    assert len(tg.enviados) == 3


def test_links_carrossel_do_bot_e_shopee_falha():
    from types import SimpleNamespace
    from bot import links_carrossel as lc
    tg = TGFalso()
    ofs = [SimpleNamespace(titulo="Banheira", link="https://meli.la/x"),
           SimpleNamespace(titulo="Mochila", link="https://s.shopee.com.br/y")]
    lc.do_carrossel(tg, "admin", "Hora do banho", ofs)
    t = tg.enviados[0][2]
    assert t.index("Banheira") < t.index("Mochila") and "https://meli.la/x" in t and "#publi" in t
    assert "não consegui gerar o link da Shopee" in lc.mensagem("x", [("Saída", None, "123")], False)


def test_links_carrossel_refaz_shopee_e_libera_lote_vencido(tmp_path):
    from types import SimpleNamespace
    from bot import links_carrossel as lc
    pedidos = tmp_path / "carrosseis.json"
    pedidos.write_text(json.dumps([{"id": "p", "titulo": "T", "itens": [{"id": "SHPabc", "nome": "Ruim"},
                                                                        {"id": "77", "nome": "Saída"}]}]))

    class Shp:
        ok = False

        def item(self, i):
            if not self.ok:
                raise RuntimeError("fora do ar")
            return SimpleNamespace(link_produto="u", link="l")

        def link_curto(self, url, subs):
            return "https://s.shopee.com.br/z"

    shp, tg = Shp(), TGFalso()
    agora = datetime(2026, 11, 21, 22, tzinfo=ZoneInfo("America/Sao_Paulo"))
    estado = {"lote_extra": {"dia": "2026-11-10", "ids": ["MLB9"], "urls": []}}
    lc.processar(tg, "admin", estado, None, agora, shp=shp, caminho=pedidos)  # id inválido não derruba
    assert estado["lote_extra"] is None  # lote velho liberado
    assert len(tg.enviados) == 1
    lc.processar(tg, "admin", estado, None, agora, shp=shp, caminho=pedidos)
    assert len(tg.enviados) == 1  # nada mudou: não repete
    shp.ok = True
    lc.processar(tg, "admin", estado, None, agora, shp=shp, caminho=pedidos)
    assert len(tg.enviados) == 1  # "SHPabc" nunca vira link: segue parcial, sem mensagem nova
    assert estado["carrosseis_links"]["p"]["itens"][1]["link"] == "https://s.shopee.com.br/z"


def test_pegar_nao_atropela_lote_de_carrossel():
    from bot import busca
    estado = {"busca": {"itens": [{"id": "MLB5", "item_id": "MLB55", "titulo": "x"}]},
              "lote_extra": {"dia": "2026-11-21", "ids": ["MLB1"], "urls": [], "origem": "carrossel"}}
    msg = busca.pegar("1", TGFalso(), estado, None, datetime(2026, 11, 21, tzinfo=ZoneInfo("America/Sao_Paulo")))
    assert "carrossel" in msg and estado["lote_extra"]["ids"] == ["MLB1"]


def test_ml_para_de_insistir_no_403_policyagent():
    from types import SimpleNamespace as N
    from bot.mercadolivre import AcessoNegado, MercadoLivre

    class Sessao:
        chamadas = []

        def get(self, url, params=None, headers=None, timeout=None):
            self.chamadas.append(url)
            if url.endswith("/items"):
                return N(status_code=403, text='{"blocked_by":"PolicyAgent","status":403}', json=lambda: {})
            return N(status_code=200, text="{}", json=lambda: {"name": "Produto", "pictures": []})

    s = Sessao()
    ml = MercadoLivre("tok", session=s)
    for i in range(10):
        try:
            ml.catalogo(f"MLB{i}", "Produto", None)
        except AcessoNegado:
            pass
    assert ml.items_bloqueado
    assert sum(1 for u in s.chamadas if u.endswith("/items")) == 3  # parou depois de 3 recusas seguidas


def test_log_aguenta_saida_cheia(monkeypatch, capsys):
    import builtins
    from bot import main
    tentativas = {"n": 0}
    original = builtins.print

    def print_falho(*a, **k):
        tentativas["n"] += 1
        if tentativas["n"] < 3:
            raise BlockingIOError(11, "write could not complete without blocking")
        original(*a, **k)

    monkeypatch.setattr(builtins, "print", print_falho)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    main.log("linha importante")  # não levanta
    monkeypatch.setattr(builtins, "print", original)
    assert "linha importante" in capsys.readouterr().out and tentativas["n"] == 3


def test_aviso_de_bloqueio_do_ml_uma_vez_por_dia():
    from bot import comandos
    e = est.novo()
    tg = TGCmd()
    agora = datetime.fromisoformat("2026-11-24T14:00-03:00")
    assert comandos.avisar_ml_bloqueado(tg, cfg_cmd(), e, agora, log=lambda m: None)
    assert not comandos.avisar_ml_bloqueado(tg, cfg_cmd(), e, agora, log=lambda m: None)


def test_shopee_copias_tem_cota_propria(monkeypatch, tmp_path):
    """25/11: copiadas dos canais não gastam as 50 da Shopee do bot (e vice-versa)."""
    from bot import shopee_ofertas as so
    monkeypatch.setenv("SHOPEE_ATIVO", "1")
    monkeypatch.setenv("WA_FILA", str(tmp_path))
    monkeypatch.setenv("SHOPEE_MAX_RODADA", "1")
    monkeypatch.setenv("ESPELHO_MAX_RODADA", "1")

    class Shp:
        def buscar(self, termo, **k):
            return [_produto_shopee(id="SHP1", titulo="Mochila Infantil Escolar Dinossauro"),
                    _produto_shopee(id="SHP2", titulo="Quebra Cabeça Infantil Madeira 100 Peças")]

        def link_curto(self, url, subs):
            return f"https://s.shopee.com.br/{subs[0]}"

    class Tg:
        def __init__(self): self.posts = []
        def enviar_oferta(self, chat, legenda, imagem=None): self.posts.append(legenda)
        def enviar_texto(self, *a, **k): pass

    class Cfg:
        hora_inicio, hora_fim, repost_dias, intervalo_min, intervalo_max, canal = 8, 22, 3, 0, 0, "@c"
        admin_chat = ""

    e = est.novo()
    e["espelho"] = {"shopee": {"SHP2": {"ate": "2026-12-31T00:00", "fonte": "canalx"}}, "ml": {}, "fontes": {},
                    "links": {}, "shopee_titulos": {}}
    monkeypatch.setattr(so, "do_espelho", lambda *a, **k: [])
    agora = AGORA.replace(hour=20)
    feitas = so.rodar(Cfg, Tg(), e, agora, rng=random.Random(1), shp=Shp(), log=lambda m: None)
    # 1 vaga para as nossas e 1 para as copiadas: as duas saem na mesma rodada
    assert sorted(o.id for o in feitas) == ["SHP1", "SHP2"]
    h = e["hist_dia"][agora.date().isoformat()]
    assert h["shopee"] == 2 and h["copias"] == 1
    assert so.posts_hoje(e, agora) == 1 and so.posts_hoje(e, agora, copias=True) == 1
    assert len(e["shopee"]["hora"]) == 1 and len(e["shopee"]["hora_copias"]) == 1
    # cota das copiadas acabou: só as nossas seguem (e vice-versa)
    monkeypatch.setenv("ESPELHO_MAX_DIA", "1")
    assert so.vagas_copias(Cfg, e, agora) == 0



def _pagina_canal(produto, item, preco, de=None, rotulo="20% OFF", titulo="Trem De Madeira Com Números"):
    import json as _j
    comps = [{"type": "title", "title": {"text": titulo}},
             {"type": "price", "price": {"current_price": {"value": preco}, "previous_price": {"value": de},
                                         "discount_label": {"text": rotulo}}}]
    card = {"metadata": {"id": item, "product_id": produto}, "components": comps}
    return '<html><script>{"polycards":' + _j.dumps([card]) + '}</script></html>'


def test_espelho_le_o_preco_na_pagina_do_outro_canal(monkeypatch):
    """25/11: com a API do ML sem preço, a cópia usa o preço do cartão da página do link do outro canal."""
    from bot import espelho
    e = est.novo()
    monkeypatch.setenv("FONTES_OFERTAS_TG", "@canal")
    msg = "Trem de madeira com números\nhttps://meli.la/outro1"
    pagina = _pagina_canal("MLB2106", "MLB7361", 33.57, 56.9, "41% OFF")
    n = espelho.coletar(None, e, AGORA, log=lambda m: None, ler=lambda l: [[(1, msg)]],
                        ler_pagina_url=lambda u, s=None: ("https://www.mercadolivre.com.br/social/canal",
                                                          espelho.ler_cartao(pagina)))
    assert n == 1
    reg = e["espelho"]["ml"]["MLB2106"]
    assert reg["pagina"]["item"] == "MLB7361" and reg["pagina"]["preco"] == 33.57 and reg["pagina"]["url"] == "https://meli.la/outro1"
    info = espelho.info_pagina(e, "MLB2106")
    assert info.preco == 33.57 and info.preco_original == 56.9 and info.item_id == "MLB7361"
    assert info.ativos == {"MLB7361": (33.57, 56.9)}
    # preço "no Pix" não serve (o post não mostra Pix) e cartão sem catálogo também não
    assert not espelho._pagina_util(espelho.ler_cartao(_pagina_canal("MLB1", "MLB2", 10.0, 20.0, "39% OFF no Pix")))
    assert not espelho._pagina_util(espelho.ler_cartao(_pagina_canal(None, "MLB2", 10.0, 20.0)))


def test_espelho_rele_a_pagina_antes_de_postar():
    from bot import espelho
    e = est.novo()
    espelho._estado(e)["ml"]["MLB2106"] = {"ate": "2026-12-31T00:00", "fonte": "canal", "pagina": {
        "item": "MLB7361", "preco": 33.57, "de": 56.9, "rotulo": "41% OFF", "titulo": "Trem", "url": "https://meli.la/outro1",
        "lido": (AGORA - timedelta(hours=3)).isoformat(timespec="minutes")}}
    # subiu: relê e devolve o preço novo (quem decide se ainda é oferta é a avaliação normal)
    info = espelho.reler_pagina(e, "MLB2106", AGORA, ler=lambda u, s=None: (u, espelho.ler_cartao(
        _pagina_canal("MLB2106", "MLB7361", 45.0, 56.9))))
    assert info.preco == 45.0 and e["espelho"]["ml"]["MLB2106"]["pagina"]["lido"] == AGORA.isoformat(timespec="minutes")
    # lido há pouco: não abre de novo
    assert espelho.reler_pagina(e, "MLB2106", AGORA, ler=lambda u, s=None: 1 / 0).preco == 45.0
    # mudou de anúncio ou a página não abriu: não confirma (não posta)
    depois = AGORA + timedelta(hours=2)
    assert espelho.reler_pagina(e, "MLB2106", depois, ler=lambda u, s=None: (u, espelho.ler_cartao(
        _pagina_canal("MLB2106", "MLB999", 30.0)))) is None
    assert espelho.reler_pagina(e, "MLB2106", depois, ler=lambda u, s=None: (u, None)) is None


def test_releitura_abre_a_url_guardada_na_pagina():
    """09/12: reler_pagina abria reg["url"] (não existe) → toda cópia lida há mais de 60 min era pulada."""
    from bot import espelho
    e = est.novo()
    espelho._estado(e)["ml"]["MLB2106"] = {"ate": "2026-12-31T00:00", "fonte": "canal", "pagina": {
        "item": "MLB7361", "preco": 33.57, "de": 56.9, "url": "https://meli.la/outro1",
        "lido": (AGORA - timedelta(hours=3)).isoformat(timespec="minutes")}}
    abertos = []

    def ler(u, s=None, todos=False):
        abertos.append(u)
        return u, espelho.ler_cartao(_pagina_canal("MLB2106", "MLB7361", 30.0, 56.9))
    assert espelho.reler_pagina(e, "MLB2106", AGORA, ler=ler).preco == 30.0
    assert abertos == ["https://meli.la/outro1"]


def _vitrine(*cards):
    import json as _j
    lista = []
    for produto, item, preco, de, titulo in cards:
        comps = [{"type": "title", "title": {"text": titulo}},
                 {"type": "price", "price": {"current_price": {"value": preco}, "previous_price": {"value": de},
                                             "discount_label": {"text": "30% OFF"}}}]
        lista.append({"metadata": {"id": item, "product_id": produto}, "components": comps})
    return '<html><script>{"polycards":' + _j.dumps(lista) + '}</script></html>'


def test_vitrine_de_outro_afiliado_vira_candidato(monkeypatch):
    """09/12: a vitrine social do afiliado (achada pelo link dele) traz ~10 produtos com preço."""
    from bot import espelho
    e = est.novo()
    monkeypatch.setenv("FONTES_OFERTAS_TG", "@canal")
    pag = _pagina_canal("MLB2106", "MLB7361", 33.57, 56.9)
    espelho.coletar(None, e, AGORA, log=lambda m: None, ler=lambda l: [[(1, "Trem\nhttps://meli.la/outro1")]],
                    ler_pagina_url=lambda u, s=None: ("https://www.mercadolivre.com.br/social/fulano?matt=1",
                                                      espelho.ler_cartao(pag)))
    assert e["espelho"]["vitrines"]["fulano"]["fonte"] == "@canal"
    espelho.anotar_vitrine(espelho._estado(e), "https://www.mercadolivre.com.br/social/chocalhodeofertas", "x", AGORA)
    assert "chocalhodeofertas" not in e["espelho"]["vitrines"]  # a do próprio projeto nunca
    monkeypatch.setenv("AFILIADO_MATT_WORD", "leotag")
    espelho.anotar_vitrine(espelho._estado(e), "https://www.mercadolivre.com.br/social/leotag", "x", AGORA)
    assert "leotag" not in e["espelho"]["vitrines"]  # nem a da etiqueta de afiliado do Leonardo
    html = _vitrine(("MLB2106", "MLB9", 20.0, 56.9, "Trem"), ("MLB55", "MLB56", 70.0, 140.0, "Triciclo Infantil"),
                    (None, "MLB57", 10.0, 20.0, "Sem catálogo"))
    lidos = []

    def ler(u, s=None, todos=False):
        lidos.append(u)
        return u, espelho.ler_cartoes(html)
    n = espelho.ler_vitrines(e, AGORA, log=lambda m: None, ler=ler, dormir=lambda s: None)
    assert n == 1 and lidos == ["https://www.mercadolivre.com.br/social/fulano"]
    ml = e["espelho"]["ml"]
    assert ml["MLB55"]["vitrine"] and ml["MLB55"]["pagina"]["preco"] == 70.0 and ml["MLB55"]["fonte"] == "@canal"
    assert "MLB57" not in [p for p in ml]  # sem catálogo não entra
    assert ml["MLB2106"]["pagina"]["item"] == "MLB7361"  # veio pelo link do canal: não troca pelo cartão da vitrine
    assert espelho.da_vitrine(e, "MLB55") and not espelho.da_vitrine(e, "MLB2106")
    # lida há menos de 3 h: não abre de novo
    assert espelho.ler_vitrines(e, AGORA + timedelta(hours=1), ler=lambda *a, **k: 1 / 0) == 0
    assert e["espelho"]["vitrines_dia"][AGORA.date().isoformat()] == {"lidas": 1, "produtos": 1}
    # antes de postar, relê a vitrine e acha o anúncio mesmo que não seja o 1º cartão
    depois = AGORA + timedelta(hours=2)
    info = espelho.reler_pagina(e, "MLB55", depois, ler=lambda u, s=None, todos=False: (u, espelho.ler_cartoes(
        _vitrine(("MLB1", "MLB2", 5.0, 9.0, "Outro"), ("MLB55", "MLB56", 65.0, 140.0, "Triciclo Infantil")))))
    assert info.preco == 65.0
    # sumiu da vitrine: não confirma
    assert espelho.reler_pagina(e, "MLB55", depois + timedelta(hours=2),
                                ler=lambda u, s=None, todos=False: (u, [])) is None
    monkeypatch.setenv("VITRINES", "0")
    assert espelho.ler_vitrines(e, AGORA + timedelta(days=1), ler=lambda *a, **k: 1 / 0) == 0


def test_pagina_do_canal_traz_pix_e_cupom():
    """Formatos reais (25/11): "46% OFF no Pix" com o normal em "outros meios"; cupom com preço ou só percentual."""
    import json as _j
    from types import SimpleNamespace as N
    from bot import espelho

    def pagina(price, promos=None):
        comps = [{"type": "title", "title": {"text": "Loção Hidratante Infantil 473ml"}}, {"type": "price", "price": price}]
        if promos:
            comps.append({"type": "promotions", "promotions": promos})
        card = {"metadata": {"id": "MLB32", "product_id": "MLB21"}, "components": comps}
        return '{"polycards":' + _j.dumps([card]) + "}"

    pix = espelho.ler_cartao(pagina(
        {"previous_price": {"value": 143.9}, "current_price": {"value": 77.27}, "discount_label": {"text": "46% OFF no Pix"},
         "installments": {"text": "ou {price_total} em outros meios",
                          "values": [{"key": "price_total", "type": "price", "price": {"value": 90.91}}]}},
        [{"type": "coupon", "text": "15% OFF com Cupom"}]))
    assert pix["preco"] == 90.91 and pix["pix"] == 77.27 and pix["cupom"] == {"desconto": "15% OFF"}
    assert espelho._pagina_util(pix)
    cup = espelho.ler_cartao(pagina(
        {"previous_price": {"value": 79.99}, "current_price": {"value": 49.33}, "discount_label": {"text": "38% OFF"}},
        [{"type": "coupon", "text": "{1} com Cupom", "values": [{"key": "1", "type": "price", "price": {"value": 39.46}}]}]))
    assert cup["preco"] == 49.33 and cup["pix"] is None and cup["cupom"] == {"preco": 39.46}

    e = est.novo()
    espelho._estado(e)["ml"]["MLB21"] = {"ate": "2026-12-31T00:00", "pagina": {**{k: pix[k] for k in ("item", "preco", "de", "pix", "cupom")}}}
    p, c = espelho.extras_pagina(e, "MLB21", 90.91)
    assert p == 77.27 and c == {"origem": "pagina", "preco": None, "economia": 0.0, "desconto": "15% OFF"}
    espelho._estado(e)["ml"]["MLB21"]["pagina"]["cupom"] = {"preco": 39.46}
    assert espelho.extras_pagina(e, "MLB21", 49.33)[1]["preco"] == 39.46
    # post mostra a linha do Pix e o cupom do anúncio
    o = N(titulo="Loção Hidratante Infantil 473ml", preco=90.91, preco_de=143.9, desconto=.37, categoria="higiene",
          link="https://meli.la/x", preco_pix=77.27,
          cupom={"origem": "pagina", "preco": None, "economia": 0.0, "desconto": "15% OFF"})
    t = mensagens.montar_telegram(o, random.Random(1))
    assert "💠 <b>R$ 77,27</b> no Pix" in t and "Tem cupom de <b>15% OFF</b> no anúncio" in t
    assert "💠 *R$ 77,27* no Pix" in mensagens.montar_whatsapp(o, random.Random(1))


def test_cupom_que_zeraria_o_preco_nao_entra():
    from bot.cupom_oferta import economia, info_do_bloco
    info = info_do_bloco("<b>🎟️ S1Y3OJMASUJ</b> 👉 <b>R$100 OFF</b>\n⭐ Vale para o site todo\n⏰ Válido até 27/11")
    assert economia(90.86, info) == 0.0      # fralda de R$ 90 não sai "por R$ 0,00"
    assert economia(279.0, info) == 0.0      # 36% sem compra mínima conhecida: não usa
    assert economia(600.0, info) == 100.0    # numa compra grande, vale
    com_minimo = info_do_bloco("<b>🎟️ X</b> 👉 <b>R$40 OFF</b>\nCompra mín.: R$99\n⭐ Vale para o site todo")
    assert economia(110.0, com_minimo) == 40.0
    assert economia(70.0, info_do_bloco("<b>🎟️ Y</b> 👉 <b>20% OFF</b>\n⭐ Vale para o site todo")) == 14.0


# --- Nicho (27/11: um código para Chocalho, Moraconchê e os próximos) ---

def test_nicho_padrao_e_chocalho_em_data(monkeypatch):
    from bot import nicho
    monkeypatch.delenv("NICHO", raising=False)
    assert nicho.atual() == "chocalho"
    assert nicho.nome() == "Chocalho"
    assert nicho.relativo("estado.json") == "data/estado.json"
    assert nicho.relativo("wa_sessao.enc") == "data/wa_sessao.enc"


def test_nicho_moraconche_tem_pasta_propria(monkeypatch):
    from bot import nicho
    monkeypatch.setenv("NICHO", "Moraconche")
    assert nicho.atual() == "moraconche"
    assert nicho.nome() == "Moraconchê"
    assert nicho.relativo("estado.json") == "data/moraconche/estado.json"
    assert nicho.relativo("wa_estado.json") == "data/moraconche/wa_estado.json"


def test_nicho_recusa_nome_com_caminho(monkeypatch):
    import pytest
    from bot import nicho
    monkeypatch.setenv("NICHO", "../data")
    with pytest.raises(ValueError):
        nicho.atual()


# --- Moraconchê: filtros e busca da Shopee (29/11) ---

@pytest.mark.parametrize("titulo", [
    "Escorredor de Louça Dobrável de Silicone", "Kit 10 Potes Herméticos de Vidro com Tampa",
    "Mop Giratório com Balde 360", "Organizador de Gaveta Ajustável", "Jogo de Cama Casal 4 Peças 400 Fios",
    "Travesseiro Adulto Nasa Viscoelástico", "Espumador de Leite Elétrico para Café",
    "Liquidificador 3L para Vitamina e Suco", "Mangueira de Jardim com Bico Regulável",
    "Organizador de Brinquedos com 9 Caixas", "Luminária de Mesa LED Recarregável",
    "Bico Para Confeitar Inox Kit 24 Peças", "Pistola com Bico para Mangueira de Jardim", "Leiteira Inox 1,5L",
])
def test_moraconche_aceita_coisas_de_casa(monkeypatch, titulo):
    from bot import filtros
    monkeypatch.setenv("NICHO", "moraconche")
    assert filtros.motivo_bloqueio(titulo) is None, titulo
    assert filtros.fora_da_faixa(titulo, "", "infantil") is None, titulo


@pytest.mark.parametrize("titulo, motivo", [
    ("Mamadeira Anticólica 260ml", "NBCAL"),
    ("Kit Bicos de Mamadeira Ortodônticos", "NBCAL"),
    ("Leite em Pó Infantil 800g", "NBCAL"),
    ("Polivitamínico 60 Cápsulas", "Suplemento"),
    ("Camiseta Básica Masculina Algodão", "não é de casa"),
    ("Fone de Ouvido Bluetooth TWS", "não é de casa"),
    ("Boneca Bebê Reborn", "infantil"),
    ("Kit Maquiagem Completo", "não é de casa"),
    ("Coleira Peitoral para Cachorro", "pet"),
    ("Produto Misterioso Premium", "não parece de casa"),
    ("Bico de Silicone Tamanho 2 para Bebê", "NBCAL"),
    ("Bico Anatômico Látex", "NBCAL"),
    ("Copo de Treinamento com Bico de Silicone", "NBCAL"),
    ("Kit 2 Bicos Copo Garrafa", "NBCAL"),
    ("Leite Materno Armazenador Copo", "NBCAL"),
    ("Leite Pó Integral 800g Copo", "NBCAL"),
    ("Cama para Cachorro Média", "pet"),
    ("Jogo De Chave Catraca Caixa De Ferramentas para Reparo de Carros", "carro"),
    ("Aspirador de Pó Portátil Automotivo", "carro"),
    ("Casa de Boneca de Madeira", "infantil"),
    ("Cama Infantil Bebê Montessoriana", "infantil"),
])
def test_moraconche_barra_o_que_nao_e_de_casa(monkeypatch, titulo, motivo):
    from bot import filtros
    monkeypatch.setenv("NICHO", "moraconche")
    achado = filtros.motivo_bloqueio(titulo) or filtros.fora_da_faixa(titulo, "", "infantil")
    assert achado and motivo in achado, (titulo, achado)


def test_chocalho_continua_barrando_bico_e_leite(monkeypatch):
    from bot import filtros
    monkeypatch.delenv("NICHO", raising=False)
    assert filtros.motivo_bloqueio("Bico de silicone") == "NBCAL: bico"
    assert filtros.motivo_bloqueio("Leiteira de alumínio") is None  # "leite" é palavra inteira
    assert filtros.motivo_bloqueio("Travesseiro adulto") == "Classificação acima de 14 anos"


def test_shopee_moraconche_usa_termos_categorias_e_etiquetas_proprias(monkeypatch):
    from bot import shopee_ofertas as so
    monkeypatch.setenv("NICHO", "moraconche")
    assert "organizador de cozinha" in so._termos()
    assert so._categorias() == []
    assert so.categoria_do_titulo("Escorredor de louça inox") == "cozinha"
    assert so.categoria_do_titulo("Varal de chão dobrável") == "lavanderia"

    class Falsa:
        def __init__(self):
            self.etiquetas = []

        def link_curto(self, url, sub_ids=None):
            self.etiquetas += sub_ids
            return "https://s.shopee.com.br/x"

    class P:
        link_produto, link = "https://shopee.com.br/produto", "https://shopee.com.br/produto"

    f = Falsa()
    so.links(f, P())
    assert f.etiquetas == ["mctelegram", "mcwhatsapp"]
    monkeypatch.delenv("NICHO")
    f = Falsa()
    so.links(f, P())
    assert f.etiquetas == ["telegram", "whatsapp"]  # Chocalho igual a antes
    assert so._termos() is so.TERMOS


def test_shopee_moraconche_nao_usa_palavra_da_epoca(monkeypatch):
    from bot import shopee_ofertas as so

    class Falsa:
        def __init__(self):
            self.termos = []

        def buscar(self, termo, **kw):
            self.termos.append(termo)
            return []

    monkeypatch.setenv("NICHO", "moraconche")
    f = Falsa()
    so.buscar_candidatos(f, {}, datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("America/Sao_Paulo")), log=lambda *a: None)
    assert len(f.termos) == so.TERMOS_POR_RODADA  # 3 palavras de casa, sem a do Natal e sem categoria
    assert all(t in so._termos() for t in f.termos)


def test_moraconche_posts_com_voz_de_casa(monkeypatch):
    from bot import mensagens
    from bot.ofertas import Oferta
    monkeypatch.setenv("NICHO", "moraconche")
    o = Oferta(id="SHP1", titulo="Travesseiro Nasa Viscoelástico", preco=59.9, preco_de=None, desconto=0.0,
               abaixo_do_habitual=None, menor_preco_historico=False, link="https://s.shopee.com.br/x",
               imagem=None, categoria="quarto")
    o.loja, o.selo_dias, o.nota, o.vendas = "shopee", 20, 4.9, 1200
    for semente in range(40):
        txt = mensagens.montar_telegram(o, random.Random(semente)) + mensagens.montar_whatsapp(o, random.Random(semente))
        assert "pequeno" not in txt and "bebê" not in txt and "Chocalho" not in txt and "🪇" not in txt
    assert "Menor preço que o Moraconchê viu em 20 dias" in txt
    assert mensagens.emoji_categoria("quarto") == "🛏️"


# ---------- estilos de copy (29/11) ----------

def _oferta_estilo(preco=50.0, de=None, titulo="Fralda Pampers Confort Sec G 60 unidades", **extra):
    from bot.ofertas import Oferta
    o = Oferta(id="MLB1", titulo=titulo, preco=preco, preco_de=de, desconto=(1 - preco / de) if de else 0.0,
               abaixo_do_habitual=None, menor_preco_historico=False, link="https://meli.la/a", imagem=None,
               categoria="fralda")
    for k, v in extra.items():
        setattr(o, k, v)
    return o


def test_estilos_desligados_nao_mudam_abertura(monkeypatch):
    import random
    monkeypatch.delenv("COPY_ESTILOS", raising=False)
    o = _oferta_estilo(50, 100)
    assert mensagens._abertura(o, random.Random(3)) == mensagens._abertura_padrao(o, random.Random(3))


def test_estilos_so_com_fato_verdadeiro():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    sem_nada = _oferta_estilo(50, None, titulo="Kit atividades pintura")
    assert mensagens.frases_estilo(sem_nada, "beneficio") == []
    assert mensagens.frases_estilo(sem_nada, "prova_social") == []
    assert mensagens.frases_estilo(sem_nada, "menor_preco") == []
    assert mensagens.frases_estilo(sem_nada, "urgencia") == []
    assert mensagens.frases_estilo(sem_nada, "humor") == []
    assert mensagens.estilos_possiveis(sem_nada) == ["curiosidade", "padrao"]
    metade = _oferta_estilo(49, 100)
    assert "💸 Pela metade do preço (ou menos)!" in mensagens.frases_estilo(metade, "beneficio")
    assert "💸 R$ 51,00 a menos no carrinho" in mensagens.frases_estilo(metade, "beneficio")
    ml = _oferta_estilo(50, 100, nota=4.9, vendas=5000)  # nota/vendas só valem na Shopee
    assert mensagens.frases_estilo(ml, "prova_social") == []
    shp = _oferta_estilo(50, None, loja="shopee", nota=4.9, vendas=5000)
    assert mensagens.frases_estilo(shp, "prova_social")[0] == "⭐ +5 mil vendidos com nota 4,9"
    assert mensagens.frases_estilo(_oferta_estilo(selo_dias=30), "menor_preco")[0].endswith("30 dias por aqui")
    fuso = ZoneInfo("America/Sao_Paulo")
    agora = datetime(2026, 11, 29, 10, 0, tzinfo=fuso)
    hoje = _oferta_estilo(cupom={"codigo": "X", "preco": 40, "validade": "2026-11-29T23:59:00-03:00"})
    amanha = _oferta_estilo(cupom={"codigo": "X", "preco": 40, "validade": "2026-11-30T23:59:00-03:00"})
    assert mensagens.frases_estilo(hoje, "urgencia", agora) == ["⏰ O cupom vale só até hoje"]
    assert mensagens.frases_estilo(amanha, "urgencia", agora) == []
    assert mensagens.frases_estilo(_oferta_estilo(cupom={"codigo": "X", "preco": 40}), "urgencia", agora) == []


def test_estilos_sem_promessa_falsa_e_sem_repetir(monkeypatch):
    import random
    proibidas = ("unidades restantes", "últimas", "estoque", "exclusiv", "secret", "acabando", "corre!", "corram",
                 "todo mundo", "mamadeira", "chupeta", "bico", "leite", "🍼", "previne", "seguro", "seguran")
    todas = list(mensagens.CURIOSIDADE) + [f for _, _, h, c in mensagens.BANCO for f in h + c]
    assert all(len(f) <= 90 for f in todas)
    curi = mensagens.frases_estilo(_oferta_estilo(titulo="Babá Eletrônica Wi-fi Câmera 360"), "curiosidade")
    assert curi[0].startswith("👀 Já pensou em olhar o bebê")          # curiosidade do grupo
    assert mensagens.frases_estilo(_oferta_estilo(titulo="Kit atividades pintura"), "curiosidade") == mensagens.CURIOSIDADE
    assert mensagens.frases_estilo(_oferta_estilo(titulo="Trocador portátil de fralda"), "humor")[0].startswith("🧷 Pit stop")
    assert mensagens.frases_estilo(_oferta_estilo(titulo="Kit Raquete Frescobol Peteca Tênis C/ Bolinha"), "humor") == []
    assert mensagens.frases_estilo(_oferta_estilo(titulo="Tênis infantil de led"), "humor")
    assert mensagens.frases_estilo(_oferta_estilo(50, 100, a_partir=True), "beneficio") == []
    o = _oferta_estilo(40, 100, loja="shopee", nota=4.9, vendas=2000, selo_dias=20, preco_pix=38.0)
    for e in mensagens.ESTILOS:
        todas += mensagens.frases_estilo(o, e)
    assert not [f for f in todas if any(p in f.lower() for p in proibidas)]
    monkeypatch.setenv("COPY_ESTILOS", "1")
    rng, anterior = random.Random(7), None
    for _ in range(30):
        e = mensagens.escolher_estilo(o, rng)
        assert e != anterior
        anterior = e
    assert mensagens._abertura(o, rng)


def test_ia_copy_conferencia():
    from bot import ia_copy
    dados = {"produto": "Fralda Pampers Confort Sec G 60 unidades", "economia": "R$ 21,47"}
    assert ia_copy.conferir("💸 R$ 21,47 a menos na fralda do mês", dados)
    assert ia_copy.conferir("💸 Economia de R$ 30 na fralda", dados) is None          # número inventado
    assert ia_copy.conferir("🔥 Últimas unidades com esse preço!", dados) is None     # estoque
    assert ia_copy.conferir("💸 Fralda com 40% off", dados) is None                   # porcentagem
    assert ia_copy.conferir("👶 Recomendada por pediatras", dados) is None
    assert ia_copy.conferir("🍼 Combina com a mamadeira", dados) is None              # NBCAL
    assert ia_copy.conferir("🏃 Bom pra quem corre atrás de criança", dados) is None
    assert ia_copy.conferir("🏃‍♀️ Pra acompanhar a correria da rotina", dados)          # "correria" não é "corre"
    assert ia_copy.conferir("linha 1\nlinha 2", dados) is None
    assert ia_copy.conferir("x" * 90, dados) is None
    assert ia_copy.conferir("🧷 Fralda pra rotina", dados)
    assert ia_copy.conferir("🍼 Fralda pra rotina", dados) is None                     # emoji de mamadeira
    assert ia_copy.conferir("🧷 Sua filha ready pro dia", dados) is None              # inglês
    assert ia_copy.conferir("🧷 Fralda Pampers Confort Sec G pra rotina", dados,
                            "Fralda Pampers Confort Sec G 60 unidades") is None       # repete o nome do post


def test_ia_copy_falha_volta_para_modelo(monkeypatch):
    import random
    from bot import ia_copy
    monkeypatch.setenv("COPY_ESTILOS", "1")
    monkeypatch.setenv("COPY_IA", "1")
    monkeypatch.setenv("GROQ_API_KEY", "teste")
    monkeypatch.setattr(ia_copy, "_cache", {})
    monkeypatch.setattr(ia_copy, "_falhas", [0])
    monkeypatch.setattr(ia_copy, "_pausa_ate", [0.0])
    monkeypatch.setattr(ia_copy, "_disponiveis", ["m1", "m2"])

    def cai(*a, **k):
        raise ia_copy.requests.ConnectionError("fora do ar")
    monkeypatch.setattr(ia_copy.requests, "post", cai)
    monkeypatch.setattr(mensagens, "_aberturas_feitas", {})
    o = _oferta_estilo(40, 100, titulo="Kit atividades pintura")
    frase = mensagens._abertura(o, random.Random(1))
    assert frase  # saiu com o modelo pronto
    assert mensagens._abertura(o, random.Random(99)) == frase  # Telegram e WhatsApp com a mesma frase
    assert ia_copy.chamada(_oferta_estilo(30, 100, titulo="Outro"), "beneficio", mensagens.brl) is None


@pytest.mark.parametrize("titulo, pedaco", [
    ("Torneira Inox Com Chuveiro Rotação 360 Cozinha", "🚰"),
    ("Chaleira Jarra Elétrica 1.8 Litros Inox", "☕"),
    ("Luminárias Solares Impermeáveis 100 Led Sensor", "☀️"),
    ("Escorredor de Louça Dobrável", "🍽️"),
    ("Travesseiro Nasa Viscoelástico", "😴"),
])
def test_moraconche_frase_do_produto(monkeypatch, titulo, pedaco):
    from bot import mensagens
    monkeypatch.setenv("NICHO", "moraconche")
    assert any(pedaco in f for f in mensagens.frases_casa(titulo))


# --- Ciclo A (30/11): Moraconchê roda depois do Chocalho, com a caixa de entrada ---

def test_nichos_extras_e_ambiente(monkeypatch, tmp_path):
    from bot import nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)  # sem sessão do WhatsApp do nicho (a real está em data/moraconche)
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche, chocalho, ../x, naoexiste")
    assert nicho.extras() == ["moraconche"]
    monkeypatch.delenv("NICHOS_EXTRAS")
    assert nicho.extras() == []  # padrão: nenhum
    amb = nicho.ambiente_de("moraconche")
    assert amb["NICHO"] == "moraconche" and amb["TELEGRAM_CANAL"] == "@moraconche"
    assert amb["WA_FILA"] == "" and amb["FRALDAS_ATIVO"] == "0"  # sem sessão, sem fila
    assert "shopachadinhos" in amb["FONTES_OFERTAS_TG"]


def test_mensagem_com_mc_ou_resposta_vai_para_o_moraconche(monkeypatch):
    from bot import comandos
    monkeypatch.delenv("NICHO", raising=False)
    monkeypatch.delenv("NICHOS_EXTRAS", raising=False)
    assert comandos._nicho_da_mensagem({"text": "mc bloqueados"}) is None  # Moraconchê desligado: Chocalho trata como antes
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    assert comandos._nicho_da_mensagem({"text": "mc https://meli.la/abc https://meli.la/def"}) == "moraconche"
    assert comandos._nicho_da_mensagem({"text": "MC bloquear vela"}) == "moraconche"
    assert comandos._nicho_da_mensagem({"text": "https://meli.la/abc",
                                        "reply_to_message": {"text": "Moraconchê · 🔗 Lote 1 de até 6"}}) == "moraconche"
    assert comandos._nicho_da_mensagem({"text": "https://meli.la/abc"}) is None  # sem "mc": é do Chocalho
    assert comandos._nicho_da_mensagem({"text": "mcafee antivirus"}) is None


def test_chocalho_repassa_e_moraconche_trata_a_caixa(monkeypatch, tmp_path):
    from bot import comandos, nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    monkeypatch.setattr(nicho, "caixa", lambda n, raiz=None: tmp_path / n / "caixa.json")
    agora = datetime(2026, 11, 30, 10, tzinfo=ZoneInfo("America/Sao_Paulo"))

    class TG:
        def __init__(self, updates=()):
            self.updates, self.enviadas = list(updates), []

        def atualizacoes(self, offset=None):
            return self.updates

        def enviar_texto(self, chat, texto, html=False, **kw):
            self.enviadas.append(texto)

    class Cfg:
        admin_chat = "1"

    monkeypatch.delenv("NICHO", raising=False)
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    tg = TG([{"update_id": 5, "message": {"chat": {"id": 1}, "text": "mc bloqueados"}}])
    estado = {}
    comandos.processar(tg, None, estado, Cfg(), agora, log=lambda *a: None)
    assert estado["tg_offset"] == 6
    assert "Moraconchê" in tg.enviadas[0]
    assert (tmp_path / "moraconche" / "caixa.json").exists()

    vistos = []
    monkeypatch.setattr(comandos, "tratar_texto", lambda texto, *a, **k: vistos.append(texto) or "ok")
    monkeypatch.setenv("NICHO", "moraconche")
    tg2 = TG()
    comandos.processar(tg2, None, {}, Cfg(), agora, log=lambda *a: None)
    assert vistos == ["bloqueados"] and tg2.enviadas == ["ok"]
    assert not (tmp_path / "moraconche" / "caixa.json").exists()


def test_avisos_do_moraconche_levam_o_nome(monkeypatch):
    from bot import lote, telegram
    monkeypatch.setenv("TELEGRAM_ADMIN_CHAT_ID", "1")
    monkeypatch.setenv("NICHO", "moraconche")
    assert telegram._com_nicho("1", "Lote") == "Moraconchê · Lote"
    assert telegram._com_nicho("@moraconche", "post") == "post"  # o canal não leva prefixo
    assert "começando com" not in lote.texto_lote(["https://x"])  # 01/12: um lote por vez, sem prefixo
    monkeypatch.delenv("NICHO")
    assert telegram._com_nicho("1", "Lote") == "Lote"
    assert "mc" not in lote.texto_lote(["https://x"]).replace("https://x", "")


def test_descoberta_do_moraconche_usa_casa(monkeypatch):
    from bot import descoberta

    class ML:
        def subcategorias(self, c):
            return [(c + "1", "sub")] if c in ("MLB1574", "MLB5726") else []

        def mais_vendidos(self, c):
            return [("catalogo", f"MLB{c}X")]

    monkeypatch.setenv("NICHO", "moraconche")
    achados = descoberta.descobrir(ML(), log=lambda *a: None)
    assert set(achados) == {"MLBMLB1574X", "MLBMLB15741X", "MLBMLB5726X", "MLBMLB57261X"}
    assert descoberta.descobrir_areas(ML(), log=lambda *a: None) == {}



def test_link_solto_com_lote_do_moraconche_pendente_nao_vai_para_o_chocalho(monkeypatch, tmp_path):
    from bot import comandos, nicho
    (tmp_path / "data" / "moraconche").mkdir(parents=True)
    (tmp_path / "data" / "moraconche" / "estado.json").write_text('{"lote": {"dia": "2026-11-30", "ids": ["MLB1"]}}', encoding="utf-8")
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    monkeypatch.delenv("NICHO", raising=False)
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    assert comandos._lote_pendente_de_outro("https://meli.la/AbC1") == "Moraconchê"
    assert comandos._lote_pendente_de_outro("bloqueados") is None
    chamados = []
    monkeypatch.setattr(comandos, "tratar_texto", lambda t, *a, **k: chamados.append(t) or None)

    class TG:
        enviadas = []

        def atualizacoes(self, offset=None):
            return [{"update_id": 1, "message": {"chat": {"id": 1}, "text": "https://meli.la/AbC1"}},
                    {"update_id": 2, "message": {"chat": {"id": 1}, "text": "ch https://meli.la/XyZ9"}}]

        def enviar_texto(self, chat, texto, html=False, **kw):
            self.enviadas.append(texto)

    class Cfg:
        admin_chat = "1"

    tg = TG()
    comandos.processar(tg, None, {}, Cfg(), datetime(2026, 11, 30, 10, tzinfo=ZoneInfo("America/Sao_Paulo")),
                       log=lambda *a: None)
    assert "lote do Moraconchê" in tg.enviadas[0]
    assert chamados == ["https://meli.la/XyZ9"]  # só o que veio com "ch" foi para o Chocalho


def test_moraconche_desliga_formatos_com_marca_do_chocalho(monkeypatch, tmp_path):
    from bot import nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    amb = nicho.ambiente_de("moraconche")
    for chave in ("GRAFICO_ATIVO", "PREVIA_MARCA", "TOP5_ATIVO", "FRALDAS_ATIVO", "CUPONS_SHOPEE_ATIVO", "BUSCA_PUBLICA"):
        assert amb[chave] == "0", chave
    assert amb["SHOPEE_CUPONS_LINK"] == "" and amb["WA_FILA"] == ""


@pytest.mark.parametrize("titulo, nao", [
    ("Aspirador de Pó Potente 2000W", "🫙"), ("Tábua de Passar Roupa", "🔪"), ("Toalha de Mesa Redonda", "🛁"),
    ("Suporte de Parede para TV", "🪵"), ("Painel Solar Carregador Portátil", "☀️"),
])
def test_frases_casa_sem_falso_positivo(monkeypatch, titulo, nao):
    from bot import mensagens
    monkeypatch.setenv("NICHO", "moraconche")
    assert not any(nao in f for f in (mensagens.frases_casa(titulo) or []))


def test_comando_so_do_chocalho_nao_roda_no_moraconche(monkeypatch, tmp_path):
    from bot import comandos, nicho
    arq = tmp_path / "caixa.json"
    arq.write_text('[{"texto": "mc cupom shopee 10% off"}]', encoding="utf-8")
    monkeypatch.setattr(nicho, "caixa", lambda n, raiz=None: arq)
    monkeypatch.setenv("NICHO", "moraconche")
    monkeypatch.setattr(comandos, "tratar_texto", lambda *a, **k: pytest.fail("não devia tratar"))

    class TG:
        enviadas = []

        def enviar_texto(self, chat, texto, html=False, **kw):
            self.enviadas.append(texto)

    class Cfg:
        admin_chat = "1"

    tg = TG()
    comandos.processar(tg, None, {}, Cfg(), datetime(2026, 11, 30, 10, tzinfo=ZoneInfo("America/Sao_Paulo")),
                       log=lambda *a: None)
    assert "só do Chocalho" in tg.enviadas[0]


def test_ambiente_fila_wa_so_com_sessao(tmp_path, monkeypatch):
    from bot import nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    assert nicho.ambiente_de("moraconche")["WA_FILA"] == ""
    (tmp_path / "data" / "moraconche").mkdir(parents=True)
    (tmp_path / "data" / "moraconche" / "wa_sessao.enc").write_text("x")
    assert nicho.ambiente_de("moraconche")["WA_FILA"] == "fila_wa_moraconche"


def test_conjunto_de_montar_nao_e_roupa():
    from bot import shopee_ofertas
    t = "Conjunto de mini pe?as e personagens para montar, brinquedo educativo infantil."
    assert shopee_ofertas.categoria_do_titulo(t) == "brinquedo"
    assert mensagens._grupo(t)[0][0].startswith("🧱")
    assert shopee_ofertas.categoria_do_titulo("Conjunto Infantil Menina Regata e Short") == "roupa"
    assert mensagens._grupo("Conjunto Infantil Menina Regata e Short")[0][0].startswith("👕")


def test_titulo_ambiguo_nao_usa_frase_de_grupo():
    # 01/12: o núcleo (o que o produto é) decide antes do título inteiro
    assert mensagens._grupo("Kit Macacão + Chapéu Estampado Praia Verão Menino") == mensagens._grupo("Kit Macacão")
    assert mensagens._grupo("Kit Macacão")[0]
    assert mensagens._grupo("Cadeira Alimentação Infantil Portátil 3 em 1 Vira Booster")[0]       # é cadeira de refeição
    # sem núcleo que decida, o título inteiro com famílias diferentes continua ambíguo
    assert mensagens._grupo("Kit Verão: Macacão, Chapéu e Boia de Praia") == ([], [])
    assert mensagens._grupo("Sapatilha Infantil Bebê Menina Boneca")[0][0].startswith("👟")  # o que vem primeiro
    assert mensagens._grupo("Kit Mordedor para Bebê Sensorial com Chocalho")[0]                  # bebê + brinquedo combinam
    assert mensagens._grupo("Toalha de Banho Fralda Soft com Capuz")[0][0].startswith("🛁")      # toalha "fralda" é banho
    assert all(mensagens.familia(p) != p for p, _, _, _ in mensagens.BANCO)                      # todo grupo tem família


def test_nao_e_roupa_e_sem_frase_repetida(monkeypatch):
    import random
    from bot import shopee_ofertas
    from bot.ofertas import Oferta
    saquinho = "Kit 7 Saquinhos Maternidade Organizador Mala Bebê Mala/Viagem/Roupa Molhada e Seca"
    assert shopee_ofertas.categoria_do_titulo(saquinho) != "roupa"
    assert mensagens._grupo(saquinho)[0][0].startswith("👜")
    assert mensagens._grupo("Lava Roupas Ola Bebê 3,8l")[0][0].startswith("🧺")
    assert shopee_ofertas.categoria_do_titulo("Quarto De Bebê Completo Guarda Roupas Cômoda") != "roupa"
    assert shopee_ofertas.categoria_do_titulo("Kit Roupa de Bebê Natal Short e Body Mesversário") == "roupa"
    monkeypatch.setenv("COPY_ESTILOS", "1")
    monkeypatch.setattr(mensagens, "_aberturas_feitas", {})
    monkeypatch.setattr(mensagens, "_frases_recentes", [])
    rng, frases = random.Random(1), []
    for i in range(10):
        o = Oferta(id=f"X{i}", titulo=f"Kit Roupa Infantil Menina Conjunto Verão {i}", preco=30.0, preco_de=None,
                   desconto=0, abaixo_do_habitual=None, menor_preco_historico=False, link="l", imagem=None,
                   categoria="roupa")
        frases.append(mensagens._abertura(o, rng))
    assert len(frases) == len(set(frases))  # nenhuma frase repetida em 10 roupas seguidas


def test_lote_aviso_de_pausado_ocupa_a_vaga():
    from bot import lote
    estado = {"links": {}, "lote": {"ids": ["MLB1", "MLB2", "MLB3"],
                                    "urls": [f"https://produto.mercadolivre.com.br/MLB-{i}-produto-_JM" for i in (11, 22, 33)]}}
    texto = ("https://meli.la/aaa\n⚠️ Este URL corresponde a um produto pausado.\nhttps://meli.la/ccc")
    ok, msg = lote.aplicar_resposta(estado, texto)
    assert ok and estado["lote"] is None
    assert estado["links"] == {"MLB1": "https://meli.la/aaa", "MLB3": "https://meli.la/ccc"}
    assert "MLB2" not in estado["links_item"] and estado["links_item"]["MLB3"] == "MLB33"
    assert "2 links" in msg and "pausado" in msg
    # sem o aviso a conta não fecha: não salva nada
    estado2 = {"links": {}, "lote": {"ids": ["MLB1", "MLB2", "MLB3"]}}
    ok, _ = lote.aplicar_resposta(estado2, "https://meli.la/aaa\nhttps://meli.la/ccc")
    assert not ok and estado2["links"] == {}


def test_lote_todos_pausados_libera_o_lote():
    from bot import lote
    estado = {"links": {}, "lote": {"ids": ["MLB1", "MLB2"]}}
    aviso = "⚠️ Este URL corresponde a um produto pausado."
    ok, msg = lote.aplicar_resposta(estado, aviso + "\n" + aviso)
    assert ok and estado["lote"] is None and estado["links"] == {} and "2 anúncios pausados" in msg


def test_lote_extra_com_pausado():
    from bot import lote
    estado = {"links": {}, "lote": None, "lote_extra": {"ids": ["MLB1", "MLB2"]}}
    ok, msg = lote.aplicar_resposta(estado, "⚠️ Este URL corresponde a um produto pausado.\nhttps://meli.la/bbb")
    assert ok and estado["links"] == {"MLB2": "https://meli.la/bbb"} and estado["lote_extra"] is None


def test_moraconche_le_o_que_o_produto_e(monkeypatch):
    from bot import filtros
    monkeypatch.setenv("NICHO", "moraconche")
    assert filtros.nucleo("Bicicleta Aro 29 Gts Dexter 24 Marchas Freio A Disco") == "bicicleta aro 29 gts dexter 24"
    assert filtros.nucleo("Rack Bancada Para Tv Até 75 Polegadas") == "rack bancada"
    assert filtros.nucleo("Garrafa Térmica 1L - Inox, Preta") == "garrafa termica 1l"
    assert filtros.fora_da_faixa("Bicicleta Aro 29 Gts Dexter 24 Marchas Freio A Disco Tamanho Do Quadro 17", "outros")
    # Smart TV é de casa (Leonardo, 01/12)
    assert filtros.fora_da_faixa("Smart TV LG UHD AI UA75 50 polegadas HDR10 Pro Processador α7 AI Ger8 webOS", "outros") is None
    # o núcleo decide: camiseta é moda mesmo que o título cite "casa"; tapete é de casa mesmo citando "sapato"
    assert filtros.fora_da_faixa("Camiseta Básica Algodão Para Usar Em Casa", "outros")
    assert filtros.fora_da_faixa("Tapete Capacho Limpa Sapato Entrada", "outros") is None
    assert filtros.fora_da_faixa("Suporte Celular Bluetooth Smart Tv", "outros")
    assert filtros.fora_da_faixa("Fone de Ouvido Bluetooth Tv Sem Fio", "outros")
    assert filtros.fora_da_faixa("Processador de Alimentos Philco 2 em 1 900W", "outros") is None
    assert filtros.fora_da_faixa("Rack Bancada Para Tv Até 75 Polegadas Sala", "outros") is None


def test_links_do_lote_vao_para_o_dono_pela_quantidade(monkeypatch, tmp_path):
    import json as _json
    from bot import comandos, nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    (tmp_path / "data" / "moraconche").mkdir(parents=True)
    (tmp_path / "data" / "moraconche" / "estado.json").write_text(_json.dumps({"lote": {"ids": ["a", "b", "c"]}}))
    estado_chocalho = {"lote": {"ids": ["x", "y"]}}
    dois = "mc https://meli.la/aa\nhttps://meli.la/bb"
    tres = "https://meli.la/aa\n⚠️ Este URL corresponde a um produto pausado.\nhttps://meli.la/cc"
    assert comandos._dono_do_lote(dois, estado_chocalho, "moraconche") == "chocalho"  # "mc" no lote do Chocalho
    assert comandos._dono_do_lote(tres, estado_chocalho) == "moraconche"               # sem prefixo, lote de casa
    assert comandos._dono_do_lote(tres, estado_chocalho, "moraconche") == "moraconche"  # já vai para o certo
    assert comandos._dono_do_lote("https://meli.la/aa", estado_chocalho) is None       # link avulso
    assert comandos._dono_do_lote(dois, {"lote": {"ids": ["x", "y", "z"]}}, "moraconche") is None  # ninguém com 2
    # o pedido explícito com lote desse tamanho nunca é trocado, mesmo que o outro também tenha
    assert comandos._dono_do_lote(tres, {"lote_extra": {"ids": ["1", "2", "3"]}}, "moraconche") == "moraconche"
    # comando com links não é resposta de lote
    assert comandos._dono_do_lote("mc insta https://meli.la/aa https://meli.la/bb", estado_chocalho, "moraconche") is None


def test_lote_de_ontem_do_outro_nicho_nao_barra_a_resposta(monkeypatch, tmp_path):
    """02/12: resposta ao lote de 24 do Chocalho foi barrada porque o Moraconchê ainda tinha o lote de 30 de ontem."""
    import json as _json
    from bot import comandos, nicho
    monkeypatch.setattr(nicho, "RAIZ", tmp_path)
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    (tmp_path / "data" / "moraconche").mkdir(parents=True)
    (tmp_path / "data" / "moraconche" / "estado.json").write_text(
        _json.dumps({"lote": {"dia": "2026-12-01", "ids": [str(i) for i in range(30)]}}))
    estado = {"lote": {"dia": "2026-12-02", "ids": ["x", "y"]}}
    dois = "https://meli.la/aa\nhttps://meli.la/bb"
    assert comandos._dono_do_lote(dois, estado, None, "2026-12-02") == "chocalho"
    assert comandos._lote_pendente_de_outro(dois, "2026-12-02") is None
    trinta = "\n".join(f"https://meli.la/a{i}" for i in range(30))
    assert comandos._dono_do_lote(trinta, estado, None, "2026-12-02") is None  # lote de ontem não puxa a resposta
    assert comandos._lote_pendente_de_outro(dois, "2026-12-01") == "Moraconchê"  # no próprio dia ainda segura


def test_lote_um_por_vez_entre_nichos(monkeypatch):
    """01/12: só um lote pendente por vez entre os nichos, revezando quando os dois querem mandar."""
    from bot import lote
    monkeypatch.setenv("NICHOS_EXTRAS", "moraconche")
    hoje = AGORA.date().isoformat()
    outros = {}
    ler = lambda n: outros.get(n)  # noqa: E731
    # Chocalho: Moraconchê com lote pendente hoje → espera
    monkeypatch.setenv("NICHO", "chocalho")
    outros["moraconche"] = {"lote": {"dia": hoje, "ids": ["MLB1"]}}
    assert lote.vez_de_mandar({}, hoje, ler) == "Moraconchê"
    # lote de ontem não segura
    outros["moraconche"] = {"lote": {"dia": "2000-01-01", "ids": ["MLB1"]}}
    assert lote.vez_de_mandar({}, hoje, ler) is None
    # os dois querem: cede quem mandou por último
    outros["moraconche"] = {"lote_quer": True, "lote_ultimo": "2026-11-01T10:00"}
    assert lote.vez_de_mandar({"lote_ultimo": "2026-11-01T12:00"}, hoje, ler) == "Moraconchê"
    assert lote.vez_de_mandar({"lote_ultimo": "2026-11-01T09:00"}, hoje, ler) is None
    # Moraconchê olha o Chocalho
    monkeypatch.setenv("NICHO", "moraconche")
    outros["chocalho"] = {"lote": {"dia": hoje, "ids": ["MLB2", "MLB3"]}}
    assert lote.vez_de_mandar({}, hoje, ler) == "Chocalho"
    # pular descarta o pendente
    e = {"lote": {"dia": hoje, "ids": ["MLB2", "MLB3"]}}
    assert "2 produtos" in lote.pular(e) and e["lote"] is None and lote.pular(e) is None
    # o texto do lote do Chocalho diz de quem é e ensina o "pular"
    monkeypatch.setenv("NICHO", "chocalho")
    t = lote.texto_lote(["https://x/1"], 1, 6)
    assert "Chocalho · Lote 1" in t and "pular" in t and "começando com" not in t


def test_frase_do_moraconche_pelo_que_o_produto_e(monkeypatch):
    """02/12: a frase sai do que o produto É (começo do título), não de uma palavra solta no meio."""
    from bot import mensagens
    monkeypatch.setenv("NICHO", "moraconche")
    f = lambda t: (mensagens.frases_casa(t) or ["-"])[0]  # noqa: E731
    assert "panela" not in f("Descanso De Panela Suporte Tampas De Panelas Talheres E Acessórios Organizador Porta Tempero")
    assert "Despensa" not in f("Tubete Lembrancinha 13cm Acrílico - Para Decoração, Festa, Porta Temperos kit 10")
    assert "picar" not in f("Tabua Cortar Pão Migalheira Bambu Corte Pães Bandeja Madeira")
    assert "airfryer" not in f("Protetor de Fogão a Gás Kit 4 Capa Forro Lavável Anti Gordura")
    assert "café" not in f("Jogo Completo de Utensílios de Cozinha de Silicone Itens Essenciais KITC/12")
    assert "piscina" in f("Chuveiro Fria Para Piscina Jardim Quintal Com Ducha Cromada")
    assert "panelas" in f("Jogo De Panelas 10 Peças Antiaderente Conjunto Frigideira")
    assert "Toalha nova" not in f("Kit 5 Toalhas Umedecidas Turminha da Bagunça 120 Folhas")
    assert "Roupa suja" not in f("Kit 3 Cestos Organizadores de Bambu Multiuso com Forro")
    assert "Roupa guardada" in f("KIT3/5/10 Saco a Vacuo COM ou SEM Bomba Organização de Roupas")
    assert mensagens.frases_casa("Watersy Garrafa Térmica 17oz") is None  # sem certeza: fica a frase da marca


def test_moraconche_categorias_novas_e_filtro_de_beleza(monkeypatch):
    """02/12 (aprovado pelo Leonardo): eletro ampliado, área externa, móveis, utilidades, home office e casa inteligente;
    beleza e peça de veículo sempre fora."""
    from bot import filtros, shopee_ofertas as so
    monkeypatch.setenv("NICHO", "moraconche")
    casos = {"Smart TV 50 Polegadas 4K LG": "eletro", "Cadeira de Escritório Ergonômica Giratória": "escritorio",
             "Sofá Retrátil 3 Lugares": "moveis", "Rack para TV até 65 Polegadas": "moveis",
             "Churrasqueira a Bafo 60cm": "externa", "Extensão Elétrica 5m 3 Tomadas": "utilidades",
             "Echo Dot 5ª Geração Alexa": "utilidades"}
    for titulo, cat in casos.items():
        assert filtros.fora_da_casa(titulo) is None, titulo
        assert so.categoria_do_titulo(titulo) == cat, titulo
    assert filtros.fora_da_casa("Coletor Sugador Aspirador De Pó para Unha GEL")
    assert filtros.fora_da_casa("Maria 5D Wm Curl Cílios Fácil Ventilador Extensões")
    assert filtros.fora_da_casa("Escapamento Escape Eletrônico Difusor Universal Ronco Esportivo")
    assert filtros.fora_da_casa("Piscina Infantil Inflável 1000L")  # piscina infantil é do Chocalho


def test_ciclo_so_comeca_rodada_com_folga():
    # 03/12: execução cortada pelo GitHub no meio da rodada perdeu o lote do Moraconchê
    from datetime import datetime, timedelta
    from bot import ciclo
    t0 = datetime(2026, 12, 3, 3, 0, tzinfo=ciclo.FUSO)
    fim = t0 + ciclo.TEMPO_MAXIMO
    assert ciclo.cabe(t0 + timedelta(hours=4), fim, ciclo.FOLGA_NORMAL)
    assert not ciclo.cabe(fim - timedelta(minutes=50), fim, ciclo.FOLGA_NORMAL)
    assert ciclo.cabe(fim - timedelta(minutes=50), fim, ciclo.FOLGA_RAPIDA)
    assert not ciclo.cabe(fim - timedelta(minutes=5), fim, ciclo.FOLGA_RAPIDA)


def test_selo_mais_vendido_do_ml():
    """09/12: ranking de mais vendidos (liberado na API) vira linha no post e prova social do ML."""
    from types import SimpleNamespace as N
    from bot import destaques, mensagens

    class ML:
        n = 0

        def destaque(self, pid):
            ML.n += 1
            return {"MLB1": {"posicao": 2, "categoria": "Descartáveis"}, "MLB2": {"posicao": 14, "categoria": "Jogos"},
                    "MLB3": {"posicao": 1, "categoria": "Outros"}}.get(pid)
    e = est.novo()
    ml = ML()
    assert destaques.do_produto(ml, e, "MLB1", AGORA) == {"posicao": 2, "categoria": "Descartáveis"}
    assert destaques.do_produto(ml, e, "MLB1", AGORA + timedelta(hours=3))["posicao"] == 2 and ML.n == 1  # 1x por dia
    assert destaques.do_produto(ml, e, "MLB2", AGORA) is None  # 14º: sem selo
    assert destaques.do_produto(ml, e, "MLB3", AGORA) is None  # "Outros" não diz nada
    assert destaques.do_produto(ml, e, "MLB9", AGORA) is None  # fora do ranking
    assert destaques.do_produto(ml, e, "MLB1", AGORA + timedelta(days=1)) and ML.n == 5
    o = N(id="MLB1", titulo="Fralda Pampers Confort Sec G 60 unidades", preco=80.0, preco_de=100.0, desconto=0.2,
          link="https://meli.la/x", loja="ml", mais_vendido={"posicao": 2, "categoria": "Descartáveis"})
    assert "🏆 2º mais vendido em Descartáveis no Mercado Livre" in mensagens._linhas_preco(o, str, str)
    assert mensagens.frases_estilo(o, "prova_social") == ["🏆 Tá entre os mais vendidos de Descartáveis no Mercado Livre"]
    o.mais_vendido = {"posicao": 8, "categoria": "Descartáveis"}
    assert mensagens.frases_estilo(o, "prova_social") == []  # na prova social, só top 5
    o.mais_vendido = None
    assert not any("🏆" in x for x in mensagens._linhas_preco(o, str, str))


def test_tendencias_do_ml():
    """09/12: buscas em alta do ML (rota liberada) → busca da Shopee, prioridade no lote e resumo."""
    from bot import tendencias

    class ML:
        n = 0

        def tendencias(self, cat):
            ML.n += 1
            return {"MLB1384": ["3d", "babador bebe", "bico silicone", "mucilon bebe", "meus pedidos", "saco dormir bebe"],
                    "MLB1132": ["sex shop", "lego minecraft", "atacado brinquedo", "chaveiro"]}[cat]
    e = est.novo()
    tendencias.atualizar(ML(), e, AGORA, log=lambda m: None)
    assert tendencias.termos(e) == ["babador bebe", "lego minecraft", "saco dormir bebe"]  # sem NBCAL, adulto, lixo
    tendencias.atualizar(ML(), e, AGORA + timedelta(hours=5), log=lambda m: None)
    assert ML.n == 2  # 1x por dia
    assert [tendencias.termo_da_rodada(e) for _ in range(4)] == ["babador bebe", "lego minecraft", "saco dormir bebe",
                                                                 "babador bebe"]
    assert tendencias.em_alta(e, "Kit 3 Babadores Bebê Impermeável") == "babador bebe"
    assert tendencias.em_alta(e, "Saco de Dormir Bebê Algodão") == "saco dormir bebe"
    assert tendencias.em_alta(e, "Babador de silicone") is None


def test_items_410_nao_derruba_a_rodada():
    """02/01/2027: /items passou a responder 410 Gone e a rodada do Moraconchê quebrava antes da Shopee."""
    from bot.mercadolivre import MercadoLivre

    class Resp:
        status_code = 410
        text = "410 Gone"

    class Sessao:
        chamadas = 0

        def get(self, *a, **k):
            Sessao.chamadas += 1
            return Resp()

    ml = MercadoLivre(session=Sessao())
    assert ml.itens(["MLB1", "MLB2"]) == {}
    assert ml.itens(["MLB3"]) == {} and Sessao.chamadas == 1  # não insiste depois do 410
