import math

import pytest
from conftest import FAIXAS, TABELA, calibracao_com_cores, desenhar_robo, quadro_vazio

from vss.geometria import diferenca_angular, distancia
from vss.visao.detector_robos import DetectorRobos


@pytest.fixture
def calib():
    return calibracao_com_cores()


def _detector(calib, offsets=None, adversario=True):
    ids = {c: FAIXAS[c] for c in ("verde", "rosa")}
    return DetectorRobos(calib, FAIXAS["azul"], ids, TABELA, offsets, FAIXAS["amarelo"] if adversario else None)


def _hsv(detector, quadro):
    import cv2

    x, y, w, h = detector.roi
    return cv2.cvtColor(quadro[y: y + h, x: x + w], cv2.COLOR_BGR2HSV)


def _erro_angulo_graus(theta, esperado_graus):
    return abs(math.degrees(diferenca_angular(theta, math.radians(esperado_graus))))


@pytest.mark.parametrize("theta", [0, 30, 90, 135, 180, -45, -90, 179, -179, 7])
@pytest.mark.parametrize("id_robo", [1, 2, 3, 4])
def test_pose_e_id_em_qualquer_angulo(calib, theta, id_robo):
    x, y = 20.0, -15.0
    det = _detector(calib)
    r = det.detectar(_hsv(det, desenhar_robo(quadro_vazio(), calib, x, y, theta, id_robo)))
    assert len(r.robos) == 1
    d = r.robos[0]
    assert d.id == id_robo
    assert distancia((d.x, d.y), (x, y)) < 0.3  # centro: meio entre faixa e quadrados
    assert _erro_angulo_graus(d.theta, theta) < 1.5  # quantização dos pixels


@pytest.mark.parametrize("p", [(-68.0, 58.0), (68.0, -58.0), (0.0, 60.0), (-70.0, 0.0)])
def test_perto_das_paredes(calib, p):
    det = _detector(calib)
    r = det.detectar(_hsv(det, desenhar_robo(quadro_vazio(), calib, *p, 60, 3)))
    assert [d.id for d in r.robos] == [3]


@pytest.mark.parametrize("id_robo", [1, 2])
@pytest.mark.parametrize("theta", [0, 50, -120])
def test_quadrados_da_mesma_cor_emendados(calib, id_robo, theta):
    det = _detector(calib)
    q = desenhar_robo(quadro_vazio(), calib, -30.0, 20.0, theta, id_robo, emendados=True)
    d = det.detectar(_hsv(det, q)).robos
    assert [x.id for x in d] == [id_robo]
    assert _erro_angulo_graus(d[0].theta, theta) < 2.0


def test_dois_robos_lado_a_lado(calib):
    det = _detector(calib)
    q = quadro_vazio()
    desenhar_robo(q, calib, 0.0, 0.0, 0, 3)
    desenhar_robo(q, calib, 0.0, 8.0, 0, 4)  # encostados pela lateral
    desenhar_robo(q, calib, 9.0, 0.0, 180, 1)  # de frente para o primeiro
    r = det.detectar(_hsv(det, q))
    assert sorted(d.id for d in r.robos) == [1, 3, 4]
    assert not r.faixas_sem_id


def test_offset_do_robo_soma_no_angulo(calib):
    det = _detector(calib, offsets={3: math.radians(10)})
    d = det.detectar(_hsv(det, desenhar_robo(quadro_vazio(), calib, 0.0, 0.0, 175, 3))).robos[0]
    assert _erro_angulo_graus(d.theta, -175) < 1.0  # 175 + 10 dá a volta


def test_etiqueta_incompleta_vira_faixa_sem_id(calib):
    det = _detector(calib)
    r = det.detectar(_hsv(det, desenhar_robo(quadro_vazio(), calib, 10.0, 10.0, 0, 3, so_um_quadrado=True)))
    assert r.robos == [] and len(r.faixas_sem_id) == 1


def test_dupla_fora_da_tabela_tem_id_none(calib):
    ids = {c: FAIXAS[c] for c in ("verde", "rosa")}
    det = DetectorRobos(calib, FAIXAS["azul"], ids, {("verde", "rosa"): 3})
    d = det.detectar(_hsv(det, desenhar_robo(quadro_vazio(), calib, 0.0, 0.0, 0, 4))).robos
    assert len(d) == 1 and d[0].id is None and d[0].cores == ("rosa", "verde")


def test_adversario_so_posicao(calib):
    det = _detector(calib)
    q = desenhar_robo(quadro_vazio(), calib, 30.0, 30.0, 0, 3, cor_time="amarelo")
    r = det.detectar(_hsv(det, q))
    assert r.robos == []
    assert len(r.adversarios) == 1
    # centroide da faixa de trás: 2,25 cm atrás do centro
    assert distancia(r.adversarios[0], (30.0 - 2.25, 30.0)) < 0.3
    assert set(r.mascaras) >= {"time", "adversario"}


def test_sem_faixa_de_adversario(calib):
    det = _detector(calib, adversario=False)
    q = desenhar_robo(quadro_vazio(), calib, 30.0, 30.0, 0, 3, cor_time="amarelo")
    assert det.detectar(_hsv(det, q)).adversarios == []


def test_dois_robos_de_costas_com_faixas_emendadas(calib):
    det = _detector(calib)
    q = quadro_vazio()
    desenhar_robo(q, calib, 0.0, 0.0, 0, 3)
    desenhar_robo(q, calib, -8.0, 0.0, 180, 2)  # faixas encostadas pela ponta
    r = det.detectar(_hsv(det, q))
    poses = {d.id: d for d in r.robos}
    assert set(poses) == {2, 3}
    assert distancia((poses[2].x, poses[2].y), (-8.0, 0.0)) < 0.5
    assert _erro_angulo_graus(poses[2].theta, 180) < 3.0
