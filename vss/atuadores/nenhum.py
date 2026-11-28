"""Atuador que descarta os comandos (para rodar a visão sem robô)."""

from __future__ import annotations

from vss.atuadores.base import Atuador
from vss.modelos import ComandoRoda


class AtuadorNenhum(Atuador):
    def __init__(self) -> None:
        self.ultimos: list[ComandoRoda] = []

    def enviar(self, comandos: list[ComandoRoda]) -> None:
        self.ultimos = list(comandos)
