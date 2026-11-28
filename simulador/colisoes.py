"""Regras de colisão entre o robô e a bola."""

import math


def verificar_colisao_e_chute(robo, bola, chutar):
    dx = bola.x - robo.x
    dy = bola.y - robo.y
    distancia = math.hypot(dx, dy)
    soma_raios = robo.raio + bola.raio

    if distancia < soma_raios and distancia > 0:
        nx = dx / distancia
        ny = dy / distancia

        sobreposicao = soma_raios - distancia
        bola.x += nx * sobreposicao
        bola.y += ny * sobreposicao

        forca = 14 if chutar else max(abs(robo.velocidade) * 1.4, 2.5)
        bola.vx = nx * forca
        bola.vy = ny * forca
