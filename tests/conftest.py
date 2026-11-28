"""Calibração e quadros sintéticos para testar a visão sem câmera."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from vss.geometria import CAMPO, Ponto
from vss.visao.calibracao import Calibracao, FaixaHSV

LARGURA, ALTURA = 1280, 720
# cantos do campo (cm) a ~5 px/cm (pixel quadrado) num trapézio leve, como uma
# câmera um pouco inclinada
CANTOS_CM: list[Ponto] = [(-75, 65), (75, 65), (75, -65), (-75, -65)]
CANTOS_PX: list[Ponto] = [(262, 32), (1020, 38), (1016, 688), (266, 684)]
FAIXA_LARANJA = FaixaHSV(5, 25, 100, 255, 100, 255)
LARANJA_BGR = (0, 128, 255)  # H = 15 no OpenCV
SHIFT = 4  # desenho com precisão de 1/16 de pixel


def calibracao_sintetica() -> Calibracao:
    return Calibracao.dos_pontos((LARGURA, ALTURA), CANTOS_PX, CANTOS_CM, {"laranja": FAIXA_LARANJA})


def quadro_vazio() -> np.ndarray:
    return np.zeros((ALTURA, LARGURA, 3), np.uint8)


def raio_px(calib: Calibracao, p_cm: Ponto, raio_cm: float) -> float:
    centro, borda = calib.cm_para_px([p_cm, (p_cm[0] + raio_cm, p_cm[1])])
    return float(np.hypot(*(borda - centro)))


def desenhar_disco(
    quadro: np.ndarray, calib: Calibracao, p_cm: Ponto,
    raio_cm: float = CAMPO.bola_diametro / 2, cor: tuple[int, int, int] = LARANJA_BGR,
) -> np.ndarray:
    u, v = calib.cm_para_px([p_cm])[0]
    r = raio_px(calib, p_cm, raio_cm)
    k = 1 << SHIFT
    cv2.circle(quadro, (round(u * k), round(v * k)), round(r * k), cor, -1, cv2.LINE_AA, SHIFT)
    return quadro


@pytest.fixture
def calib() -> Calibracao:
    return calibracao_sintetica()
