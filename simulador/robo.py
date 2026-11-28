"""Comportamento e desenho do robô controlado pelo jogador."""

import math

import pygame

from .config import (
    ALTURA,
    AMARELO_FRENTE,
    AZUL_ROBO,
    LARGURA,
    PRETO,
)


class Robo:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.raio = 22
        self.angulo = 0
        self.velocidade = 0
        self.vel_max = 5
        self.vel_rotacao = 4

    def atualizar(self, teclas):
        if teclas[pygame.K_LEFT] or teclas[pygame.K_a]:
            self.angulo -= self.vel_rotacao
        if teclas[pygame.K_RIGHT] or teclas[pygame.K_d]:
            self.angulo += self.vel_rotacao

        if teclas[pygame.K_UP] or teclas[pygame.K_w]:
            self.velocidade = self.vel_max
        elif teclas[pygame.K_DOWN] or teclas[pygame.K_s]:
            self.velocidade = -self.vel_max * 0.6
        else:
            self.velocidade *= 0.85

        rad = math.radians(self.angulo)
        self.x += math.cos(rad) * self.velocidade
        self.y += math.sin(rad) * self.velocidade

        margem = 40 + self.raio
        self.x = max(margem, min(LARGURA - margem, self.x))
        self.y = max(margem, min(ALTURA - margem, self.y))

    def desenhar(self, tela):
        pygame.draw.circle(tela, AZUL_ROBO, (int(self.x), int(self.y)), self.raio)
        pygame.draw.circle(tela, PRETO, (int(self.x), int(self.y)), self.raio, 2)

        rad = math.radians(self.angulo)
        frente_x = self.x + math.cos(rad) * (self.raio - 4)
        frente_y = self.y + math.sin(rad) * (self.raio - 4)
        pygame.draw.circle(
            tela, AMARELO_FRENTE, (int(frente_x), int(frente_y)), 6
        )
