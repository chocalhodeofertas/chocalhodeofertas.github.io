"""Mantém o bot rodando em ciclo dentro de uma execução do GitHub Actions.

A cada 20 minutos, dentro do horário de postagem, roda uma rodada normal e
salva o histórico no repositório. Depois de algumas horas, termina; o
workflow dispara a próxima execução, e o ciclo continua.

Uso: python -m bot.ciclo --horas 5.5
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import horario, nicho

FUSO = ZoneInfo("America/Sao_Paulo")
INTERVALO = timedelta(minutes=20)
# 03/12: uma rodada (Chocalho + Moraconchê) chega a levar 50 min; o GitHub encerra a execução 25 min depois do limite
# (timeout-minutes 355). Rodada que começaria perto do limite fica para a próxima execução, para nada se perder.
FOLGA_FINAL = timedelta(minutes=35)
RAPIDO_SEG = 120
# 03/12: o GitHub mata a execução aos 355 min (timeout-minutes do ciclo.yml) sem salvar nada. Uma rodada completa
# chegou a levar 50 min (posts espaçados + Moraconchê), começou perto do fim e foi cortada: o lote do Moraconchê
# enviado ao Leonardo se perdeu e a resposta dele caiu no lote velho do Chocalho. Agora só começa rodada com folga.
TEMPO_MAXIMO = timedelta(minutes=int(os.environ.get("CICLO_TEMPO_MAXIMO_MIN") or 350))
FOLGA_NORMAL = timedelta(minutes=60)
FOLGA_RAPIDA = timedelta(minutes=12)


def cabe(agora, fim_duro, folga):
    """Só começa uma rodada se ela termina antes do GitHub encerrar a execução."""
    return agora + folga <= fim_duro


def log(msg):
    print(f"[{datetime.now(FUSO):%d/%m %H:%M}] {msg}", flush=True)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


_REQS = {"conteudo": None}


def sincronizar_antes():
    """Pega edições feitas no repositório (código, produtos.csv) antes de cada rodada."""
    r = git("pull", "--rebase", "--autostash", "-q", "origin", os.environ.get("GITHUB_REF_NAME", "main"))
    if r.returncode != 0:
        log(f"Aviso: git pull falhou: {r.stderr.strip()[:200]}")
    # Se surgiu biblioteca nova no requirements.txt, instala sem precisar reiniciar o ciclo
    try:
        atual = open("requirements.txt", encoding="utf-8").read()
    except OSError:
        return
    if _REQS["conteudo"] is not None and atual != _REQS["conteudo"]:
        log("requirements.txt mudou; instalando bibliotecas novas.")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"])
    _REQS["conteudo"] = atual


def rodar_extras(modo):
    """Os outros nichos (NICHOS_EXTRAS) rodam logo depois do Chocalho, um de cada vez e nunca junto com ele:
    o bot do Telegram, o login que lê os canais e o acesso do ML são os mesmos e não podem ser usados por dois
    programas ao mesmo tempo. Um erro num nicho nunca derruba o Chocalho."""
    for n in nicho.extras():
        try:
            r = subprocess.run([sys.executable, "-m", "bot.main", "--modo", modo], env=nicho.ambiente_de(n))
            if r.returncode != 0:
                log(f"Rodada do nicho {n} terminou com erro (código {r.returncode}); sigo.")
        except Exception as e:  # noqa: BLE001
            log(f"Aviso: nicho {n} falhou: {type(e).__name__}: {e}")
        if modo == "normal":
            salvar_estado()  # 03/12: salva cada nicho na hora (lote enviado não se perde se a execução for cortada)


def salvar_estado():
    git("add", nicho.relativo("estado.json"))
    for n in nicho.extras():  # estado e WhatsApp dos outros nichos (data/<nicho>/...)
        for arq in ("estado.json", "wa_sessao.enc", "wa_estado.json"):
            git("add", "-A", f"data/{n}/{arq}")
    git("add", "-A", "data/instagram")  # números do Instagram (coleta diária + stories)
    git("add", "docs")  # separado: se a pasta não existir, não atrapalha o resto
    for arq in (nicho.relativo("wa_sessao.enc"), nicho.relativo("wa_estado.json")):  # sessão do WhatsApp (criptografada)
        git("add", "-A", arq)
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("commit", "-q", "-m", "Atualiza histórico de preços e página [skip ci]")
    for _ in range(3):
        sincronizar_antes()
        if git("push", "-q").returncode == 0:
            return
        time.sleep(5)
    log("Aviso: não consegui salvar o histórico nesta rodada.")


def proximo_horario(agora, inicio, fim):
    """Daqui a 20 min; se cair fora do horário de postagem, pula para o início do dia seguinte
    (ou para as 23h30, na véspera de uma data com janela da meia-noite)."""
    prox = agora + INTERVALO
    if horario.ativo(prox, inicio, fim):
        return prox
    dia = prox.date() if prox.hour < inicio else prox.date() + timedelta(days=1)
    manha = datetime(dia.year, dia.month, dia.day, inicio, 2, tzinfo=FUSO)
    virada = horario.proxima_janela(agora)
    return min(manha, virada) if virada else manha


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=5.5)
    args = ap.parse_args(argv)

    inicio = int(os.environ.get("HORA_INICIO") or 8)
    fim = int(os.environ.get("HORA_FIM") or 22)
    limite = datetime.now(FUSO) + timedelta(hours=args.horas)
    fim_duro = datetime.now(FUSO) + TEMPO_MAXIMO
    log(f"Ciclo iniciado; vai até {limite:%H:%M}.")

    while True:
        agora = datetime.now(FUSO)
        inicio_rodada = agora
        if horario.ativo(agora, inicio, fim) and not cabe(agora, fim_duro, FOLGA_NORMAL):
            log("Pouco tempo até o fim desta execução: a próxima rodada fica para a execução seguinte.")
        elif horario.ativo(agora, inicio, fim):
            sincronizar_antes()
            r = subprocess.run([sys.executable, "-m", "bot.main", "--modo", "normal"])
            if r.returncode != 0:
                log(f"Rodada terminou com erro (código {r.returncode}); sigo para a próxima.")
            salvar_estado()  # 03/12: Chocalho salvo antes de rodar os outros nichos
            rodar_extras("normal")
            subprocess.run([sys.executable, "-m", "bot.insights_ig"])  # 1x/dia + stories no ar
            salvar_estado()

        # Conta 20 min a partir do INÍCIO da rodada (os posts espaçados tomam parte desse tempo)
        prox = max(proximo_horario(inicio_rodada, inicio, fim), datetime.now(FUSO))
        if prox + FOLGA_FINAL >= limite:
            # Espera até o limite (de madrugada) para não emendar execuções vazias; no horário de postagem, passa a vez
            # na hora (esperar parado deixaria suas mensagens sem resposta)
            espera = (limite - datetime.now(FUSO)).total_seconds()
            if horario.ativo(datetime.now(FUSO), inicio, fim) or prox - datetime.now(FUSO) < FOLGA_FINAL:
                espera = 0
            if espera > 0:
                log(f"Aguardando até {limite:%H:%M} para passar a vez.")
                time.sleep(espera)
            log("Encerrando esta execução; a próxima continua o ciclo.")
            return 0
        log(f"Próxima rodada às {prox:%H:%M}.")
        # Até lá, a cada 2 min: suas mensagens e o canal de cupons
        while (espera := (prox - datetime.now(FUSO)).total_seconds()) > 0:
            time.sleep(min(RAPIDO_SEG, espera))
            agora = datetime.now(FUSO)
            if horario.ativo(agora, inicio, fim) and (prox - agora).total_seconds() > 30 \
                    and cabe(agora, fim_duro, FOLGA_RAPIDA):
                sincronizar_antes()
                subprocess.run([sys.executable, "-m", "bot.main", "--modo", "rapido"])
                rodar_extras("rapido")
                salvar_estado()


if __name__ == "__main__":
    sys.exit(main())
