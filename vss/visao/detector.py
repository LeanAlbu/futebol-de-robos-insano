"""Detecção da bola laranja (CLAUDE.md 5.3).

1. Máscara laranja dentro do polígono do campo, abertura e fechamento
2. Contornos filtrados por área (compatível com Ø 4,27 cm) e circularidade
3. Descarta candidatos na pegada dos robôs já detectados (chassi laranja)
4. Escolhe o candidato mais próximo da previsão do Kalman
5. Centroide por momentos, transformado para cm só nos pontos
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

import cv2
import numpy as np

from vss.geometria import CAMPO, Campo, Ponto, distancia
from vss.visao.calibracao import Calibracao, FaixaHSV
from vss.visao.segmentacao import limpar, mascara_hsv


@dataclass
class Candidato:
    px: Ponto  # centroide na imagem
    cm: Ponto  # no chão do campo (sistema da imagem)
    area_px: float
    circularidade: float


class DetectorBola:
    def __init__(
        self,
        calib: Calibracao,
        faixa: FaixaHSV,
        campo: Campo = CAMPO,
        circularidade_min: float = 0.6,
        fator_area: tuple[float, float] = (0.3, 2.5),
        raio_pegada_robo_cm: float = 5.0,
    ) -> None:
        self.calib = calib
        self.faixa = faixa
        self.circularidade_min = circularidade_min
        self.raio_pegada_robo_cm = raio_pegada_robo_cm

        self.roi, self.mascara_campo_roi = calib.regiao_campo()  # só o ROI é processado

        escala = calib.escala_px_por_cm(campo)
        area_esperada = math.pi * (campo.bola_diametro / 2 * escala) ** 2
        self.area_esperada_px = area_esperada
        self.area_min_px = max(fator_area[0] * area_esperada, 4.0)
        self.area_max_px = fator_area[1] * area_esperada

    def hsv_roi(self, quadro: np.ndarray) -> np.ndarray:
        x, y, w, h = self.roi
        return cv2.cvtColor(quadro[y: y + h, x: x + w], cv2.COLOR_BGR2HSV)

    def mascara(self, hsv_roi: np.ndarray) -> np.ndarray:
        """Máscara laranja limpa, do tamanho do ROI do campo."""
        m = cv2.bitwise_and(mascara_hsv(hsv_roi, self.faixa), self.mascara_campo_roi)
        return limpar(m)

    def candidatos(
        self, quadro: np.ndarray, robos_cm: Iterable[Ponto] = ()
    ) -> tuple[list[Candidato], np.ndarray]:
        """Candidatos a bola num quadro BGR (converte o ROI para HSV)."""
        return self.candidatos_hsv(self.hsv_roi(quadro), robos_cm)

    def candidatos_hsv(
        self, hsv_roi: np.ndarray, robos_cm: Iterable[Ponto] = ()
    ) -> tuple[list[Candidato], np.ndarray]:
        """Candidatos a bola e a máscara usada (para o overlay).

        ``robos_cm``: centros dos robôs; candidatos a menos de
        ``raio_pegada_robo_cm`` deles são o chassi laranja, não a bola.
        """
        m = self.mascara(hsv_roi)
        contornos, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        ox, oy = self.roi[:2]
        aceitos: list[tuple[Ponto, float, float]] = []
        for c in contornos:
            area = cv2.contourArea(c)
            if not self.area_min_px <= area <= self.area_max_px:
                continue
            perimetro = cv2.arcLength(c, True)
            if perimetro <= 0:
                continue
            circularidade = 4 * math.pi * area / perimetro**2
            if circularidade < self.circularidade_min:
                continue
            mom = cv2.moments(c)
            if mom["m00"] == 0:
                continue
            aceitos.append(((ox + mom["m10"] / mom["m00"], oy + mom["m01"] / mom["m00"]), area, circularidade))

        if not aceitos:
            return [], m
        cms = self.calib.px_para_cm([a[0] for a in aceitos])
        robos = list(robos_cm)
        resultado = []
        for (px, area, circ), cm in zip(aceitos, cms):
            ponto_cm = (float(cm[0]), float(cm[1]))
            if any(distancia(ponto_cm, r) < self.raio_pegada_robo_cm for r in robos):
                continue
            resultado.append(Candidato(px, ponto_cm, area, circ))
        return resultado, m

    @staticmethod
    def escolher(candidatos: list[Candidato], previsao_cm: Ponto | None) -> Candidato | None:
        """Mais próximo da previsão; sem previsão, o maior e mais redondo."""
        if not candidatos:
            return None
        if previsao_cm is not None:
            return min(candidatos, key=lambda c: distancia(c.cm, previsao_cm))
        return max(candidatos, key=lambda c: c.area_px * c.circularidade)
