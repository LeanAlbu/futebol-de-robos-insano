"""Detecção dos robôs pela etiqueta de topo (CLAUDE.md 5.4).

Layout da etiqueta 80 × 80 mm (proposta da seção 5.4, **confirmar com a equipe**):
metade de trás com a faixa da cor do time (80 × ~35 mm), metade da frente com
dois quadrados de 30 × 30 mm com as cores de ID, fundo preto.

1. Manchas da cor do time com área de faixa
2. Para cada faixa, as duas manchas de ID mais próximas num raio de ~6 cm
3. Centro = ponto médio entre o centroide da faixa e o meio dos quadrados
4. Ângulo = direção da faixa para o meio dos quadrados (+ offset do robô)
5. ID pela dupla ordenada (cor da esquerda, cor da direita) em relação à frente
6. Adversários: manchas da cor do outro time, só posição

Tudo é calculado em cm (depois da homografia), onde y aponta para cima e o
produto vetorial diz de que lado fica cada quadrado.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import cv2
import numpy as np

from vss.geometria import Ponto, distancia
from vss.visao.calibracao import Calibracao, FaixaHSV
from vss.visao.segmentacao import limpar, manchas, mascara_hsv


@dataclass(frozen=True)
class LayoutEtiqueta:
    area_faixa_cm2: float = 8.0 * 3.5
    area_quadrado_cm2: float = 3.0 * 3.0
    raio_busca_id_cm: float = 6.0
    fator_area_faixa: tuple[float, float] = (0.4, 2.0)
    fator_area_adversario: tuple[float, float] = (0.35, 3.0)  # etiqueta de outra equipe pode ser diferente
    fator_area_quadrado: tuple[float, float] = (0.35, 1.6)
    fator_area_dupla: tuple[float, float] = (1.6, 2.8)  # dois quadrados da mesma cor emendados


@dataclass
class ManchaId:
    cor: str
    cm: Ponto
    area_px: float


@dataclass
class DeteccaoRobo:
    """Robô do nosso time. ``id`` é None se a dupla de cores não está na tabela."""

    id: int | None
    x: float
    y: float
    theta: float
    faixa_cm: Ponto
    cores: tuple[str, str]  # (esquerda, direita) olhando para a frente do robô


@dataclass
class ResultadoRobos:
    robos: list[DeteccaoRobo] = field(default_factory=list)
    faixas_sem_id: list[Ponto] = field(default_factory=list)  # nossa cor sem os 2 quadrados
    adversarios: list[Ponto] = field(default_factory=list)
    mascaras: dict[str, np.ndarray] = field(default_factory=dict)


# razão área/área esperada a partir da qual a mancha da cor do time tem 2 e 3
# faixas emendadas; o último valor é o máximo aceito
LIMITES_EMENDADAS = (1.7, 2.6, 3.6)


def _divisoes_emendadas(
    contorno: np.ndarray, k: int, origem: tuple[int, int]
) -> list[list[tuple[float, float]]]:
    """Jeitos candidatos de separar ``k`` faixas emendadas (centros em px).

    Com 2 faixas: corte pelo meio ao longo de cada eixo principal da mancha
    (lado a lado dá um retângulo comprido; de costas, quase um quadrado, e aí
    só os quadrados de ID dizem qual corte é o certo). Com 3: k-means.
    """
    x, y, w, h = cv2.boundingRect(contorno)
    mascara = np.zeros((h, w), np.uint8)
    cv2.drawContours(mascara, [contorno - (x, y)], -1, 255, -1)
    vs, us = np.nonzero(mascara)
    pontos = np.column_stack([us, vs]).astype(np.float64)
    desloc = np.array([x + origem[0], y + origem[1]])
    if k == 2:
        centro = pontos.mean(axis=0)
        _, eixos = np.linalg.eigh(np.cov((pontos - centro).T))
        divisoes = []
        for eixo in eixos.T[::-1]:  # eixo maior primeiro
            lado = (pontos - centro) @ eixo > 0
            if lado.all() or not lado.any():
                continue
            divisoes.append([tuple(pontos[lado].mean(axis=0) + desloc), tuple(pontos[~lado].mean(axis=0) + desloc)])
        return divisoes
    criterio = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.1)
    _, _, centros = cv2.kmeans(pontos.astype(np.float32), k, None, criterio, 3, cv2.KMEANS_PP_CENTERS)
    return [[tuple(c + desloc) for c in centros]]


def _dividir_dupla(contorno: np.ndarray) -> tuple[tuple[float, float], tuple[float, float]]:
    """Dois quadrados da mesma cor encostados: centros das duas metades ao longo do eixo maior."""
    m = cv2.moments(contorno)
    cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
    a, b, c = m["mu20"] / m["m00"], m["mu11"] / m["m00"], m["mu02"] / m["m00"]
    lam = (a + c) / 2 + math.sqrt(((a - c) / 2) ** 2 + b * b)
    phi = 0.5 * math.atan2(2 * b, a - c)
    meio = math.sqrt(12 * lam) / 4  # retângulo de comprimento L: variância L²/12, metades em ±L/4
    dx, dy = meio * math.cos(phi), meio * math.sin(phi)
    return (cx + dx, cy + dy), (cx - dx, cy - dy)


class DetectorRobos:
    def __init__(
        self,
        calib: Calibracao,
        faixa_time: FaixaHSV,
        faixas_id: dict[str, FaixaHSV],
        tabela: dict[tuple[str, str], int],
        offsets_rad: dict[int, float] | None = None,
        faixa_adversario: FaixaHSV | None = None,
        layout: LayoutEtiqueta = LayoutEtiqueta(),
    ) -> None:
        self.calib = calib
        self.faixa_time = faixa_time
        self.faixas_id = dict(faixas_id)
        self.tabela = dict(tabela)
        self.offsets_rad = dict(offsets_rad or {})
        self.faixa_adversario = faixa_adversario
        self.layout = layout
        self.roi, self.mascara_campo_roi = calib.regiao_campo()

        self.escala = calib.escala_px_por_cm()
        s2 = self.escala**2
        self.area_faixa = tuple(f * layout.area_faixa_cm2 * s2 for f in layout.fator_area_faixa)
        self.area_faixa_esperada = layout.area_faixa_cm2 * s2
        self.area_faixa_max_emendadas = LIMITES_EMENDADAS[-1] * self.area_faixa_esperada
        self.area_adversario = tuple(f * layout.area_faixa_cm2 * s2 for f in layout.fator_area_adversario)
        q = layout.area_quadrado_cm2 * s2
        self.area_quadrado = (layout.fator_area_quadrado[0] * q, layout.fator_area_quadrado[1] * q)
        self.area_dupla = (layout.fator_area_dupla[0] * q, layout.fator_area_dupla[1] * q)

    def _quantas_faixas(self, area: float) -> int:
        """Robôs encostados emendam as faixas: estima quantas há pela área."""
        razao = area / self.area_faixa_esperada
        return 1 + sum(razao >= limite for limite in LIMITES_EMENDADAS[:-1])

    def _pontuar(self, faixas: list[Ponto], ids: list[ManchaId]) -> int:
        """Quantas faixas ficam com exatamente 2 quadrados de ID (o mais próximo de cada quadrado)."""
        contagem = [0] * len(faixas)
        for mid in ids:
            dists = [distancia(f, mid.cm) for f in faixas]
            i = int(np.argmin(dists))
            if dists[i] < self.layout.raio_busca_id_cm:
                contagem[i] += 1
        return sum(c == 2 for c in contagem)

    def _mascara(self, hsv_roi: np.ndarray, faixa: FaixaHSV, fechamento: int) -> np.ndarray:
        m = cv2.bitwise_and(mascara_hsv(hsv_roi, faixa), self.mascara_campo_roi)
        return limpar(m, abertura=3, fechamento=fechamento)

    def _para_cm(self, pontos_px: list[tuple[float, float]]) -> list[Ponto]:
        return [(float(x), float(y)) for x, y in self.calib.px_para_cm(pontos_px)]

    def _manchas_id(
        self, hsv_roi: np.ndarray, resultado: ResultadoRobos, janelas: list[tuple[int, int, int, int]]
    ) -> list[ManchaId]:
        """Quadrados de ID procurados só nas janelas em volta das faixas do time.

        Converter e limpar a máscara só perto das faixas sai ~50x mais barato
        do que no campo inteiro, para cada cor de ID.
        """
        origem = self.roi[:2]
        todas: list[ManchaId] = []
        mascara_ids = np.zeros(hsv_roi.shape[:2], np.uint8)
        for cor, faixa in self.faixas_id.items():
            m = np.zeros(hsv_roi.shape[:2], np.uint8)
            for x0, y0, x1, y1 in janelas:
                parte = cv2.bitwise_and(mascara_hsv(hsv_roi[y0:y1, x0:x1], faixa), self.mascara_campo_roi[y0:y1, x0:x1])
                # fechamento pequeno para não emendar dois quadrados vizinhos
                m[y0:y1, x0:x1] |= limpar(parte, abertura=3, fechamento=3)
            mascara_ids |= m
            pontos, areas = [], []
            for centro, area, contorno in manchas(m, self.area_quadrado[0], self.area_dupla[1], origem):
                if area <= self.area_quadrado[1]:
                    pontos.append(centro)
                    areas.append(area)
                elif area >= self.area_dupla[0]:
                    ox, oy = origem
                    (ax, ay), (bx, by) = _dividir_dupla(contorno)
                    pontos += [(ax + ox, ay + oy), (bx + ox, by + oy)]
                    areas += [area / 2, area / 2]
            todas += [ManchaId(cor, p, a) for p, a in zip(self._para_cm(pontos), areas)]
        resultado.mascaras["ids"] = mascara_ids
        return todas

    def _janelas(self, manchas_time: list, forma: tuple[int, int]) -> list[tuple[int, int, int, int]]:
        """Retângulos (no ROI) em volta de cada mancha do time, com folga para os quadrados."""
        ox, oy = self.roi[:2]
        altura, largura = forma
        janelas = []
        for (u, v), area, _ in manchas_time:
            k = self._quantas_faixas(area)
            meio = int((self.layout.raio_busca_id_cm + 3 + 4 * (k - 1)) * self.escala)
            cu, cv = int(u) - ox, int(v) - oy
            janelas.append((max(cu - meio, 0), max(cv - meio, 0), min(cu + meio, largura), min(cv + meio, altura)))
        return janelas

    def detectar(self, hsv_roi: np.ndarray) -> ResultadoRobos:
        resultado = ResultadoRobos()
        origem = self.roi[:2]

        m_time = self._mascara(hsv_roi, self.faixa_time, fechamento=3)
        resultado.mascaras["time"] = m_time
        manchas_time = manchas(m_time, self.area_faixa[0], self.area_faixa_max_emendadas, origem)
        ids = self._manchas_id(hsv_roi, resultado, self._janelas(manchas_time, hsv_roi.shape[:2])) if manchas_time else []
        faixas: list[Ponto] = []
        for centro, area, contorno in manchas_time:
            k = self._quantas_faixas(area)
            if k == 1:
                faixas += self._para_cm([centro])
                continue
            alternativas = [self._para_cm(d) for d in _divisoes_emendadas(contorno, k, origem)]
            if alternativas:
                faixas += max(alternativas, key=lambda alt: self._pontuar(alt, ids))

        # cada mancha de ID vai para a faixa mais próxima; cada faixa fica com até 2
        pares = sorted(
            (distancia(f, mid.cm), i, j)
            for i, f in enumerate(faixas)
            for j, mid in enumerate(ids)
            if distancia(f, mid.cm) < self.layout.raio_busca_id_cm
        )
        por_faixa: dict[int, list[int]] = defaultdict(list)
        usadas: set[int] = set()
        for _, i, j in pares:
            if j not in usadas and len(por_faixa[i]) < 2:
                por_faixa[i].append(j)
                usadas.add(j)

        for i, f in enumerate(faixas):
            if len(por_faixa[i]) != 2:
                resultado.faixas_sem_id.append(f)
                continue
            a, b = (ids[j] for j in por_faixa[i])
            meio = ((a.cm[0] + b.cm[0]) / 2, (a.cm[1] + b.cm[1]) / 2)
            hx, hy = meio[0] - f[0], meio[1] - f[1]
            # produto vetorial > 0: a mancha fica à esquerda da frente
            cruz_a = hx * (a.cm[1] - f[1]) - hy * (a.cm[0] - f[0])
            esquerda, direita = (a, b) if cruz_a > 0 else (b, a)
            cores = (esquerda.cor, direita.cor)
            id_robo = self.tabela.get(cores)
            theta = math.atan2(hy, hx) + self.offsets_rad.get(id_robo, 0.0)
            theta = math.atan2(math.sin(theta), math.cos(theta))
            centro = ((f[0] + meio[0]) / 2, (f[1] + meio[1]) / 2)
            resultado.robos.append(DeteccaoRobo(id_robo, centro[0], centro[1], theta, f, cores))

        if self.faixa_adversario is not None:
            m_adv = self._mascara(hsv_roi, self.faixa_adversario, fechamento=5)
            resultado.mascaras["adversario"] = m_adv
            resultado.adversarios = self._para_cm([c for c, _, _ in manchas(m_adv, *self.area_adversario, origem)])
        return resultado
