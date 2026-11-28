"""Dataclasses do estado do mundo e dos comandos.

Unidades: cm, rad, segundos. Sistema do campo: origem no centro, x positivo
para o gol adversário, y positivo para cima, ângulo anti-horário a partir de +x.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class CorTime(Enum):
    """Cor do time, sorteada antes de cada partida."""

    AZUL = "azul"
    AMARELO = "amarelo"


class FaseJogo(Enum):
    """Fase da máquina de estados do jogo (seção 8.1 do CLAUDE.md)."""

    PARADO = "parado"
    POSICIONANDO = "posicionando"
    JOGANDO = "jogando"


class BolaParada(Enum):
    """Tipos de bola parada que exigem posicionamento automático."""

    INICIO = "inicio"
    TIRO_LIVRE = "tiro_livre"
    PENALTI = "penalti"
    TIRO_DE_META = "tiro_de_meta"
    BOLA_LIVRE = "bola_livre"


@dataclass(frozen=True)
class EstadoJogo:
    """Estado do jogo, trocado pelo operador quando o juiz autoriza."""

    fase: FaseJogo = FaseJogo.PARADO
    bola_parada: BolaParada | None = None  # só em POSICIONANDO
    nossa_posse: bool | None = None  # None na bola livre (ninguém tem a posse)


@dataclass
class EstadoBola:
    """Bola em cm e cm/s. ``t`` é o instante da última detecção."""

    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    visivel: bool = False
    t: float = 0.0


@dataclass
class EstadoRobo:
    """Pose (cm, rad) e velocidades (cm/s, rad/s) de um robô."""

    id: int
    x: float
    y: float
    theta: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    w: float = 0.0
    visivel: bool = True


@dataclass
class EstadoMundo:
    """Tudo o que a estratégia recebe a cada quadro."""

    t: float
    bola: EstadoBola
    aliados: dict[int, EstadoRobo]
    adversarios: list[EstadoRobo]  # sem theta confiável
    estado_jogo: EstadoJogo


@dataclass(frozen=True)
class ComandoRoda:
    """Velocidade de cada roda, normalizada em [-1, 1].

    A conversão para PWM e os limites de cada robô ficam fora daqui
    (``robos.yaml`` e firmware). A saturação é feita antes, na cinemática.
    """

    id: int
    v_esq: float
    v_dir: float

    def __post_init__(self) -> None:
        for nome, valor in (("v_esq", self.v_esq), ("v_dir", self.v_dir)):
            if math.isnan(valor) or not -1.0 <= valor <= 1.0:
                raise ValueError(
                    f"ComandoRoda(id={self.id}): {nome}={valor} fora de [-1, 1]"
                )

    @classmethod
    def parado(cls, id: int) -> ComandoRoda:
        """Comando de rodas paradas para o robô ``id``."""
        return cls(id, 0.0, 0.0)
