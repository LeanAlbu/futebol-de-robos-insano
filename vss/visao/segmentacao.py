"""Máscaras de cor em HSV e limpeza morfológica."""

from __future__ import annotations

import cv2
import numpy as np

from vss.visao.calibracao import FaixaHSV

_KERNELS: dict[int, np.ndarray] = {}


def _kernel(tamanho: int) -> np.ndarray:
    if tamanho not in _KERNELS:
        _KERNELS[tamanho] = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (tamanho, tamanho))
    return _KERNELS[tamanho]


def mascara_hsv(hsv: np.ndarray, faixa: FaixaHSV) -> np.ndarray:
    """255 onde o pixel está na faixa. Trata o H que dá a volta no vermelho."""
    lo_sv = (faixa.s_min, faixa.v_min)
    hi_sv = (faixa.s_max, faixa.v_max)
    if not faixa.circular:
        return cv2.inRange(hsv, (faixa.h_min, *lo_sv), (faixa.h_max, *hi_sv))
    alta = cv2.inRange(hsv, (faixa.h_min, *lo_sv), (179, *hi_sv))
    baixa = cv2.inRange(hsv, (0, *lo_sv), (faixa.h_max, *hi_sv))
    return cv2.bitwise_or(alta, baixa)


def limpar(mascara: np.ndarray, abertura: int = 3, fechamento: int = 5) -> np.ndarray:
    """Abertura tira pontos soltos; fechamento fecha buracos (reflexo no topo da bola)."""
    if abertura > 1:
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, _kernel(abertura))
    if fechamento > 1:
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, _kernel(fechamento))
    return mascara


def manchas(
    mascara: np.ndarray, area_min: float, area_max: float, origem: tuple[int, int] = (0, 0)
) -> list[tuple[tuple[float, float], float, np.ndarray]]:
    """Contornos externos com área em [area_min, area_max]: ``(centroide_px, area, contorno)``.

    ``origem`` é somada ao centroide (posição do ROI no quadro).
    """
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    resultado = []
    for c in contornos:
        area = cv2.contourArea(c)
        if not area_min <= area <= area_max:
            continue
        m = cv2.moments(c)
        if m["m00"] == 0:
            continue
        centro = (origem[0] + m["m10"] / m["m00"], origem[1] + m["m01"] / m["m00"])
        resultado.append((centro, area, c))
    return resultado


def amostrar_faixa(hsv: np.ndarray, x: int, y: int, raio: int = 2, folga_h: int = 8) -> FaixaHSV:
    """Faixa inicial a partir da mediana HSV em volta de um pixel clicado."""
    altura, largura = hsv.shape[:2]
    regiao = hsv[max(0, y - raio): min(altura, y + raio + 1), max(0, x - raio): min(largura, x + raio + 1)]
    h, s, v = (int(c) for c in np.median(regiao.reshape(-1, 3), axis=0))
    return FaixaHSV(
        h_min=(h - folga_h) % 180,
        h_max=(h + folga_h) % 180,
        s_min=max(s - 80, 40),
        s_max=255,
        v_min=max(v - 80, 40),
        v_max=255,
    )
