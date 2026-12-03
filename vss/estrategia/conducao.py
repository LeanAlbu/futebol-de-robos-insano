"""Levar a bola: escolher para onde empurrar, contornar até ficar atrás e empurrar.

Usado pelo atacante e pelo goleiro. Três ideias para o robô nunca ficar parado:

- o contorno anda em volta da bola (o alvo está sempre adiante no círculo, até
  o ponto de trás), então não existe ponto de desvio onde ele "chega" e fica;
- a direção do empurrão é escolhida entre as que o robô consegue alcançar: bola
  encostada na parede é levada ao longo dela, e nunca para o próprio gol;
- se mesmo assim nada se mexe, :class:`Destravar` manda uma manobra curta.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from vss.configuracao import ConfigRobo
from vss.controle.ir_para_pose import IrParaPose
from vss.geometria import (
    CAMPO,
    Ponto,
    angulo_para,
    diferenca_angular,
    distancia,
    distancia_ao_segmento,
    limitar_bola,
    limitar_robo,
    robo_cabe,
)
from vss.modelos import EstadoBola, EstadoRobo

CONTATO = CAMPO.robo_lado / 2 + CAMPO.bola_diametro / 2  # centro a centro, face encostada
ATRAS = CONTATO + 3.0  # ponto de abordagem, atrás da bola
RAIO_LIVRE = CAMPO.robo_lado / math.sqrt(2) + CAMPO.bola_diametro / 2 + 0.3  # robô gira sem tocar
RAIO_CONTORNO = 10.0
PASSO_CONTORNO = math.radians(60)  # quanto o alvo fica adiante no círculo
NOTA_DE_CANTO = 0.3  # abaixo disso, com a bola na parede, é melhor girar nela do que empurrar
GIRO = 0.9  # comando das rodas no giro
ALCANCE_GIRO = RAIO_LIVRE - 0.4  # mais perto que isso, a quina do robô acerta a bola ao girar

Permitido = Callable[[Ponto], bool]


def qualquer_lugar(_p: Ponto) -> bool:
    return True


@dataclass(frozen=True)
class Empurrao:
    """Direção unitária do empurrão e nota (1 = leva a bola direto para o destino)."""

    ux: float
    uy: float
    nota: float

    def ponto_atras(self, bola: Ponto) -> Ponto:
        return bola[0] - ATRAS * self.ux, bola[1] - ATRAS * self.uy


def _perto_do_proprio_gol(p: Ponto) -> bool:
    return p[0] < -CAMPO.meio_x + 15.0 and abs(p[1]) < CAMPO.gol_largura / 2 + 8.0


def ameaca_o_proprio_gol(bola: Ponto, ux: float, uy: float) -> bool:
    """Empurrar nessa direção leva a bola à boca do próprio gol, direto ou pela parede?"""
    if _perto_do_proprio_gol(bola):  # já está lá: só não pode ir para dentro
        return ux < -1e-6
    if ux < -1e-6:
        y_na_linha = bola[1] + uy * (-CAMPO.meio_x - bola[0]) / ux
        if abs(y_na_linha) < CAMPO.gol_largura / 2 + 8.0:
            return True
    return any(_perto_do_proprio_gol(limitar_bola((bola[0] + d * ux, bola[1] + d * uy))) for d in range(6, 61, 6))


def escolher_empurrao(
    bola: Ponto, destino: Ponto, permitido: Permitido = qualquer_lugar, anterior: Empurrao | None = None
) -> Empurrao | None:
    """Melhor direção alcançável para levar a bola na direção de ``destino``.

    A nota é quanto a bola anda para o destino (já escorregando nas paredes).
    ``permitido`` proíbe pontos para o robô (ex.: a própria área).
    """
    n = distancia(bola, destino) or 1.0
    gx, gy = (destino[0] - bola[0]) / n, (destino[1] - bola[1]) / n
    candidatas = [(gx, gy)] + [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(0, 360, 10)]
    melhor: Empurrao | None = None
    melhor_valor = -math.inf
    for ux, uy in candidatas:
        atras = (bola[0] - ATRAS * ux, bola[1] - ATRAS * uy)
        if not robo_cabe(atras) or not permitido(atras) or ameaca_o_proprio_gol(bola, ux, uy):
            continue
        fim = limitar_bola((bola[0] + 6.0 * ux, bola[1] + 6.0 * uy))
        if distancia(fim, bola) < 1.5:  # só espremeria a bola na parede
            continue
        nota = ((fim[0] - bola[0]) * gx + (fim[1] - bola[1]) * gy) / 6.0
        valor = nota
        if anterior is not None and ux * anterior.ux + uy * anterior.uy > 0.97:
            valor += 0.08  # histerese: não troca de direção por ruído
        if valor > melhor_valor:
            melhor, melhor_valor = Empurrao(ux, uy, nota), valor
    return melhor


class Destravar:
    """Manobra curta quando o robô ou a bola ficam presos durante a condução."""

    ROBO_PARADO_S = 1.0
    BOLA_PARADA_S = 2.5
    DURACAO_S = 0.45

    def __init__(self) -> None:
        self._robo_ref: tuple[float, float, float, float] | None = None  # t, x, y, theta
        self._bola_ref: tuple[float, float, float] | None = None
        self._ate = -math.inf
        self._manobra = (0.0, 0.0)
        self._lado = 1.0
        self.vezes = 0

    def reiniciar(self) -> None:
        self._robo_ref = self._bola_ref = None
        self._ate = -math.inf

    def comando(self, t: float, robo: EstadoRobo, bola: EstadoBola, empurrao: Empurrao) -> tuple[float, float] | None:
        """Comando da manobra em andamento, ou ``None`` se está tudo andando."""
        if t < self._ate:
            return self._manobra
        r = self._robo_ref
        mexeu = r is None or distancia((r[1], r[2]), (robo.x, robo.y)) > 1.5 or abs(diferenca_angular(robo.theta, r[3])) > 0.35
        if mexeu:
            self._robo_ref = (t, robo.x, robo.y, robo.theta)
        b = self._bola_ref
        perto = distancia((robo.x, robo.y), (bola.x, bola.y)) < 14.0
        if b is None or not perto or distancia((b[1], b[2]), (bola.x, bola.y)) > 2.5:
            self._bola_ref = (t, bola.x, bola.y)

        rx, ry = bola.x - robo.x, bola.y - robo.y
        if t - self._bola_ref[0] > self.BOLA_PARADA_S:  # perto da bola e ela não sai do lugar: gira nela
            giro = math.copysign(1.0, rx * empurrao.uy - ry * empurrao.ux or self._lado)
            self._iniciar(t, (-0.9 * giro, 0.9 * giro))
            return self._manobra
        if t - self._robo_ref[0] > self.ROBO_PARADO_S:  # preso: afasta da bola, virando um pouco
            frente = rx * math.cos(robo.theta) + ry * math.sin(robo.theta) >= 0
            v = -0.55 if frente else 0.55
            self._lado = -self._lado
            self._iniciar(t, (v * (1.0 if self._lado > 0 else 0.6), v * (0.6 if self._lado > 0 else 1.0)))
            return self._manobra
        return None

    def _iniciar(self, t: float, manobra: tuple[float, float]) -> None:
        self._manobra, self._ate = manobra, t + self.DURACAO_S
        self._robo_ref = self._bola_ref = None
        self.vezes += 1


class Condutor:
    """Leva a bola para um destino. Um por robô: guarda direção, lado do contorno e fase."""

    def __init__(self, config: ConfigRobo) -> None:
        self.controle = IrParaPose.para_robo(config)
        self.destravar = Destravar()
        self.empurrando = False
        self.empurrao: Empurrao | None = None
        self._sentido = 1.0
        self._girar_ate = -math.inf
        self._giro = (0.0, 0.0)
        self._giro_ref: Ponto = (0.0, 0.0)  # onde a bola estava no primeiro giro
        self._giros = 0
        self._sem_giro_ate = -math.inf

    def reiniciar(self) -> None:
        self.empurrando = False
        self.empurrao = None
        self._girar_ate = -math.inf
        self.destravar.reiniciar()

    def alvo(self, bola: EstadoBola, robo: EstadoRobo, destino: Ponto, permitido: Permitido = qualquer_lugar) -> Ponto | None:
        """Próximo ponto do robô, ou ``None`` se não há empurrão possível."""
        p, b = (robo.x, robo.y), (bola.x, bola.y)
        if not self.empurrando:  # na abordagem, mira onde a bola vai estar
            adiante = min(0.35, distancia(p, b) / 100.0)
            b = limitar_bola((bola.x + bola.vx * adiante, bola.y + bola.vy * adiante))
        self.empurrao = escolher_empurrao(b, destino, permitido, self.empurrao)
        if self.empurrao is None:
            self.empurrando = False
            return None
        u = self.empurrao
        atras = (b[0] - p[0]) * u.ux + (b[1] - p[1]) * u.uy
        lateral = abs((p[0] - b[0]) * u.uy - (p[1] - b[1]) * u.ux)
        if self.empurrando:
            self.empurrando = atras > 1.5 and lateral < 5.0 and atras < ATRAS + 12.0
        else:
            # folga maior que a tolerância de chegada do controle: quem chega atrás da bola, empurra
            self.empurrando = CONTATO - 1.5 < atras < ATRAS + 6.0 and lateral < 3.2
        if self.empurrando:
            return limitar_robo((b[0] + 25.0 * u.ux, b[1] + 25.0 * u.uy))
        return self._contornar(p, b, u.ponto_atras(b), permitido)

    def _contornar(self, p: Ponto, b: Ponto, atras: Ponto, permitido: Permitido) -> Ponto:
        """Vai direto se o caminho não passa pela bola; senão anda em volta dela."""
        if distancia_ao_segmento(b, p, atras) >= RAIO_LIVRE:
            return atras
        fi_robo, fi_atras = angulo_para(b, p), angulo_para(b, atras)

        def no_circulo(angulo: float) -> Ponto:
            return b[0] + RAIO_CONTORNO * math.cos(angulo), b[1] + RAIO_CONTORNO * math.sin(angulo)

        opcoes = []
        for sentido in (1.0, -1.0):
            falta = (sentido * (fi_atras - fi_robo)) % (2 * math.pi)
            pontos = [no_circulo(fi_robo + sentido * falta * k / 8) for k in range(1, 8)]
            bloqueados = sum(not robo_cabe(q) or not permitido(q) for q in pontos)
            custo = falta + 2.0 * bloqueados - (0.7 if sentido == self._sentido else 0.0)
            opcoes.append((custo, falta, sentido))
        _, falta, self._sentido = min(opcoes)
        if falta < math.radians(25):  # já está praticamente atrás
            return atras
        return limitar_robo(no_circulo(fi_robo + self._sentido * min(falta, PASSO_CONTORNO)))

    def comando(
        self, t: float, bola: EstadoBola, robo: EstadoRobo, destino: Ponto, permitido: Permitido = qualquer_lugar
    ) -> tuple[float, float] | None:
        """Comando das rodas, ou ``None`` se não há nada a fazer com a bola."""
        if t < self._girar_ate:
            return self._giro
        alvo = self.alvo(bola, robo, destino, permitido)
        if self.empurrao is None or self.empurrao.nota < NOTA_DE_CANTO:
            de_canto = self._tirar_do_canto(t, bola, robo, permitido)
            if de_canto is not None:
                return de_canto
        if alvo is None:
            self.destravar.reiniciar()
            return None
        manobra = self.destravar.comando(t, robo, bola, self.empurrao)
        if manobra is not None:
            self.controle.reiniciar()
            return manobra
        return self.controle.comando(robo, alvo)

    def _tirar_do_canto(
        self, t: float, bola: EstadoBola, robo: EstadoRobo, permitido: Permitido
    ) -> tuple[float, float] | None:
        """Bola na parede sem bom empurrão: encosta nela por dentro do campo e gira.

        O giro joga a bola para o ataque; no próprio campo, para a lateral, longe do gol.
        """
        b = (bola.x, bola.y)
        dentro = limitar_robo(b, 0.2)
        recuo = distancia(b, dentro)
        if recuo < 1.0 or t < self._sem_giro_ate:
            return None
        # alvo quase dentro da bola: o robô só para quando encosta nela de verdade
        encosto = limitar_robo((b[0] + (dentro[0] - b[0]) / recuo * 3.0, b[1] + (dentro[1] - b[1]) / recuo * 3.0), 0.2)
        if not permitido(encosto):
            return None
        if distancia((robo.x, robo.y), b) > ALCANCE_GIRO:
            if distancia_ao_segmento(b, (robo.x, robo.y), encosto) < 4.0:
                return None  # a bola está no caminho: contorna primeiro
            return self.controle.comando(robo, encosto)
        # na metade do ataque a bola tem que ir para o centro (gol); na nossa, para a lateral
        para_y = -bola.y if bola.x > 0 else bola.y
        ux, uy = (0.4, math.copysign(0.92, para_y)) if abs(bola.x) > CAMPO.meio_x - 12.0 else (1.0, 0.0)
        rx, ry = bola.x - robo.x, bola.y - robo.y
        sentido = math.copysign(1.0, rx * uy - ry * ux)
        if distancia(self._giro_ref, b) > 2.5:
            self._giro_ref, self._giros = b, 0
        self._giros += 1
        if self._giros > 4:  # girar não está adiantando: volta ao empurrão normal por um tempo
            self._giros, self._sem_giro_ate = 0, t + 2.0
            return None
        self._giro, self._girar_ate = (-GIRO * sentido, GIRO * sentido), t + 0.3
        self.empurrando = False
        self.controle.reiniciar()
        return self._giro
