import cv2
import numpy as np
import pytest
from conftest import FAIXA_LARANJA, LARANJA_BGR, desenhar_disco, quadro_vazio

from vss.geometria import distancia
from vss.visao.detector import DetectorBola


@pytest.fixture
def detector(calib):
    return DetectorBola(calib, FAIXA_LARANJA)


@pytest.mark.parametrize("p", [(0.0, 0.0), (60.3, -50.7), (-70.0, 30.0), (12.4, 61.0), (79.0, 0.0)])
def test_acha_a_bola_em_cm(calib, detector, p):
    candidatos, _ = detector.candidatos(desenhar_disco(quadro_vazio(), calib, p))
    assert len(candidatos) == 1
    assert distancia(candidatos[0].cm, p) < 0.2
    assert candidatos[0].circularidade > 0.8


def test_campo_vazio_nao_tem_candidato(detector):
    assert detector.candidatos(quadro_vazio())[0] == []


def test_lateral_comprida_do_chassi_nao_vira_bola(calib, detector):
    q = quadro_vazio()
    u, v = np.round(calib.cm_para_px([(20.0, 20.0)])[0]).astype(int)
    cv2.rectangle(q, (u, v), (u + 45, v + 8), LARANJA_BGR, -1)  # tira laranja vista de lado
    assert detector.candidatos(q)[0] == []


def test_mancha_pequena_ou_grande_demais(calib, detector):
    q = quadro_vazio()
    desenhar_disco(q, calib, (-30.0, 0.0), raio_cm=0.4)
    desenhar_disco(q, calib, (30.0, 0.0), raio_cm=5.0)
    assert detector.candidatos(q)[0] == []


def test_fora_do_campo_e_ignorado(calib, detector):
    q = desenhar_disco(quadro_vazio(), calib, (81.0, 40.0))  # atrás da parede, ao lado do gol
    assert detector.candidatos(q)[0] == []


def test_descarta_candidato_na_pegada_de_robo(calib, detector):
    q = desenhar_disco(quadro_vazio(), calib, (10.0, 10.0))
    assert detector.candidatos(q, robos_cm=[(13.0, 11.0)])[0] == []
    assert len(detector.candidatos(q, robos_cm=[(40.0, 40.0)])[0]) == 1


def test_escolhe_o_mais_perto_da_previsao(calib, detector):
    q = quadro_vazio()
    desenhar_disco(q, calib, (-30.0, 0.0))
    desenhar_disco(q, calib, (30.0, 0.0))
    candidatos, _ = detector.candidatos(q)
    assert len(candidatos) == 2
    assert DetectorBola.escolher(candidatos, (25.0, 5.0)).cm[0] == pytest.approx(30.0, abs=0.3)
    assert DetectorBola.escolher(candidatos, (-25.0, 5.0)).cm[0] == pytest.approx(-30.0, abs=0.3)
    assert DetectorBola.escolher(candidatos, None) is not None
    assert DetectorBola.escolher([], (0.0, 0.0)) is None


def test_bola_meio_coberta_ainda_e_candidata(calib, detector):
    q = desenhar_disco(quadro_vazio(), calib, (0.0, 0.0))
    u, v = np.round(calib.cm_para_px([(0.0, 0.0)])[0]).astype(int)
    q[:, u:u + 40] = 0  # metade direita escondida
    assert len(detector.candidatos(q)[0]) == 1
