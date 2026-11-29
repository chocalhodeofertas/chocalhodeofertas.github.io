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
