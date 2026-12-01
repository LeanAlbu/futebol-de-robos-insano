"""Atacante que se posiciona atrás da bola e a conduz rumo ao gol adversário."""

from __future__ import annotations

import math

from vss.configuracao import ConfigRobo
from vss.controle.ir_para_pose import IrParaPose
from vss.geometria import CAMPO, na_area
from vss.modelos import EstadoMundo, EstadoRobo


class Atacante:
    """Aborda a bola pelo lado contrário ao gol e avança em direção a +x."""

    def __init__(self, config: ConfigRobo) -> None:
        self.controle = IrParaPose.para_robo(config)
        self.raio_abordagem = CAMPO.robo_lado / 2 + CAMPO.bola_diametro / 2 + 1.0
        self.limite_contato = CAMPO.robo_lado / 2 + CAMPO.bola_diametro / 2 - 0.5
        self.limite_x = CAMPO.meio_x + CAMPO.gol_profundidade
        self.limite_y = CAMPO.meio_y - CAMPO.robo_lado / 2
        self._lado_desvio = 1.0

    def ponto_atras_da_bola(self, estado: EstadoMundo) -> tuple[float, float]:
        """Ponto de aproximação em direção ao próprio lado do campo."""
        return estado.bola.x - self.raio_abordagem, estado.bola.y

    def alvo(self, estado: EstadoMundo, robo: EstadoRobo) -> tuple[float, float]:
        """Retorna desvio lateral, aproximação ou ponto de condução.

        Se o robô estiver do lado do gol em relação à bola, primeiro contorna
        a bola por um ponto lateral para evitar uma aproximação direta por trás
        do gol.
        """
        bola = estado.bola
        p_atras = self.ponto_atras_da_bola(estado)
        longitudinal = robo.x - bola.x
        if longitudinal > -self.limite_contato:
            if abs(robo.y - bola.y) > 0.5:
                self._lado_desvio = math.copysign(1.0, robo.y - bola.y)
            desvio = self.raio_abordagem * 2.5
            return (
                min(self.limite_x, bola.x + self.raio_abordagem),
                max(-self.limite_y, min(self.limite_y, bola.y + self._lado_desvio * desvio)),
            )

        distancia_atras = math.hypot(robo.x - p_atras[0], robo.y - p_atras[1])
        erro_orientacao = math.remainder(robo.theta, 2 * math.pi)
        if distancia_atras > 3.0 or abs(erro_orientacao) > math.radians(20):
            return p_atras

        # O ponto fica além da bola e na direção do gol. O movimento resultante
        # empurra a bola; o simulador e as regras não definem chute.
        return min(self.limite_x, bola.x + 12.0), bola.y

    def comando(self, estado: EstadoMundo, robo: EstadoRobo) -> tuple[float, float]:
        if not estado.bola.visivel or not robo.visivel:
            return 0.0, 0.0
        if na_area((estado.bola.x, estado.bola.y), propria=True):
            return 0.0, 0.0
        if na_area((robo.x, robo.y), propria=True):
            alvo_saida = (-50.0, max(-self.limite_y, min(self.limite_y, robo.y)))
            return self.controle.comando(robo, alvo_saida, theta_final=0.0)
        alvo = self.alvo(estado, robo)
        if na_area(alvo, propria=True):
            return 0.0, 0.0
        return self.controle.comando(robo, alvo, theta_final=0.0)
