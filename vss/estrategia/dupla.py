"""Coordena os papéis fixos de goleiro e atacante durante o jogo."""

from __future__ import annotations

from vss.configuracao import ConfigGeral, ConfigRobo
from vss.estrategia.atacante import Atacante
from vss.estrategia.goleiro import Goleiro
from vss.modelos import ComandoRoda, EstadoMundo, FaseJogo


class EstrategiaDoisRobos:
    """Mantém os controladores entre quadros para preservar a histerese."""

    def __init__(self, geral: ConfigGeral, robos: dict[int, ConfigRobo]) -> None:
        self.papeis = dict(geral.papeis)
        self.goleiros = {
            i: Goleiro(robos[i]) for i, papel in self.papeis.items()
            if papel == "goleiro" and i in robos
        }
        self.atacantes = {
            i: Atacante(robos[i]) for i, papel in self.papeis.items()
            if papel == "atacante" and i in robos
        }

    def decidir(self, estado: EstadoMundo) -> list[ComandoRoda]:
        """Devolve um comando por robô configurado; em estados não ativos, para."""
        if estado.estado_jogo.fase is not FaseJogo.JOGANDO:
            return [ComandoRoda.parado(i) for i in sorted(self.papeis)]

        comandos = []
        for id_robo, papel in sorted(self.papeis.items()):
            robo = estado.aliados.get(id_robo)
            if robo is None or not robo.visivel:
                comandos.append(ComandoRoda.parado(id_robo))
            elif papel == "goleiro" and id_robo in self.goleiros:
                comandos.append(ComandoRoda(id_robo, *self.goleiros[id_robo].comando(estado, robo)))
            elif papel == "atacante" and id_robo in self.atacantes:
                comandos.append(ComandoRoda(id_robo, *self.atacantes[id_robo].comando(estado, robo)))
            else:
                # Zagueiro e papéis ainda não implementados aguardam a Fase 7.
                comandos.append(ComandoRoda.parado(id_robo))
        return comandos
