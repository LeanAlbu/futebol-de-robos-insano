"""Geometria do campo e conversões de unidade e de sistema de coordenadas.

Toda conversão (lado de ataque, cm <-> pixel de desenho, rpm -> cm/s) passa por
aqui. A conversão pixel da câmera -> cm é a homografia da visão (Fase 2).

Lado de ataque: a estratégia sempre pensa atacando para +x. Quando o time ataca
para a esquerda, o estado é girado 180° em torno do centro do campo. A rotação
preserva frente/trás e esquerda/direita do robô, então os comandos de roda não
precisam de conversão nenhuma na volta.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from vss.modelos import EstadoBola, EstadoMundo, EstadoRobo

Ponto = tuple[float, float]


@dataclass(frozen=True)
class Campo:
    """Medidas oficiais em cm (Regras IEEE VSSS Série B 2021, Figura 1)."""

    comprimento: float = 150.0  # eixo x, de linha do gol a linha do gol
    largura: float = 130.0  # eixo y
    gol_largura: float = 40.0
    gol_profundidade: float = 10.0  # fora dos 150
    area_largura: float = 70.0  # ao longo da linha do gol
    area_profundidade: float = 15.0  # para dentro do campo
    arco_corda: float = 20.0  # sobre a linha da área
    arco_flecha: float = 5.0  # para fora da área
    raio_circulo_central: float = 20.0
    triangulo_canto: float = 7.0  # catetos
    parede_altura: float = 5.0
    parede_espessura: float = 2.5
    marca_da_linha_do_gol: float = 37.5  # cruzes de bola livre, tiro livre e pênalti
    marca_bl_da_parede: float = 25.0  # cruzes de bola livre, da parede lateral
    circulo_bl_dx: float = 20.0  # círculos de bola livre, de cada lado da cruz
    bola_diametro: float = 4.27
    robo_lado: float = 7.5

    @property
    def meio_x(self) -> float:
        """x da linha do gol adversário (75)."""
        return self.comprimento / 2

    @property
    def meio_y(self) -> float:
        """y da parede de cima (65)."""
        return self.largura / 2

    @property
    def gol_adversario(self) -> Ponto:
        return (self.meio_x, 0.0)

    @property
    def gol_proprio(self) -> Ponto:
        return (-self.meio_x, 0.0)

    @property
    def raio_arco(self) -> float:
        """Raio do círculo que forma o arco da área (12,5 cm)."""
        c, f = self.arco_corda, self.arco_flecha
        return (c * c / 4 + f * f) / (2 * f)


CAMPO = Campo()


# --- ângulos e distâncias ---------------------------------------------------


def normalizar_angulo(a: float) -> float:
    """Leva ``a`` (rad) para o intervalo (-π, π]."""
    r = math.fmod(a, 2 * math.pi)
    if r <= -math.pi:
        r += 2 * math.pi
    elif r > math.pi:
        r -= 2 * math.pi
    return r


def diferenca_angular(a: float, b: float) -> float:
    """Menor ângulo que leva ``b`` até ``a``, em (-π, π]."""
    return normalizar_angulo(a - b)


def distancia(p: Ponto, q: Ponto) -> float:
    return math.hypot(q[0] - p[0], q[1] - p[1])


def angulo_para(p: Ponto, q: Ponto) -> float:
    """Direção do vetor de ``p`` para ``q``, em (-π, π]."""
    return math.atan2(q[1] - p[1], q[0] - p[0])


# --- lado de ataque (rotação de 180° em torno do centro) ---------------------


def espelhar_ponto(p: Ponto) -> Ponto:
    return (-p[0], -p[1])


def espelhar_angulo(theta: float) -> float:
    return normalizar_angulo(theta + math.pi)


def _espelhar_robo(r: EstadoRobo) -> EstadoRobo:
    # w não muda: a rotação preserva o sentido de giro
    return replace(
        r, x=-r.x, y=-r.y, theta=espelhar_angulo(r.theta), vx=-r.vx, vy=-r.vy
    )


def _espelhar_bola(b: EstadoBola) -> EstadoBola:
    return replace(b, x=-b.x, y=-b.y, vx=-b.vx, vy=-b.vy)


def espelhar_mundo(estado: EstadoMundo) -> EstadoMundo:
    """Gira o estado inteiro 180° em torno do centro. Não altera o original."""
    return replace(
        estado,
        bola=_espelhar_bola(estado.bola),
        aliados={i: _espelhar_robo(r) for i, r in estado.aliados.items()},
        adversarios=[_espelhar_robo(r) for r in estado.adversarios],
    )


def para_referencia_do_time(
    estado: EstadoMundo, atacando_para_direita: bool
) -> EstadoMundo:
    """Converte do sistema da imagem para o do time (sempre atacando para +x).

    A conversão é a própria inversa: aplicar duas vezes volta ao original.
    """
    return estado if atacando_para_direita else espelhar_mundo(estado)


# --- cm <-> pixel, só para desenho (simulador e overlay) ---------------------


def cm_para_px(p: Ponto, escala_px_por_cm: float, origem_px: Ponto) -> tuple[int, int]:
    """Ponto do campo (cm) para pixel de tela. ``origem_px`` é o centro do campo.

    O y da tela cresce para baixo, o do campo para cima.
    """
    u = origem_px[0] + p[0] * escala_px_por_cm
    v = origem_px[1] - p[1] * escala_px_por_cm
    return (round(u), round(v))


def px_para_cm(p_px: Ponto, escala_px_por_cm: float, origem_px: Ponto) -> Ponto:
    """Inversa de :func:`cm_para_px`."""
    x = (p_px[0] - origem_px[0]) / escala_px_por_cm
    y = (origem_px[1] - p_px[1]) / escala_px_por_cm
    return (x, y)


# --- rodas -------------------------------------------------------------------


def rpm_para_cm_s(rpm: float, diametro_cm: float) -> float:
    """Velocidade linear da borda de uma roda de ``diametro_cm`` girando a ``rpm``."""
    return rpm * math.pi * diametro_cm / 60.0


# --- paralaxe ------------------------------------------------------------------


def corrigir_paralaxe(
    p: Ponto, abaixo_camera: Ponto, altura_camera_cm: float, altura_objeto_cm: float
) -> Ponto:
    """Corrige a posição de um objeto alto vista pela homografia do chão.

    A homografia projeta o topo do objeto no chão mais longe do centro do que
    ele está. ``abaixo_camera`` é o ponto do chão logo abaixo da câmera.
    """
    if altura_camera_cm <= altura_objeto_cm:
        raise ValueError("a câmera precisa estar acima do objeto")
    k = (altura_camera_cm - altura_objeto_cm) / altura_camera_cm
    cx, cy = abaixo_camera
    return (cx + (p[0] - cx) * k, cy + (p[1] - cy) * k)


# --- regiões do campo --------------------------------------------------------


def na_area(p: Ponto, propria: bool = True, campo: Campo = CAMPO) -> bool:
    """O ponto (sistema do time) está na área do gol: retângulo + arco?

    ``propria=False`` testa a área adversária. Pontos dentro do gol (além da
    linha do gol) não contam.
    """
    x, y = p if propria else espelhar_ponto(p)
    linha_gol = -campo.meio_x
    linha_area = linha_gol + campo.area_profundidade
    if linha_gol <= x <= linha_area and abs(y) <= campo.area_largura / 2:
        return True
    raio = campo.raio_arco
    centro_x = linha_area + campo.arco_flecha - raio
    return x > linha_area and (x - centro_x) ** 2 + y**2 <= raio**2


def _limitar(p: Ponto, meio: float, campo: Campo) -> Ponto:
    """Ponto mais próximo onde o centro de um corpo de meia-largura ``meio`` cabe."""
    x, y = p
    if abs(y) <= campo.gol_largura / 2 - meio:  # na faixa da boca do gol dá para entrar no gol
        limite_x = campo.meio_x + campo.gol_profundidade - meio
    else:
        limite_x = campo.meio_x - meio
    limite_y = campo.meio_y - meio
    return max(-limite_x, min(limite_x, x)), max(-limite_y, min(limite_y, y))


def limitar_bola(p: Ponto, campo: Campo = CAMPO) -> Ponto:
    """Onde o centro da bola fica se for empurrado até ``p``: escorrega nas paredes e nos
    triângulos dos cantos."""
    raio = campo.bola_diametro / 2
    x, y = _limitar(p, raio, campo)
    # hipotenusa do canto: |x| + |y| = meio_x + meio_y - triângulo, recuada do raio da bola
    excesso = abs(x) + abs(y) - (campo.meio_x + campo.meio_y - campo.triangulo_canto - raio * math.sqrt(2))
    if excesso > 0 and abs(y) > campo.gol_largura / 2:
        x -= math.copysign(excesso / 2, x)
        y -= math.copysign(excesso / 2, y)
    return x, y


def limitar_robo(p: Ponto, folga_cm: float = 0.5, campo: Campo = CAMPO) -> Ponto:
    """Ponto mais próximo onde o robô cabe, alinhado com as paredes."""
    meio = campo.robo_lado / 2 + folga_cm
    x, y = _limitar(p, meio, campo)
    excesso = abs(x) + abs(y) - (campo.meio_x + campo.meio_y - campo.triangulo_canto - 2 * meio)
    if excesso > 0 and abs(y) > campo.gol_largura / 2:
        x -= math.copysign(excesso / 2, x)
        y -= math.copysign(excesso / 2, y)
    return x, y


def robo_cabe(p: Ponto, folga_cm: float = 0.5, campo: Campo = CAMPO) -> bool:
    """O centro do robô pode estar em ``p`` sem entrar na parede?"""
    return distancia(p, limitar_robo(p, folga_cm, campo)) < 1e-6


def distancia_ao_segmento(p: Ponto, a: Ponto, b: Ponto) -> float:
    """Distância de ``p`` ao segmento ``a``-``b``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dy * dy
    t = 0.0 if n2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n2))
    return distancia(p, (a[0] + t * dx, a[1] + t * dy))
