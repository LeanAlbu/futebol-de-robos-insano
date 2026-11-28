"""Desenho de debug sobre a imagem da câmera e janela com teclas e clique."""

from __future__ import annotations

import math
import time

import cv2
import numpy as np

from vss.geometria import CAMPO, Campo, Ponto
from vss.visao.calibracao import Calibracao, poligono_campo_cm
from vss.visao.processador import ResultadoVisao

VERDE = (0, 220, 0)
AMARELO = (0, 220, 255)
CIANO = (255, 255, 0)
BRANCO = (255, 255, 255)
MAGENTA = (255, 0, 255)
HZ_JANELA = 30  # atualizações por segundo da janela de debug


def _arco(cx: float, cy: float, r: float, a0: float, a1: float, n: int = 24) -> list[Ponto]:
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def linhas_campo_cm(c: Campo = CAMPO) -> list[list[Ponto]]:
    """Polilinhas (cm) do contorno, linha central, círculo central e áreas."""
    linhas = [poligono_campo_cm(c) + [poligono_campo_cm(c)[0]]]
    linhas.append([(0.0, c.meio_y), (0.0, -c.meio_y)])
    linhas.append(_arco(0, 0, c.raio_circulo_central, 0, 2 * math.pi, 48))
    for s in (-1, 1):  # s = -1: área da esquerda
        xg, xa, ya = s * c.meio_x, s * (c.meio_x - c.area_profundidade), c.area_largura / 2
        linhas.append([(xg, ya), (xa, ya), (xa, -ya), (xg, -ya)])
        r = c.raio_arco
        centro = xa + s * (r - c.arco_flecha)  # centro do círculo fica atrás da linha da área
        meio_angulo = math.asin(c.arco_corda / 2 / r)
        base = 0.0 if s < 0 else math.pi
        linhas.append(_arco(centro, 0, r, base - meio_angulo, base + meio_angulo, 12))
    return linhas


def desenhar_campo(img: np.ndarray, calib: Calibracao, cor: tuple[int, int, int] = MAGENTA) -> None:
    """Projeta as linhas oficiais do campo na imagem (confere a calibração a olho)."""
    for linha in linhas_campo_cm():
        px = np.round(calib.cm_para_px(linha)).astype(np.int32)
        cv2.polylines(img, [px], False, cor, 1, cv2.LINE_AA)


def escrever(img: np.ndarray, textos: list[str], origem: tuple[int, int] = (8, 8), escala: float = 0.55) -> None:
    """Texto com fundo preto, uma linha embaixo da outra."""
    x, y = origem
    for texto in textos:
        (w, h), base = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, escala, 1)
        cv2.rectangle(img, (x - 3, y - 2), (x + w + 3, y + h + base + 2), (0, 0, 0), -1)
        cv2.putText(img, texto, (x, y + h), cv2.FONT_HERSHEY_SIMPLEX, escala, BRANCO, 1, cv2.LINE_AA)
        y += h + base + 6


def _px(calib: Calibracao, p: Ponto) -> tuple[int, int]:
    u, v = calib.cm_para_px([p])[0]
    return (int(round(u)), int(round(v)))


class JanelaVisao:
    """Janela do OpenCV com o overlay. Teclas: m alterna máscara, Esc/q fecha."""

    def __init__(self, calib: Calibracao, roi: tuple[int, int, int, int], nome: str = "VSSS - visao") -> None:
        self.calib = calib
        self.roi = roi
        self.nome = nome
        self.mostrar_mascara = False
        self.clique_px: tuple[int, int] | None = None
        self.ultima_tecla = -1
        self._escala_bola = calib.escala_px_por_cm() * CAMPO.bola_diametro / 2
        self._criada = False
        self._ultima_exibicao = 0.0

    def _criar(self) -> None:
        """Cria a janela só no primeiro ``mostrar`` (``desenhar`` funciona sem tela)."""
        largura, altura = self.calib.resolucao
        cv2.namedWindow(self.nome, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        fator = min(1.0, 1280 / largura, 720 / altura)
        cv2.resizeWindow(self.nome, int(largura * fator), int(altura * fator))
        cv2.setMouseCallback(self.nome, self._mouse)
        self._criada = True

    def _mouse(self, evento: int, x: int, y: int, *_: object) -> None:
        if evento == cv2.EVENT_LBUTTONDOWN:
            self.clique_px = (x, y)

    def desenhar(self, quadro: np.ndarray, r: ResultadoVisao, textos: list[str]) -> np.ndarray:
        if self.mostrar_mascara:
            img = np.zeros_like(quadro)
            x, y, w, h = self.roi
            img[y: y + h, x: x + w][r.mascara_bola > 0] = (0, 140, 255)
        else:
            img = quadro.copy()
        desenhar_campo(img, self.calib)
        for c in r.candidatos:
            cv2.circle(img, (int(c.px[0]), int(c.px[1])), int(self._escala_bola) + 4, AMARELO, 1)
        b = r.bola
        if b.visivel:
            centro = _px(self.calib, (b.x, b.y))
            cv2.circle(img, centro, int(self._escala_bola) + 2, VERDE, 2)
            ponta = _px(self.calib, (b.x + 0.2 * b.vx, b.y + 0.2 * b.vy))  # 0,2 s à frente
            cv2.arrowedLine(img, centro, ponta, VERDE, 2, tipLength=0.25)
            linha_bola = f"bola ({b.x:+6.1f}, {b.y:+6.1f}) cm   v ({b.vx:+5.0f}, {b.vy:+5.0f}) cm/s"
        else:
            linha_bola = "bola: nao encontrada"
        linhas = [linha_bola, *textos]
        if self.clique_px is not None:
            cx, cy = self.calib.px_para_cm([self.clique_px])[0]
            cv2.drawMarker(img, self.clique_px, CIANO, cv2.MARKER_CROSS, 14, 1)
            linhas.append(f"clique ({cx:+6.1f}, {cy:+6.1f}) cm")
        linhas.append("m: mascara   clique: mede ponto   Esc: sai")
        escrever(img, linhas)
        return img

    def mostrar(self, quadro: np.ndarray, r: ResultadoVisao, textos: list[str]) -> bool:
        """Desenha e trata teclas. ``False`` quando a janela foi fechada.

        A janela é atualizada no máximo a ``HZ_JANELA``: desenhar e repintar
        custa ~6 ms em 1280x720 e não precisa acompanhar os 60 fps da visão.
        """
        agora = time.perf_counter()
        if agora - self._ultima_exibicao < 1 / HZ_JANELA:
            self.ultima_tecla = -1
            return True
        self._ultima_exibicao = agora
        if not self._criada:
            self._criar()
        cv2.imshow(self.nome, self.desenhar(quadro, r, textos))
        # pollKey não bloqueia; no Windows waitKey(1) segura ~15,6 ms e limita o loop a 60 fps
        tecla = cv2.pollKey() & 0xFF
        self.ultima_tecla = tecla if tecla != 255 else -1
        if tecla in (27, ord("q")):
            return False
        if tecla == ord("m"):
            self.mostrar_mascara = not self.mostrar_mascara
        try:
            return cv2.getWindowProperty(self.nome, cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    def fechar(self) -> None:
        if not self._criada:
            return
        try:
            cv2.destroyWindow(self.nome)
        except cv2.error:
            pass
        self._criada = False
