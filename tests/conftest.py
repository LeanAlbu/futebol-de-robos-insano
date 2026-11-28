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


# --- etiquetas sintéticas (layout do CLAUDE.md 5.4) -----------------------------

AZUL_BGR = (255, 80, 0)  # H ~ 110
AMARELO_BGR = (0, 255, 255)  # H = 30
VERDE_BGR = (0, 200, 0)  # H = 60
ROSA_BGR = (200, 0, 255)  # H ~ 156
FAIXAS = {
    "laranja": FAIXA_LARANJA,
    "azul": FaixaHSV(100, 125, 100, 255, 100, 255),
    "amarelo": FaixaHSV(27, 34, 100, 255, 100, 255),
    "verde": FaixaHSV(50, 70, 100, 255, 100, 255),
    "rosa": FaixaHSV(145, 165, 100, 255, 100, 255),
}
BGR = {"azul": AZUL_BGR, "amarelo": AMARELO_BGR, "verde": VERDE_BGR, "rosa": ROSA_BGR, "laranja": LARANJA_BGR}
# proposta de cores: 1 verde+verde, 2 rosa+rosa, 3 verde+rosa, 4 rosa+verde
TABELA = {("verde", "verde"): 1, ("rosa", "rosa"): 2, ("verde", "rosa"): 3, ("rosa", "verde"): 4}
CORES_DE = {v: k for k, v in TABELA.items()}


def _poligono_robo(calib: Calibracao, x: float, y: float, theta: float, pontos: list[Ponto]) -> np.ndarray:
    c, s = np.cos(theta), np.sin(theta)
    cm = [(x + c * px - s * py, y + s * px + c * py) for px, py in pontos]
    return np.round(calib.cm_para_px(cm) * (1 << SHIFT)).astype(np.int32)


def _retangulo(x0: float, x1: float, y0: float, y1: float) -> list[Ponto]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def desenhar_robo(
    quadro: np.ndarray, calib: Calibracao, x: float, y: float, theta_graus: float,
    id_robo: int = 3, cor_time: str = "azul", emendados: bool = False, so_um_quadrado: bool = False,
) -> np.ndarray:
    """Etiqueta 8 x 8 cm vista de cima: faixa do time atrás (3,5 cm), dois quadrados
    de 3 x 3 cm na frente com 1 cm entre eles (ou emendados, se ``emendados``)."""
    theta = np.radians(theta_graus)
    esquerda, direita = CORES_DE[id_robo]
    gap = 0.0 if emendados else 0.5
    partes = [(_retangulo(-4.0, -0.5, -4.0, 4.0), BGR[cor_time]),
              (_retangulo(0.5, 3.5, gap, 3.0 + gap), BGR[esquerda])]  # +y = esquerda do robô
    if not so_um_quadrado:
        partes.append((_retangulo(0.5, 3.5, -3.0 - gap, -gap), BGR[direita]))
    for pontos, cor in partes:
        cv2.fillPoly(quadro, [_poligono_robo(calib, x, y, theta, pontos)], cor, cv2.LINE_AA, SHIFT)
    return quadro


def desenhar_lateral_laranja(quadro: np.ndarray, calib: Calibracao, x: float, y: float, theta_graus: float) -> np.ndarray:
    """Lateral do chassi laranja aparecendo fora da etiqueta (robô na borda da imagem)."""
    pontos = _retangulo(-3.6, 3.6, 4.0, 5.0)
    cv2.fillPoly(quadro, [_poligono_robo(calib, x, y, np.radians(theta_graus), pontos)], LARANJA_BGR, cv2.LINE_AA, SHIFT)
    return quadro


def calibracao_com_cores() -> Calibracao:
    calib = calibracao_sintetica()
    calib.faixas = dict(FAIXAS)
    return calib
