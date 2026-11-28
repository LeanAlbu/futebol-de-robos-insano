import numpy as np
import pytest

from vss.visao.calibracao import FaixaHSV
from vss.visao.segmentacao import amostrar_faixa, limpar, mascara_hsv


def _hsv(*pixels):
    return np.array([pixels], dtype=np.uint8)


@pytest.mark.parametrize(("h", "dentro"), [(15, True), (5, True), (25, True), (4, False), (40, False), (175, False)])
def test_faixa_normal(h, dentro):
    m = mascara_hsv(_hsv((h, 200, 200)), FaixaHSV(5, 25, 100, 255, 100, 255))
    assert bool(m[0, 0] == 255) is dentro


@pytest.mark.parametrize(("h", "dentro"), [(175, True), (179, True), (0, True), (8, True), (9, False), (90, False), (169, False)])
def test_faixa_que_passa_pelo_vermelho(h, dentro):
    m = mascara_hsv(_hsv((h, 200, 200)), FaixaHSV(170, 8, 100, 255, 100, 255))
    assert bool(m[0, 0] == 255) is dentro


def test_saturacao_e_brilho():
    faixa = FaixaHSV(5, 25, 100, 255, 100, 255)
    m = mascara_hsv(_hsv((15, 50, 200), (15, 200, 50), (15, 200, 200)), faixa)
    assert list(m[0]) == [0, 0, 255]  # pouco saturado (branco/cinza) e escuro ficam fora


def test_limpar_tira_ponto_solto_e_fecha_buraco():
    m = np.zeros((40, 40), np.uint8)
    m[2, 2] = 255  # ruído
    m[15:30, 15:30] = 255
    m[22, 22] = 0  # reflexo no meio da bola
    limpa = limpar(m)
    assert limpa[2, 2] == 0
    assert limpa[22, 22] == 255


def test_amostrar_faixa_centraliza_e_trata_vermelho():
    hsv = np.full((9, 9, 3), (176, 220, 230), np.uint8)
    f = amostrar_faixa(hsv, 4, 4)
    assert f.circular and (f.h_min, f.h_max) == (168, 4)
    assert mascara_hsv(_hsv((176, 220, 230), (2, 220, 230)), f).all()
    laranja = amostrar_faixa(np.full((9, 9, 3), (15, 250, 250), np.uint8), 4, 4)
    assert (laranja.h_min, laranja.h_max, laranja.s_min, laranja.v_min) == (7, 23, 170, 170)
