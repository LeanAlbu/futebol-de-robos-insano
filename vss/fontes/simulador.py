"""Fonte que lê o estado do simulador pygame."""

from __future__ import annotations

from simulador.sessao import SessaoSimulador
from vss.fontes.base import Fonte
from vss.modelos import EstadoMundo


class FonteSimulador(Fonte):
    """Cada ``ler()`` avança a simulação um quadro e devolve o estado."""

    def __init__(self, sessao: SessaoSimulador) -> None:
        self.sessao = sessao

    def abrir(self) -> None:
        self.sessao.abrir()

    def ler(self) -> EstadoMundo | None:
        return self.sessao.passo()

    def fechar(self) -> None:
        self.sessao.fechar()
