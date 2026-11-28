"""Ponto de entrada: inicializa e executa o jogo."""

import pygame

from .bola import Bola
from .campo import desenhar_campo
from .colisoes import verificar_colisao_e_chute
from .config import ALTURA, BRANCO, LARGURA
from .robo import Robo


def main():
    pygame.init()
    tela = pygame.display.set_mode((LARGURA, ALTURA))
    pygame.display.set_caption("Simulação de Robô e Bola - Pygame")

    relogio = pygame.time.Clock()
    robo = Robo(LARGURA // 4, ALTURA // 2)
    bola = Bola(LARGURA // 2, ALTURA // 2)
    fonte = pygame.font.SysFont("Arial", 18, bold=True)

    rodando = True
    while rodando:
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                rodando = False
            elif evento.type == pygame.KEYDOWN and evento.key == pygame.K_r:
                robo = Robo(LARGURA // 4, ALTURA // 2)
                bola = Bola(LARGURA // 2, ALTURA // 2)

        teclas = pygame.key.get_pressed()
        chutar = teclas[pygame.K_SPACE]

        robo.atualizar(teclas)
        verificar_colisao_e_chute(robo, bola, chutar)
        bola.atualizar()

        desenhar_campo(tela)
        bola.desenhar(tela)
        robo.desenhar(tela)

        texto_controles = fonte.render(
            "Controles: Setas ou WASD = Mover | Espaço (ao tocar na bola) = Chutar | R = Resetar",
            True,
            BRANCO,
        )
        tela.blit(texto_controles, (45, 10))

        pygame.display.flip()
        relogio.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()
