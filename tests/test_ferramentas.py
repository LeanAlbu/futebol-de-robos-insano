import importlib

import cv2
import pytest

from ferramentas.medir_bola import marcas
from vss.geometria import CAMPO
from vss.visao.calibracao import PONTOS_REFERENCIA
from vss.visao.captura import fourcc_texto


def test_marcas_de_medicao():
    lista = marcas()
    pontos = [p for _, p in lista]
    # centro + 2 cruzes de pênalti + 4 cruzes de bola livre com 2 círculos cada
    assert len(lista) == 15 and len(set(pontos)) == 15
    assert (0.0, 0.0) in pontos and (37.5, 0.0) in pontos and (-37.5, -40.0) in pontos
    assert (57.5, 40.0) in pontos and (-17.5, 40.0) in pontos
    for x, y in pontos:
        assert abs(x) < CAMPO.meio_x and abs(y) < CAMPO.meio_y
    # medição independente da calibração: nenhuma marca é ponto de referência
    assert not set(pontos) & {p for _, p in PONTOS_REFERENCIA}


def test_fourcc_texto():
    assert fourcc_texto(cv2.VideoWriter_fourcc(*"MJPG")) == "MJPG"
    assert fourcc_texto(cv2.VideoWriter_fourcc(*"YUY2")) == "YUY2"
    assert fourcc_texto(0x7D36E9FD) == "?"


@pytest.mark.parametrize(
    "modulo",
    ["ferramentas.sondar_camera", "ferramentas.gravar_video", "ferramentas.medir_bola", "vss.visao.calibrar"],
)
def test_ferramentas_importam(modulo):
    importlib.import_module(modulo)
