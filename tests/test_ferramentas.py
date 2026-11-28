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
    ["ferramentas.sondar_camera", "ferramentas.gravar_video", "ferramentas.medir_bola", "ferramentas.medir_robos", "vss.visao.calibrar"],
)
def test_ferramentas_importam(modulo):
    importlib.import_module(modulo)


def test_media_circular_passa_por_pi():
    import math

    from ferramentas.medir_robos import media_circular

    media, desvio = media_circular([math.radians(a) for a in (178, -178, 179, -179)])
    assert abs(abs(math.degrees(media)) - 180) < 0.01
    assert math.degrees(desvio) < 2


def test_resumo_de_pose_conta_trocas_e_erro():
    import math

    from ferramentas.medir_robos import _resumir
    from vss.visao.detector_robos import DeteccaoRobo

    def d(id_robo, graus):
        return DeteccaoRobo(id_robo, 0.1, 0.0, math.radians(graus), (-2.0, 0.0), ("verde", "rosa"))

    amostras = [[d(3, 92)], [d(3, 88)], [d(4, 90)], []]  # um quadro com ID trocado, um sem nada
    linha = _resumir("teste", (0.0, 0.0), 90.0, amostras, 3)
    assert linha["deteccao_pct"] == 50.0
    assert linha["quadros_com_id_trocado"] == 1
    assert linha["erro_graus"] == pytest.approx(0.0, abs=0.01)
    assert linha["desvio_graus"] == pytest.approx(2.0, abs=0.1)
