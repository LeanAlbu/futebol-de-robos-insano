"""Junta segmentação, detecção e rastreamento: quadro -> estado da bola em cm."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from vss.geometria import CAMPO, Campo, Ponto, corrigir_paralaxe
from vss.modelos import EstadoBola
from vss.visao.calibracao import Calibracao, ErroCalibracao
from vss.visao.detector import Candidato, DetectorBola
from vss.visao.rastreador import RastreadorBola

log = logging.getLogger("vss.visao")


@dataclass
class ResultadoVisao:
    bola: EstadoBola
    candidatos: list[Candidato]
    escolhido: Candidato | None
    mascara_bola: np.ndarray  # do tamanho do ROI do campo
    tempos_ms: dict[str, float] = field(default_factory=dict)


class ProcessadorVisao:
    def __init__(
        self,
        calib: Calibracao,
        corrigir_paralaxe: bool = False,
        altura_camera_cm: float | None = None,
        campo: Campo = CAMPO,
    ) -> None:
        if "laranja" not in calib.faixas:
            raise ErroCalibracao(
                "a calibração não tem a faixa 'laranja' da bola. "
                "Rode: python -m vss.visao.calibrar --so-cores"
            )
        self.calib = calib
        self.campo = campo
        self.detector = DetectorBola(calib, calib.faixas["laranja"], campo)
        self.rastreador = RastreadorBola()
        self._paralaxe: tuple[Ponto, float] | None = None
        if corrigir_paralaxe:
            if altura_camera_cm is None:
                raise ErroCalibracao("corrigir_paralaxe ligado, mas camera.altura_montagem_cm está vazio")
            self._paralaxe = (calib.ponto_abaixo_da_camera_cm(), altura_camera_cm)
            log.info("paralaxe: câmera a %.0f cm sobre %s cm", altura_camera_cm, self._paralaxe[0])

    def _corrigir(self, p: Ponto) -> Ponto:
        if self._paralaxe is None:
            return p
        abaixo, altura = self._paralaxe
        return corrigir_paralaxe(p, abaixo, altura, self.campo.bola_diametro / 2)

    def processar(self, quadro: np.ndarray, t: float, robos_cm: Iterable[Ponto] = ()) -> ResultadoVisao:
        altura, largura = quadro.shape[:2]
        self.calib.conferir_resolucao(largura, altura)
        t0 = time.perf_counter()
        candidatos, mascara = self.detector.candidatos(quadro, robos_cm)
        for c in candidatos:
            c.cm = self._corrigir(c.cm)
        t1 = time.perf_counter()
        escolhido = self.detector.escolher(candidatos, self.rastreador.previsao(t))
        bola = self.rastreador.atualizar(t, escolhido.cm if escolhido else None)
        t2 = time.perf_counter()
        return ResultadoVisao(
            bola, candidatos, escolhido, mascara,
            {"deteccao": 1000 * (t1 - t0), "rastreamento": 1000 * (t2 - t1)},
        )
