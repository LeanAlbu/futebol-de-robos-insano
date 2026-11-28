"""Dados de calibração: homografia pixel -> cm, máscara do campo e faixas HSV.

A homografia vale para o plano do chão. Os pontos de referência são cantos
físicos na base das paredes (ou marcas pintadas), todos no chão. Gerado por
``python -m vss.visao.calibrar`` e salvo em ``config/calibracao.json``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from vss.geometria import CAMPO, Campo, Ponto

VERSAO_ARQUIVO = 1


class ErroCalibracao(ValueError):
    """Calibração ausente, incompleta ou que não bate com a câmera."""


@dataclass(frozen=True)
class FaixaHSV:
    """Faixa de cor no HSV do OpenCV (H em 0..179, S e V em 0..255).

    Se ``h_min > h_max`` a faixa passa pelo vermelho (ex.: 170..10).
    """

    h_min: int
    h_max: int
    s_min: int = 0
    s_max: int = 255
    v_min: int = 0
    v_max: int = 255

    @property
    def circular(self) -> bool:
        return self.h_min > self.h_max

    def para_dict(self) -> dict[str, list[int]]:
        return {"h": [self.h_min, self.h_max], "s": [self.s_min, self.s_max], "v": [self.v_min, self.v_max]}

    @classmethod
    def de_dict(cls, d: dict[str, list[int]]) -> FaixaHSV:
        return cls(*d["h"], *d["s"], *d["v"])


def _pontos_referencia(c: Campo) -> list[tuple[str, Ponto]]:
    """Pontos físicos no chão, em ordem de clique. x = direita da imagem."""
    xt = c.meio_x - c.triangulo_canto  # ponta do triângulo do canto, na parede de cima/baixo
    yg = c.gol_largura / 2
    return [
        ("triângulo do canto superior esquerdo: ponta na parede de cima", (-xt, c.meio_y)),
        ("meio da parede de cima (ponta da linha central)", (0.0, c.meio_y)),
        ("triângulo do canto superior direito: ponta na parede de cima", (xt, c.meio_y)),
        ("gol da direita: canto de cima da boca do gol", (c.meio_x, yg)),
        ("gol da direita: canto de baixo da boca do gol", (c.meio_x, -yg)),
        ("triângulo do canto inferior direito: ponta na parede de baixo", (xt, -c.meio_y)),
        ("meio da parede de baixo (ponta da linha central)", (0.0, -c.meio_y)),
        ("triângulo do canto inferior esquerdo: ponta na parede de baixo", (-xt, -c.meio_y)),
        ("gol da esquerda: canto de baixo da boca do gol", (-c.meio_x, -yg)),
        ("gol da esquerda: canto de cima da boca do gol", (-c.meio_x, yg)),
    ]


PONTOS_REFERENCIA = _pontos_referencia(CAMPO)


def poligono_campo_cm(c: Campo = CAMPO) -> list[Ponto]:
    """Contorno da área de jogo incluindo os dois gols, sentido horário."""
    mx, my, yg, xg = c.meio_x, c.meio_y, c.gol_largura / 2, c.meio_x + c.gol_profundidade
    return [
        (-mx, my), (mx, my), (mx, yg), (xg, yg), (xg, -yg), (mx, -yg),
        (mx, -my), (-mx, -my), (-mx, -yg), (-xg, -yg), (-xg, yg), (-mx, yg),
    ]


def _area_poligono(pontos: list[Ponto]) -> float:
    xs, ys = zip(*pontos)
    return abs(sum(xs[i] * ys[i - 1] - xs[i - 1] * ys[i] for i in range(len(pontos)))) / 2


def _alinhados(p: np.ndarray, tolerancia: float = 1e-3) -> bool:
    """Todos os pontos numa reta? Com 4 pontos, basta 3 deles numa reta."""
    centrados = p - p.mean(axis=0)
    s = np.linalg.svd(centrados, compute_uv=False)
    if s[0] == 0 or s[1] / s[0] < tolerancia:
        return True
    if len(p) == 4:
        escala = s[0] ** 2
        for i in range(4):
            a, b, c = np.delete(p, i, axis=0)
            area2 = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            if area2 < tolerancia * escala:
                return True
    return False


def calcular_homografia(pontos_px: list[Ponto], pontos_cm: list[Ponto]) -> np.ndarray:
    """Homografia pixel -> cm. Com 4 pontos é exata; com mais, mínimos quadrados."""
    if len(pontos_px) != len(pontos_cm):
        raise ValueError("listas de pontos com tamanhos diferentes")
    if len(pontos_px) < 4:
        raise ValueError(f"são precisos pelo menos 4 pontos, há {len(pontos_px)}")
    src = np.asarray(pontos_px, dtype=np.float64)
    dst = np.asarray(pontos_cm, dtype=np.float64)
    if _alinhados(src) or _alinhados(dst):
        raise ValueError("pontos degenerados (todos alinhados ou 3 de 4 alinhados)")
    if len(src) == 4:
        h = cv2.getPerspectiveTransform(src.astype(np.float32), dst.astype(np.float32))
    else:
        h, _ = cv2.findHomography(src, dst, 0)
    if h is None or not np.all(np.isfinite(h)) or abs(np.linalg.det(h)) < 1e-12:
        raise ValueError("pontos degenerados (3 ou mais alinhados?)")
    return h / h[2, 2]


def aplicar_homografia(h: np.ndarray, pontos: np.ndarray | list[Ponto]) -> np.ndarray:
    """Transforma pontos (N, 2) por ``h``. Só os pontos, nunca o quadro inteiro."""
    p = np.asarray(pontos, dtype=np.float64).reshape(-1, 1, 2)
    if p.size == 0:
        return np.empty((0, 2))
    return cv2.perspectiveTransform(p, h).reshape(-1, 2)


@dataclass
class Calibracao:
    resolucao: tuple[int, int]  # (largura, altura) da imagem calibrada
    homografia: np.ndarray  # 3x3, pixel -> cm
    pontos_px: list[Ponto] = field(default_factory=list)
    pontos_cm: list[Ponto] = field(default_factory=list)
    faixas: dict[str, FaixaHSV] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.homografia = np.asarray(self.homografia, dtype=np.float64)
        self.homografia_inv = np.linalg.inv(self.homografia)
        self.homografia_inv /= self.homografia_inv[2, 2]
        self._regiao: tuple[tuple[int, int, int, int], np.ndarray] | None = None

    def regiao_campo(self) -> tuple[tuple[int, int, int, int], np.ndarray]:
        """``(roi, mascara_do_roi)``: retângulo (x, y, w, h) que contém o campo e a
        máscara do campo recortada nele. Calculado uma vez."""
        if self._regiao is None:
            mascara = self.mascara_campo()
            x, y, w, h = cv2.boundingRect(mascara)
            self._regiao = ((x, y, w, h), mascara[y: y + h, x: x + w])
        return self._regiao

    @classmethod
    def dos_pontos(
        cls, resolucao: tuple[int, int], pontos_px: list[Ponto], pontos_cm: list[Ponto],
        faixas: dict[str, FaixaHSV] | None = None,
    ) -> Calibracao:
        h = calcular_homografia(pontos_px, pontos_cm)
        return cls(resolucao, h, list(pontos_px), list(pontos_cm), dict(faixas or {}))

    def px_para_cm(self, pontos: np.ndarray | list[Ponto]) -> np.ndarray:
        return aplicar_homografia(self.homografia, pontos)

    def cm_para_px(self, pontos: np.ndarray | list[Ponto]) -> np.ndarray:
        return aplicar_homografia(self.homografia_inv, pontos)

    def erros_reprojecao_cm(self) -> np.ndarray:
        """Distância (cm) entre cada ponto clicado, transformado, e sua posição real."""
        if not self.pontos_px:
            return np.empty(0)
        diff = self.px_para_cm(self.pontos_px) - np.asarray(self.pontos_cm)
        return np.hypot(diff[:, 0], diff[:, 1])

    def poligono_campo_px(self, c: Campo = CAMPO) -> np.ndarray:
        return self.cm_para_px(poligono_campo_cm(c))

    def mascara_campo(self, c: Campo = CAMPO) -> np.ndarray:
        """Máscara uint8 (255 dentro do campo e dos gols) do tamanho da imagem."""
        largura, altura = self.resolucao
        mascara = np.zeros((altura, largura), np.uint8)
        poligono = np.round(self.poligono_campo_px(c)).astype(np.int32)
        cv2.fillPoly(mascara, [poligono], 255)
        return mascara

    def escala_px_por_cm(self, c: Campo = CAMPO) -> float:
        """Escala média no chão (raiz da razão entre as áreas do campo em px² e cm²)."""
        poligono_cm = poligono_campo_cm(c)
        area_px = _area_poligono([tuple(p) for p in self.cm_para_px(poligono_cm)])
        return float(np.sqrt(area_px / _area_poligono(poligono_cm)))

    def ponto_abaixo_da_camera_cm(self) -> Ponto:
        """Ponto do chão no centro da imagem (aproxima o ponto logo abaixo da câmera)."""
        largura, altura = self.resolucao
        x, y = self.px_para_cm([(largura / 2, altura / 2)])[0]
        return (float(x), float(y))

    def salvar(self, caminho: Path) -> None:
        dados = {
            "versao": VERSAO_ARQUIVO,
            "data": datetime.now().isoformat(timespec="seconds"),
            "resolucao": list(self.resolucao),
            "homografia_px_para_cm": self.homografia.tolist(),
            "pontos": [{"px": list(map(float, p)), "cm": list(map(float, q))}
                       for p, q in zip(self.pontos_px, self.pontos_cm)],
            "erros_reprojecao_cm": [round(float(e), 3) for e in self.erros_reprojecao_cm()],
            "faixas_hsv": {nome: f.para_dict() for nome, f in self.faixas.items()},
        }
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def carregar(cls, caminho: Path) -> Calibracao:
        if not caminho.exists():
            raise ErroCalibracao(
                f"calibração não encontrada em {caminho}. Rode: python -m vss.visao.calibrar"
            )
        try:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            pontos = dados.get("pontos", [])
            return cls(
                resolucao=tuple(dados["resolucao"]),
                homografia=np.array(dados["homografia_px_para_cm"], dtype=np.float64),
                pontos_px=[tuple(p["px"]) for p in pontos],
                pontos_cm=[tuple(p["cm"]) for p in pontos],
                faixas={n: FaixaHSV.de_dict(f) for n, f in dados.get("faixas_hsv", {}).items()},
            )
        except (KeyError, TypeError, ValueError, np.linalg.LinAlgError) as e:
            raise ErroCalibracao(f"{caminho} inválido: {e}") from e

    def conferir_resolucao(self, largura: int, altura: int) -> None:
        if (largura, altura) != tuple(self.resolucao):
            raise ErroCalibracao(
                f"a calibração é de {self.resolucao[0]}x{self.resolucao[1]}, mas a imagem é "
                f"{largura}x{altura}. Calibre de novo nesta resolução."
            )
