"""Estratégia simples de goleiro: acompanhar a previsão vertical da bola."""

from __future__ import annotations

from vss.configuracao import ConfigRobo
from vss.controle.ir_para_pose import IrParaPose
from vss.geometria import CAMPO, distancia, na_area
from vss.modelos import EstadoMundo, EstadoRobo


class Goleiro:
    """Mantém o goleiro à frente do gol e acompanha a bola dentro da boca."""

    TEMPO_LIMPEZA_S = 8.0
    VELOCIDADE_BOLA_PARADA_CM_S = 3.0

    def __init__(self, config: ConfigRobo, horizonte_s: float = 0.25) -> None:
        self.controle = IrParaPose.para_robo(config)
        self.horizonte_s = horizonte_s
        self.x = -CAMPO.meio_x + 8.0
        self.limite_y = CAMPO.gol_largura / 2 - CAMPO.robo_lado / 2
        self.raio_posse = CAMPO.robo_lado / 2 + CAMPO.bola_diametro / 2 + 1.0
        self.raio_disputa = CAMPO.robo_lado + CAMPO.bola_diametro
        self._posse_desde: float | None = None
        self._limpando = False
        self._limpeza_fase = 0
        self._lado_desvio = 1.0

    def alvo(self, estado: EstadoMundo) -> tuple[float, float]:
        bola = estado.bola
        y_previsto = bola.y + bola.vy * self.horizonte_s
        y = max(-self.limite_y, min(self.limite_y, y_previsto))
        return self.x, y

    def comando(self, estado: EstadoMundo, robo: EstadoRobo) -> tuple[float, float]:
        if not estado.bola.visivel or not robo.visivel:
            self._posse_desde = None
            self._limpando = False
            return 0.0, 0.0
        bola = estado.bola
        ponto_bola = (bola.x, bola.y)
        disputada = any(
            distancia((adversario.x, adversario.y), ponto_bola) < self.raio_disputa
            for adversario in estado.adversarios if adversario.visivel
        )
        bola_na_area = na_area(ponto_bola, propria=True)
        if not bola_na_area or disputada:
            self._posse_desde = None
            self._limpando = False
            self._limpeza_fase = 0
        elif self._limpando:
            pass  # conclui a retirada mesmo quando a bola deixa de tocar o robô
        else:
            se_movel = (bola.vx**2 + bola.vy**2) ** 0.5 > self.VELOCIDADE_BOLA_PARADA_CM_S
            em_posse = distancia((robo.x, robo.y), ponto_bola) <= self.raio_posse
            if em_posse and not se_movel:
                if self._posse_desde is None:
                    self._posse_desde = estado.t
                self._limpando = estado.t - self._posse_desde >= self.TEMPO_LIMPEZA_S
                if self._limpando:
                    self._limpeza_fase = 0
            else:
                self._posse_desde = None

        if self._limpando:
            return self.controle.comando(robo, self._alvo_limpeza(estado, robo), theta_final=0.0)
        return self.controle.comando(robo, self.alvo(estado))

    def _alvo_limpeza(self, estado: EstadoMundo, robo: EstadoRobo) -> tuple[float, float]:
        """Contorna a bola pelo lado e empurra para fora da área em direção a +x."""
        bola = estado.bola
        distancia_contato = CAMPO.robo_lado / 2 + CAMPO.bola_diametro / 2
        ponto_lateral = (
            bola.x + distancia_contato,
            bola.y + self._lado_desvio * 3.5 * distancia_contato,
        )
        if self._limpeza_fase == 0 and distancia((robo.x, robo.y), ponto_lateral) > 3.0:
            if abs(robo.y - bola.y) > 0.5:
                self._lado_desvio = 1.0 if robo.y > bola.y else -1.0
                ponto_lateral = (
                    bola.x + distancia_contato,
                    bola.y + self._lado_desvio * 3.5 * distancia_contato,
                )
            return ponto_lateral
        self._limpeza_fase = max(self._limpeza_fase, 1)
        ponto_atras = bola.x - distancia_contato - 1.0, bola.y
        if self._limpeza_fase == 1 and distancia((robo.x, robo.y), ponto_atras) > 3.0:
            return ponto_atras
        self._limpeza_fase = 2
        return bola.x + 12.0, bola.y
