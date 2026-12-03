"""Goleiro: acompanha a previsão vertical da bola e tira da área a bola parada."""

from __future__ import annotations

from vss.configuracao import ConfigRobo
from vss.estrategia.conducao import Condutor
from vss.geometria import CAMPO, Ponto, distancia
from vss.modelos import EstadoBola, EstadoMundo, EstadoRobo


class Goleiro:
    """Mantém o goleiro à frente do gol; com a bola lenta na zona dele, vai buscá-la."""

    # A regra dá 10 s para tirar a bola da área; a retirada em si leva alguns segundos
    ESPERA_S = 1.0
    ESPERA_DISPUTADA_S = 3.0
    FOLGA_BOLA_PARADA_CM = 4.0  # a bola "parada" pode tremer isso por ruído da visão
    VELOCIDADE_CHUTE_CM_S = 25.0

    def __init__(self, config: ConfigRobo, horizonte_s: float = 0.25) -> None:
        self.condutor = Condutor(config)
        self.horizonte_s = horizonte_s
        self.x = -CAMPO.meio_x + 8.0
        self.limite_y = CAMPO.gol_largura / 2 - CAMPO.robo_lado / 2
        self.raio_disputa = CAMPO.robo_lado + CAMPO.bola_diametro
        self._bola_ref: tuple[float, float, float] | None = None  # t, x, y
        self._limpando = False

    def alvo(self, estado: EstadoMundo) -> Ponto:
        bola = estado.bola
        y_previsto = bola.y + bola.vy * self.horizonte_s
        return self.x, max(-self.limite_y, min(self.limite_y, y_previsto))

    def _parar_limpeza(self) -> None:
        if self._limpando:
            self.condutor.reiniciar()
        self._limpando = False
        self._bola_ref = None

    def _deve_limpar(self, estado: EstadoMundo) -> bool:
        """Bola sem sair do lugar há tempo suficiente (tolera ruído de posição)."""
        bola = estado.bola
        if self._bola_ref is None or distancia(self._bola_ref[1:], (bola.x, bola.y)) > self.FOLGA_BOLA_PARADA_CM:
            self._bola_ref = (estado.t, bola.x, bola.y)
        disputada = any(
            distancia((a.x, a.y), (bola.x, bola.y)) < self.raio_disputa for a in estado.adversarios if a.visivel
        )
        espera = self.ESPERA_DISPUTADA_S if disputada else self.ESPERA_S
        return estado.t - self._bola_ref[0] >= espera

    @staticmethod
    def _bola_atras(bola: EstadoBola, robo: EstadoRobo) -> bool:
        """Bola entre o goleiro e o gol: andar de lado bateria nela para dentro."""
        return bola.x < robo.x - 1.0 and distancia((bola.x, bola.y), (robo.x, robo.y)) < 18.0

    @staticmethod
    def destino_da_retirada(bola: EstadoBola) -> Ponto:
        """Para longe do próprio gol: do fundo do gol para a bola e além."""
        dx, dy = bola.x + CAMPO.meio_x + 15.0, bola.y
        n = (dx * dx + dy * dy) ** 0.5 or 1.0
        return bola.x + 60.0 * dx / n, bola.y + 60.0 * dy / n

    def comando(self, estado: EstadoMundo, robo: EstadoRobo, bola_do_goleiro: bool) -> tuple[float, float]:
        bola = estado.bola
        if not bola.visivel or not robo.visivel:
            self._parar_limpeza()
            return 0.0, 0.0
        if not bola_do_goleiro or bola.vx < -self.VELOCIDADE_CHUTE_CM_S:
            self._parar_limpeza()
        elif not self._limpando:
            self._limpando = self._deve_limpar(estado) or self._bola_atras(bola, robo)
        if self._limpando:
            comando = self.condutor.comando(estado.t, bola, robo, self.destino_da_retirada(bola))
            if comando is not None:
                return comando
        return self.condutor.controle.comando(robo, self.alvo(estado))
