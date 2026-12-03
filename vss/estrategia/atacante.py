"""Atacante: contorna a bola até ficar atrás dela e a conduz ao gol adversário."""

from __future__ import annotations

import math

from vss.configuracao import ConfigRobo
from vss.estrategia.conducao import Condutor, Permitido, qualquer_lugar
from vss.geometria import CAMPO, Ponto, distancia, limitar_robo, na_area
from vss.modelos import EstadoMundo, EstadoRobo

GOL_ADVERSARIO: Ponto = (CAMPO.meio_x + CAMPO.gol_profundidade / 2, 0.0)
MARGEM_AREA_CM = 2.0
DISTANCIA_DO_GOLEIRO_CM = 20.0  # quanto se afasta da bola quando ela é do goleiro


def fora_da_propria_area(p: Ponto) -> bool:
    return not na_area((p[0] - MARGEM_AREA_CM, p[1]), propria=True)


class Atacante:
    """Leva a bola para o gol em +x; a bola da própria área é do goleiro."""

    def __init__(self, config: ConfigRobo) -> None:
        self.condutor = Condutor(config)

    def alvo(self, estado: EstadoMundo, robo: EstadoRobo, permitido: Permitido = fora_da_propria_area) -> Ponto | None:
        return self.condutor.alvo(estado.bola, robo, GOL_ADVERSARIO, permitido)

    def comando(
        self, estado: EstadoMundo, robo: EstadoRobo, bola_do_goleiro: bool = False, tem_goleiro: bool = True
    ) -> tuple[float, float]:
        bola = estado.bola
        if not bola.visivel or not robo.visivel:
            self.condutor.reiniciar()
            return 0.0, 0.0
        if not bola_do_goleiro:
            permitido = fora_da_propria_area if tem_goleiro else qualquer_lugar
            comando = self.condutor.comando(estado.t, bola, robo, GOL_ADVERSARIO, permitido)
            if comando is not None:
                return comando
        self.condutor.reiniciar()
        return self._dar_espaco(estado, robo)

    def _dar_espaco(self, estado: EstadoMundo, robo: EstadoRobo) -> tuple[float, float]:
        """Bola do goleiro: sai da própria área e do caminho da retirada, e espera."""
        bola = estado.bola
        if fora_da_propria_area((robo.x, robo.y)) and distancia((robo.x, robo.y), (bola.x, bola.y)) > DISTANCIA_DO_GOLEIRO_CM:
            return 0.0, 0.0
        y = robo.y - math.copysign(5.0, bola.y - robo.y)
        return self.condutor.controle.comando(robo, limitar_robo((-32.0, y)))
