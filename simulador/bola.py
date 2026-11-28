"""Comportamento e desenho da bola."""

import pygame

from .config import ALTURA, LARGURA, LARANJA_BOLA, PRETO


class Bola:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.raio = 12
        self.vx = 0
        self.vy = 0
        self.atrito = 0.985

    def atualizar(self):
        self.x += self.vx
        self.y += self.vy

        self.vx *= self.atrito
        self.vy *= self.atrito

        if abs(self.vx) < 0.05:
            self.vx = 0
        if abs(self.vy) < 0.05:
            self.vy = 0

        margem = 40 + self.raio
        if self.x <= margem:
            self.x = margem
            self.vx *= -0.8
        elif self.x >= LARGURA - margem:
            self.x = LARGURA - margem
            self.vx *= -0.8

        if self.y <= margem:
            self.y = margem
            self.vy *= -0.8
        elif self.y >= ALTURA - margem:
            self.y = ALTURA - margem
            self.vy *= -0.8

    def desenhar(self, tela):
        pygame.draw.circle(tela, LARANJA_BOLA, (int(self.x), int(self.y)), self.raio)
        pygame.draw.circle(tela, PRETO, (int(self.x), int(self.y)), self.raio, 2)
