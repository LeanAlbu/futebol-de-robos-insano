"""Janela do simulador usada pelo ``main.py`` e pelas ferramentas (Fase 1).

Mundo em cm com o campo oficial, robôs de tração diferencial e a "visão
simulada" (ruído e atraso configuráveis em ``geral.yaml``, seção simulador).

Não há nenhuma tecla que mova robô: ESC (ou fechar a janela) sai. Cliques no
campo ficam numa fila (em cm) para ferramentas de bancada como
``ferramentas.teste_controle``; o ``main.py`` não usa os cliques.
"""

from __future__ import annotations

import math
import os
import random
from collections import deque
from dataclasses import replace

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from vss.configuracao import ConfigGeral, ConfigRobo, ConfigSimulador  # noqa: E402
from vss.controle.cinematica import velocidade_maxima_roda  # noqa: E402
from vss.geometria import Ponto  # noqa: E402
from vss.modelos import ComandoRoda, EstadoJogo, EstadoMundo, EstadoRobo, FaseJogo  # noqa: E402

from .desenho import Desenhista  # noqa: E402
from .fisica import MundoSimulado, montar_mundo  # noqa: E402


class SessaoSimulador:
    """Mundo simulado compartilhado por ``FonteSimulador`` e ``AtuadorSimulador``."""

    def __init__(
        self, geral: ConfigGeral | None = None, robos: dict[int, ConfigRobo] | None = None, fps: int = 60
    ) -> None:
        self.fps = fps
        self.geral = geral
        self.robos_cfg = robos or {}
        self.config: ConfigSimulador = geral.simulador if geral else ConfigSimulador()
        self.cor_time = geral.cor.value if geral else "azul"
        self.mundo = self._novo_mundo()
        self.desenhista = Desenhista(self.config.escala_px_por_cm)
        self.ativa = False
        self.comandos: dict[int, ComandoRoda] = {}
        self.cliques: list[Ponto] = []
        self.teclas: list[int] = []
        self.marcadores: list[tuple[Ponto, tuple[int, int, int]]] = []
        self.trilha: deque[Ponto] = deque(maxlen=900)
        self.textos_extra: list[str] = []
        self._rng = random.Random(self.config.semente)
        self._atraso: deque[EstadoMundo] = deque()
        self._tela: pygame.Surface | None = None
        self._relogio: pygame.time.Clock | None = None

    def _novo_mundo(self) -> MundoSimulado:
        aliados = {}
        if self.geral is not None:
            for id_robo, papel in self.geral.papeis.items():
                cfg = self.robos_cfg.get(id_robo)
                if cfg is not None:
                    aliados[id_robo] = (papel, cfg.distancia_rodas_cm, velocidade_maxima_roda(cfg))
        lado = self.geral.atacando_para_direita if self.geral else True
        return montar_mundo(self.config, aliados, lado)

    def reiniciar(self) -> None:
        self.mundo = self._novo_mundo()
        self.trilha.clear()
        self._atraso.clear()

    def abrir(self) -> None:
        pygame.init()
        self._tela = pygame.display.set_mode(self.desenhista.tamanho)
        pygame.display.set_caption("VSSS - simulador")
        self._relogio = pygame.time.Clock()
        self.ativa = True

    def passo(self) -> EstadoMundo | None:
        """Eventos, física de um quadro, desenho e espera. ``None`` = janela fechada."""
        if not self.ativa:
            return None
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT or (evento.type == pygame.KEYDOWN and evento.key == pygame.K_ESCAPE):
                self.ativa = False
                return None
            if evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                self.cliques.append(self.desenhista.cm(evento.pos))
            elif evento.type == pygame.KEYDOWN:
                self.teclas.append(evento.key)
                if evento.key == pygame.K_j:
                    self.mundo.estado_jogo = EstadoJogo(fase=FaseJogo.JOGANDO)
                elif evento.key == pygame.K_p:
                    self.mundo.estado_jogo = EstadoJogo(fase=FaseJogo.PARADO)
        self.mundo.passo(1 / self.fps)
        self._desenhar()
        pygame.display.flip()
        self._relogio.tick(self.fps)
        return self._visao_simulada()

    def aplicar(self, comandos: list[ComandoRoda]) -> None:
        self.mundo.aplicar(comandos)
        for c in comandos:
            self.comandos[c.id] = c

    def pegar_cliques(self) -> list[Ponto]:
        cliques, self.cliques = self.cliques, []
        return cliques

    def pegar_teclas(self) -> list[int]:
        teclas, self.teclas = self.teclas, []
        return teclas

    def fechar(self) -> None:
        if self._tela is not None:
            pygame.quit()
            self._tela = None
        self.ativa = False

    # --- visão simulada ---------------------------------------------------------

    def _ruido_robo(self, r: EstadoRobo) -> EstadoRobo:
        s, sa = self.config.ruido_posicao_cm, math.radians(self.config.ruido_angulo_graus)
        g = self._rng.gauss
        return replace(r, x=r.x + g(0, s), y=r.y + g(0, s), theta=math.remainder(r.theta + g(0, sa), 2 * math.pi))

    def _visao_simulada(self) -> EstadoMundo:
        real = self.mundo.estado_real()
        s, g = self.config.ruido_posicao_cm, self._rng.gauss
        medido = replace(
            real,
            bola=replace(real.bola, x=real.bola.x + g(0, s), y=real.bola.y + g(0, s)),
            aliados={i: self._ruido_robo(r) for i, r in real.aliados.items()},
            adversarios=[self._ruido_robo(r) for r in real.adversarios],
        )
        self._atraso.append(medido)
        if len(self._atraso) > self.config.atraso_quadros:
            estado = self._atraso.popleft()
        else:
            estado = self._atraso[0]
        # A percepção física pode ter atraso; o comando do operador para
        # interromper/iniciar o jogo deve refletir o estado mais recente.
        return replace(estado, estado_jogo=self.mundo.estado_jogo)

    # --- desenho ----------------------------------------------------------------

    def _desenhar(self) -> None:
        self.desenhista.mundo(self._tela, self.mundo, self.cor_time, self.marcadores, list(self.trilha))
        m = self.mundo
        comandos = " ".join(f"#{c.id}({c.v_esq:+.2f},{c.v_dir:+.2f})" for c in sorted(self.comandos.values(), key=lambda c: c.id))
        linhas = [
            f"Placar {self.cor_time} (nos) {m.placar['nos']} x {m.placar['eles']} adversario   "
            f"t {m.t:6.1f} s   {self._relogio.get_fps():3.0f} fps   estado {m.estado_jogo.fase.name}   J joga | P para",
            f"Comandos: {comandos or '-'}",
            *self.textos_extra,
        ]
        self.desenhista.hud(self._tela, linhas)
