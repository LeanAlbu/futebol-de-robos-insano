"""Base comum de FonteCamera e FonteVideo: quadro -> visão -> overlay -> EstadoMundo."""

from __future__ import annotations

import time

import numpy as np

from vss.configuracao import ConfigGeral, ConfigRobo
from vss.fontes.base import Fonte
from vss.modelos import EstadoJogo, EstadoMundo
from vss.visao.calibracao import Calibracao
from vss.visao.overlay import JanelaVisao
from vss.visao.processador import ProcessadorVisao, ResultadoVisao


class FonteComVisao(Fonte):
    """Processa cada quadro e, se configurado, mostra o overlay.

    ``textos_extra`` aparece no overlay e ``ultima_tecla`` guarda a tecla do
    último quadro, para ferramentas como ``ferramentas.medir_bola``.
    """

    def __init__(self, geral: ConfigGeral, robos: dict[int, ConfigRobo] | None = None) -> None:
        self.geral = geral
        self.robos = robos or {}
        self.processador: ProcessadorVisao | None = None
        self.janela: JanelaVisao | None = None
        self.textos_extra: list[str] = []
        self.ultima_tecla = -1
        self.ultimo_resultado: ResultadoVisao | None = None
        self.fps_processamento = 0.0
        self.latencia_ms = 0.0
        self._ultimo_fim = 0.0

    def _preparar_visao(self, calib: Calibracao, largura: int, altura: int) -> None:
        calib.conferir_resolucao(largura, altura)
        v = self.geral.visao
        self.processador = ProcessadorVisao(
            calib, v.corrigir_paralaxe, self.geral.camera.altura_montagem_cm,
            robos=self.robos, cor_time=self.geral.cor,
        )
        if v.mostrar_overlay:
            self.janela = JanelaVisao(calib, self.processador.detector.roi)

    def _processar(
        self, quadro: np.ndarray, t: float, t_captura: float | None, textos: list[str]
    ) -> EstadoMundo | None:
        r = self.processador.processar(quadro, t)
        fim = time.perf_counter()
        if t_captura is not None:
            self.latencia_ms = 1000 * (fim - t_captura)
        if self._ultimo_fim:
            dt = fim - self._ultimo_fim
            if dt > 0:
                inst = 1 / dt
                self.fps_processamento = inst if not self.fps_processamento else 0.9 * self.fps_processamento + 0.1 * inst
        self._ultimo_fim = fim
        self.ultimo_resultado = r

        if self.janela is not None:
            visao_ms = sum(r.tempos_ms.values())
            info = [f"processamento {self.fps_processamento:5.1f} fps | visao {visao_ms:4.1f} ms/quadro", *textos]
            if self.processador.motivo_sem_robos:
                info.append(f"robos desligados: {self.processador.motivo_sem_robos}")
            info += self.textos_extra
            if not self.janela.mostrar(quadro, r, info):
                return None
            self.ultima_tecla = self.janela.ultima_tecla
        return EstadoMundo(t=t, bola=r.bola, aliados=r.aliados, adversarios=r.adversarios, estado_jogo=EstadoJogo())

    def fechar(self) -> None:
        if self.janela is not None:
            self.janela.fechar()
            self.janela = None
