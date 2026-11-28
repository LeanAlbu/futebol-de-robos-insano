"""Janela do simulador usada pelo ``main.py`` (Fase 0).

Nesta fase ela só desenha o campo antigo e mostra o estado do loop. A física
em cm, o campo oficial e os robôs de tração diferencial entram na Fase 1.

Não há nenhuma tecla que mova robô: só ESC (ou fechar a janela) para sair.
"""

from __future__ import annotations

import os
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from vss.modelos import (  # noqa: E402
    ComandoRoda,
    EstadoBola,
    EstadoJogo,
    EstadoMundo,
)

from .campo import desenhar_campo  # noqa: E402
from .config import ALTURA, BRANCO, LARGURA  # noqa: E402


class SessaoSimulador:
    """Mundo simulado compartilhado por ``FonteSimulador`` e ``AtuadorSimulador``."""

    def __init__(self, fps: int = 60) -> None:
        self.fps = fps
        self.ativa = False
        self.comandos: dict[int, ComandoRoda] = {}
        self.estado_jogo = EstadoJogo()
        self._tela: pygame.Surface | None = None
        self._relogio: pygame.time.Clock | None = None
        self._fonte_hud: pygame.font.Font | None = None
        self._t0 = 0.0

    def abrir(self) -> None:
        pygame.init()
        self._tela = pygame.display.set_mode((LARGURA, ALTURA))
        pygame.display.set_caption("VSSS - simulador (Fase 0)")
        self._relogio = pygame.time.Clock()
        self._fonte_hud = pygame.font.Font(None, 24)
        self._t0 = time.perf_counter()
        self.ativa = True

    def passo(self) -> EstadoMundo | None:
        """Processa eventos, desenha e espera o próximo quadro. ``None`` = janela fechada."""
        if not self.ativa:
            return None
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT or (
                evento.type == pygame.KEYDOWN and evento.key == pygame.K_ESCAPE
            ):
                self.ativa = False
                return None
        self._desenhar()
        pygame.display.flip()
        self._relogio.tick(self.fps)
        return self._estado()

    def aplicar(self, comandos: list[ComandoRoda]) -> None:
        """Guarda os comandos. A Fase 1 passa a integrá-los na física."""
        for c in comandos:
            self.comandos[c.id] = c

    def fechar(self) -> None:
        if self._tela is not None:
            pygame.quit()
            self._tela = None
        self.ativa = False

    def _estado(self) -> EstadoMundo:
        t = time.perf_counter() - self._t0
        return EstadoMundo(
            t=t,
            bola=EstadoBola(0.0, 0.0, visivel=True, t=t),
            aliados={},
            adversarios=[],
            estado_jogo=self.estado_jogo,
        )

    def _desenhar(self) -> None:
        desenhar_campo(self._tela)
        comandos = " ".join(
            f"#{c.id}({c.v_esq:+.2f},{c.v_dir:+.2f})"
            for c in sorted(self.comandos.values(), key=lambda c: c.id)
        )
        linhas = [
            "Fase 0: estrutura. Campo oficial, fisica e robos em cm na Fase 1.",
            f"Estado: {self.estado_jogo.fase.name}   "
            f"{self._relogio.get_fps():.0f} fps   ESC sai",
            f"Comandos: {comandos or '-'}",
        ]
        posicoes = [(45, 12), (45, ALTURA - 37), (45, ALTURA - 19)]  # fora do gramado
        for texto, pos in zip(linhas, posicoes):
            self._tela.blit(self._fonte_hud.render(texto, True, BRANCO), pos)
