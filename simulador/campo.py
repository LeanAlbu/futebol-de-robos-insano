"""Desenho do campo de futebol."""

import pygame

from .config import ALTURA, BRANCO, LARGURA, VERDE_ESCURO, VERDE_GRAMA


def desenhar_campo(tela):
    tela.fill(VERDE_ESCURO)
    pygame.draw.rect(tela, VERDE_GRAMA, (40, 40, LARGURA - 80, ALTURA - 80))
    pygame.draw.rect(tela, BRANCO, (40, 40, LARGURA - 80, ALTURA - 80), 3)
    pygame.draw.line(
        tela, BRANCO, (LARGURA // 2, 40), (LARGURA // 2, ALTURA - 40), 3
    )
    pygame.draw.circle(tela, BRANCO, (LARGURA // 2, ALTURA // 2), 70, 3)
    pygame.draw.circle(tela, BRANCO, (LARGURA // 2, ALTURA // 2), 5)
    pygame.draw.rect(tela, BRANCO, (40, ALTURA // 2 - 110, 100, 220), 3)
    pygame.draw.rect(
        tela, BRANCO, (LARGURA - 140, ALTURA // 2 - 110, 100, 220), 3
    )
    pygame.draw.rect(tela, BRANCO, (20, ALTURA // 2 - 60, 20, 120), 3)
    pygame.draw.rect(
        tela, BRANCO, (LARGURA - 40, ALTURA // 2 - 60, 20, 120), 3
    )
