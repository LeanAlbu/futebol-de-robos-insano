"""Atuador que entrega os comandos ao simulador pygame."""

from __future__ import annotations

from simulador.sessao import SessaoSimulador
from vss.atuadores.base import Atuador
from vss.modelos import ComandoRoda


class AtuadorSimulador(Atuador):
    """Guarda os comandos na sessão; o próximo passo da simulação os aplica."""

    def __init__(self, sessao: SessaoSimulador) -> None:
        self.sessao = sessao

    def enviar(self, comandos: list[ComandoRoda]) -> None:
        self.sessao.aplicar(comandos)
