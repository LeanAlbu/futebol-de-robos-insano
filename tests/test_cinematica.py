import math

import pytest

from vss.configuracao import ConfigRobo
from vss.controle.cinematica import (
    normalizar_rodas,
    rodas_para_vw,
    saturar,
    velocidade_maxima_roda,
    vw_para_rodas,
)


def test_vw_para_rodas_e_volta():
    assert vw_para_rodas(10.0, 0.0, 7.0) == (10.0, 10.0)
    assert vw_para_rodas(0.0, 2.0, 7.0) == pytest.approx((-7.0, 7.0))  # gira anti-horário no lugar
    for v, w in [(12.5, -1.3), (-30.0, 4.0), (0.0, 0.0)]:
        assert rodas_para_vw(*vw_para_rodas(v, w, 7.0), 7.0) == pytest.approx((v, w))


def test_saturar_preserva_a_curva():
    e, d = saturar(150.0, 50.0, 100.0)
    assert (e, d) == pytest.approx((100.0, 33.333), abs=1e-3)
    assert e / d == pytest.approx(3.0)
    assert saturar(-200.0, 100.0, 100.0) == pytest.approx((-100.0, 50.0))
    assert saturar(40.0, -60.0, 100.0) == (40.0, -60.0)


def test_normalizar_rodas():
    assert normalizar_rodas(44.0, 88.0, 88.0) == pytest.approx((0.5, 1.0))
    e, d = normalizar_rodas(176.0, -88.0, 88.0)
    assert (e, d) == pytest.approx((1.0, -0.5))
    assert normalizar_rodas(0.0, 0.0, 88.0) == (0.0, 0.0)


def test_velocidade_maxima_estimada_e_medida():
    r1 = ConfigRobo(1, 500, 0.80, 3.4, 7.0)
    # 500 rpm a 6 V; comando 1,0 = 80% de 7,4 V = 5,92 V -> 493 rpm na roda de 3,4 cm
    assert velocidade_maxima_roda(r1) == pytest.approx(500 * 0.8 * 7.4 / 6 * math.pi * 3.4 / 60)
    r3 = ConfigRobo(3, 1000, 0.50, 3.4, 7.0)
    assert velocidade_maxima_roda(r3) > velocidade_maxima_roda(r1)
    medido = ConfigRobo(1, 500, 0.80, 3.4, 7.0, velocidade_max_roda_cm_s=61.0)
    assert velocidade_maxima_roda(medido) == 61.0
