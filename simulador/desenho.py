"""Desenho do campo oficial e do mundo simulado com pygame, em escala configurável."""

from __future__ import annotations

import math

import pygame

from vss.geometria import CAMPO, Campo, Ponto, cm_para_px, px_para_cm
from vss.visao.overlay import linhas_campo_cm

from .fisica import MundoSimulado, poligono_campo

FUNDO = (45, 45, 50)
PAREDE = (110, 110, 115)
CHAO = (18, 18, 18)
LINHA = (235, 235, 235)
MARCA = (150, 150, 150)
LARANJA = (255, 140, 0)
CORES_TIME = {"azul": (30, 110, 255), "amarelo": (250, 210, 0)}
OUTRA = {"azul": "amarelo", "amarelo": "azul"}
ALVO = (0, 230, 120)
ALTURA_HUD = 86


class Desenhista:
    def __init__(self, escala_px_por_cm: float, campo: Campo = CAMPO, margem_px: int = 20) -> None:
        self.escala = escala_px_por_cm
        self.campo = campo
        externo_x = campo.meio_x + campo.gol_profundidade + campo.parede_espessura
        externo_y = campo.meio_y + campo.parede_espessura
        self.tamanho = (
            int(2 * externo_x * self.escala) + 2 * margem_px,
            int(2 * externo_y * self.escala) + 2 * margem_px + ALTURA_HUD,
        )
        self.origem = (self.tamanho[0] / 2, margem_px + externo_y * self.escala)

    def px(self, p: Ponto) -> tuple[int, int]:
        return cm_para_px(p, self.escala, self.origem)

    def cm(self, p_px: tuple[int, int]) -> Ponto:
        return px_para_cm(p_px, self.escala, self.origem)

    def _retangulo(self, x0: float, y0: float, x1: float, y1: float) -> pygame.Rect:
        a, b = self.px((x0, y1)), self.px((x1, y0))
        return pygame.Rect(a, (b[0] - a[0], b[1] - a[1]))

    def campo_oficial(self, tela: pygame.Surface) -> None:
        c, p = self.campo, self.campo.parede_espessura
        tela.fill(FUNDO)
        pygame.draw.rect(tela, PAREDE, self._retangulo(-c.meio_x - p, -c.meio_y - p, c.meio_x + p, c.meio_y + p))
        gx = c.meio_x + c.gol_profundidade + p
        gy = c.gol_largura / 2 + p
        pygame.draw.rect(tela, PAREDE, self._retangulo(-gx, -gy, gx, gy))
        pygame.draw.polygon(tela, CHAO, [self.px(q) for q in poligono_campo(c)])
        espessura = max(1, round(0.3 * self.escala))
        for linha in linhas_campo_cm(c)[1:]:  # o contorno já é a parede
            pygame.draw.lines(tela, LINHA, False, [self.px(q) for q in linha], espessura)
        for s in (-1, 1):
            pygame.draw.line(tela, LINHA, self.px((s * c.meio_x, c.gol_largura / 2)), self.px((s * c.meio_x, -c.gol_largura / 2)), espessura)
        xm = c.meio_x - c.marca_da_linha_do_gol
        ybl = c.meio_y - c.marca_bl_da_parede
        for sx in (-1, 1):
            self._cruz(tela, (sx * xm, 0.0))
            for sy in (-1, 1):
                self._cruz(tela, (sx * xm, sy * ybl))
                for dx in (-c.circulo_bl_dx, c.circulo_bl_dx):
                    pygame.draw.circle(tela, MARCA, self.px((sx * xm + dx, sy * ybl)), max(2, round(0.8 * self.escala)))

    def _cruz(self, tela: pygame.Surface, p: Ponto, tamanho_cm: float = 1.5) -> None:
        x, y = p
        pygame.draw.line(tela, MARCA, self.px((x - tamanho_cm, y)), self.px((x + tamanho_cm, y)), 2)
        pygame.draw.line(tela, MARCA, self.px((x, y - tamanho_cm)), self.px((x, y + tamanho_cm)), 2)

    def robo(self, tela: pygame.Surface, x: float, y: float, theta: float, cor_time: str, rotulo: str) -> None:
        """Quadrado de 7,5 cm visto de cima: faixa do time atrás, marca branca na frente."""
        meio = self.campo.robo_lado / 2
        c, s = math.cos(theta), math.sin(theta)

        def pontos(lista: list[Ponto]) -> list[tuple[int, int]]:
            return [self.px((x + c * a - s * b, y + s * a + c * b)) for a, b in lista]

        pygame.draw.polygon(tela, (35, 35, 35), pontos([(meio, meio), (-meio, meio), (-meio, -meio), (meio, -meio)]))
        pygame.draw.polygon(tela, CORES_TIME[cor_time], pontos([(-0.3, meio), (-meio, meio), (-meio, -meio), (-0.3, -meio)]))
        pygame.draw.polygon(tela, LINHA, pontos([(meio, meio), (-meio, meio), (-meio, -meio), (meio, -meio)]), 1)
        pygame.draw.line(tela, LINHA, *pontos([(1.0, 0.0), (meio, 0.0)]), 3)
        fonte = pygame.font.Font(None, 20)
        tela.blit(fonte.render(rotulo, True, LINHA), self.px((x + 4.5, y + 6.0)))

    def mundo(
        self, tela: pygame.Surface, mundo: MundoSimulado, cor_time: str,
        marcadores: list[tuple[Ponto, tuple[int, int, int]]] = (), trilha: list[Ponto] = (),
    ) -> None:
        self.campo_oficial(tela)
        if len(trilha) > 1:
            pygame.draw.lines(tela, (90, 90, 160), False, [self.px(p) for p in trilha], 1)
        for r in mundo.robos:
            cor = cor_time if r.aliado else OUTRA[cor_time]
            rotulo = str(r.id) if r.aliado else f"adv {r.comportamento}"
            self.robo(tela, r.x, r.y, r.theta, cor, rotulo)
        b = mundo.bola
        pygame.draw.circle(tela, LARANJA, self.px((b.x, b.y)), max(2, round(self.campo.bola_diametro / 2 * self.escala)))
        for p, cor in marcadores:
            u, v = self.px(p)
            pygame.draw.line(tela, cor, (u - 8, v), (u + 8, v), 2)
            pygame.draw.line(tela, cor, (u, v - 8), (u, v + 8), 2)
            pygame.draw.circle(tela, cor, (u, v), max(3, round(1.5 * self.escala)), 1)

    def hud(self, tela: pygame.Surface, linhas: list[str]) -> None:
        fonte = pygame.font.Font(None, 22)
        y = self.tamanho[1] - ALTURA_HUD + 6
        for texto in linhas[:4]:
            tela.blit(fonte.render(texto, True, LINHA), (12, y))
            y += 19
