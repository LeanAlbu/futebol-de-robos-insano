"""Controlador de posição para tração diferencial (CLAUDE.md 6.2).

    erro_ang = normalizar(atan2(dy, dx) - theta)
    se |erro_ang| > π/2: anda de ré (robô simétrico) e corrige erro_ang em π
    v = Kv * distância * cos(erro_ang)   (saturado; desacelera perto do alvo)
    w = Kw * erro_ang

Para não oscilar:
- histerese na escolha frente/ré (não fica trocando quando o alvo está de lado)
- histerese na chegada: chegou com ``tolerancia_cm``, só sai com o dobro
- perto do alvo o ganho angular cai com a distância (a direção do alvo fica
  instável quando ele está a poucos cm, e girar ali só faz o robô rodar em volta)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from vss.configuracao import ConfigRobo
from vss.controle.cinematica import normalizar_rodas, velocidade_maxima_roda, vw_para_rodas
from vss.geometria import Ponto, diferenca_angular, normalizar_angulo
from vss.modelos import EstadoRobo


@dataclass(frozen=True)
class GanhosControle:
    kv: float = 3.0  # (cm/s) por cm de distância
    kw: float = 6.0  # (rad/s) por rad de erro
    v_max: float = 70.0  # cm/s
    w_max: float = 10.0  # rad/s
    tolerancia_cm: float = 1.5
    tolerancia_angulo_rad: float = math.radians(4)
    histerese_re_rad: float = math.radians(20)
    distancia_ganho_angular_cheio_cm: float = 6.0


def ganhos_do_robo(robo: ConfigRobo, base: GanhosControle = GanhosControle()) -> GanhosControle:
    """Ganhos com os valores de ``robos.yaml`` (``ganho_v``, ``ganho_w``) quando definidos."""
    from dataclasses import replace

    return replace(base, kv=robo.ganho_v or base.kv, kw=robo.ganho_w or base.kw)


class IrParaPose:
    """Um por robô: guarda o estado da histerese entre quadros."""

    def __init__(self, distancia_rodas_cm: float, velocidade_max_roda: float, ganhos: GanhosControle = GanhosControle()) -> None:
        self.L = distancia_rodas_cm
        self.v_max_roda = velocidade_max_roda
        self.g = ganhos
        self.de_re = False
        self.chegou = False

    @classmethod
    def para_robo(cls, robo: ConfigRobo) -> IrParaPose:
        return cls(robo.distancia_rodas_cm, velocidade_maxima_roda(robo), ganhos_do_robo(robo))

    def _rodas(self, v: float, w: float) -> tuple[float, float]:
        w = max(-self.g.w_max, min(self.g.w_max, w))
        return normalizar_rodas(*vw_para_rodas(v, w, self.L), self.v_max_roda)

    def comando(self, robo: EstadoRobo, alvo: Ponto, theta_final: float | None = None) -> tuple[float, float]:
        """Comando normalizado (v_esq, v_dir) para levar o robô ao ``alvo``.

        Com ``theta_final``, ao chegar gira no lugar até esse ângulo.
        """
        g = self.g
        dx, dy = alvo[0] - robo.x, alvo[1] - robo.y
        d = math.hypot(dx, dy)

        if d < g.tolerancia_cm or (self.chegou and d < 2 * g.tolerancia_cm):
            self.chegou = True
            if theta_final is None:
                return 0.0, 0.0
            erro = diferenca_angular(theta_final, robo.theta)
            if abs(erro) < g.tolerancia_angulo_rad:
                return 0.0, 0.0
            return self._rodas(0.0, g.kw * erro)
        self.chegou = False

        erro = normalizar_angulo(math.atan2(dy, dx) - robo.theta)
        limite_re = math.pi / 2 + (-g.histerese_re_rad if self.de_re else g.histerese_re_rad)
        self.de_re = abs(erro) > limite_re
        if self.de_re:
            erro = normalizar_angulo(erro - math.pi)  # erro em relação à traseira

        v = min(g.v_max, g.kv * d) * max(math.cos(erro), 0.0)
        if self.de_re:
            v = -v
        w = g.kw * erro * min(1.0, d / g.distancia_ganho_angular_cheio_cm)
        return self._rodas(v, w)

    def reiniciar(self) -> None:
        self.de_re = False
        self.chegou = False
