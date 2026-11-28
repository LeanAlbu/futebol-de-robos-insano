import pytest

from vss.visao.rastreador import RastreadorBola

DT = 1 / 60


def _seguir(r: RastreadorBola, n: int, v: float = 60.0, y: float = 10.0):
    estado = None
    for k in range(n):
        t = k * DT
        estado = r.atualizar(t, (-50.0 + v * t, y))
    return estado, (n - 1) * DT


def test_sem_deteccao_nenhuma_bola_invisivel():
    r = RastreadorBola()
    assert r.atualizar(0.0, None).visivel is False
    assert r.previsao(0.0) is None


def test_estima_velocidade_constante():
    r = RastreadorBola()
    estado, t = _seguir(r, 60)
    assert estado.visivel
    assert estado.x == pytest.approx(-50 + 60 * t, abs=0.5)
    assert estado.vx == pytest.approx(60, abs=3)
    assert estado.vy == pytest.approx(0, abs=3)


def test_previsao_durante_oclusao_e_depois_perde():
    r = RastreadorBola()
    estado, t = _seguir(r, 60)
    x0 = estado.x
    assert r.previsao(t + 0.1) == pytest.approx((x0 + 6.0, 10.0), abs=1.0)
    oculta = r.atualizar(t + 0.1, None)
    assert oculta.visivel and oculta.x == pytest.approx(x0 + 6.0, abs=1.0)
    perdida = r.atualizar(t + 0.35, None)  # mais de 0,3 s sem ver
    assert perdida.visivel is False
    assert r.atualizar(t + 1.0, None).x == perdida.x  # congela a última posição
    assert r.previsao(t + 1.0) is None


def test_reencontra_depois_de_perder():
    r = RastreadorBola()
    _, t = _seguir(r, 30)
    r.atualizar(t + 0.5, None)
    volta = r.atualizar(t + 0.6, (40.0, -20.0))
    assert volta.visivel and (volta.x, volta.y) == pytest.approx((40.0, -20.0))


def test_salto_grande_reinicia_o_filtro():
    r = RastreadorBola()
    for k in range(20):
        r.atualizar(k * DT, (0.0, 0.0))
    estado = r.atualizar(20 * DT, (50.0, 0.0))  # juiz reposicionou a bola
    assert estado.x == pytest.approx(50.0)
    assert estado.vx == 0.0


def test_t_da_bola_e_o_da_ultima_deteccao():
    r = RastreadorBola()
    r.atualizar(1.0, (0.0, 0.0))
    assert r.atualizar(1.1, None).t == 1.0


# --- robôs ---------------------------------------------------------------------

import math

from vss.visao.rastreador import RastreadorRobo, RastreadorRobos


def test_robo_nunca_visto_e_none():
    assert RastreadorRobo(1).atualizar(0.0, None) is None


def test_robo_suaviza_e_estima_velocidades():
    r = RastreadorRobo(3)
    e = None
    for k in range(90):
        t = k * DT
        e = r.atualizar(t, (10.0 + 30.0 * t, -5.0, math.radians(45) * t))  # 30 cm/s e 45 graus/s
    assert e.visivel and e.id == 3
    assert e.x == pytest.approx(10 + 30 * 89 * DT, abs=1.0)  # o atraso da suavização é pequeno
    assert e.vx == pytest.approx(30, abs=2)
    assert e.w == pytest.approx(math.radians(45), abs=0.05)


def test_angulo_nao_pula_na_volta_de_pi():
    r = RastreadorRobo(1)
    for k, graus in enumerate([178, -179, 179, -178, 180, -177]):
        e = r.atualizar(k * DT, (0.0, 0.0, math.radians(graus)))
        assert abs(abs(math.degrees(e.theta)) - 180) < 4  # sempre perto de ±180, nunca perto de 0


def test_robo_perdido_depois_de_0_3_s_e_reaparece():
    r = RastreadorRobo(2)
    r.atualizar(0.0, (5.0, 5.0, 0.0))
    assert r.atualizar(0.2, None).visivel
    perdido = r.atualizar(0.35, None)
    assert not perdido.visivel and perdido.vx == 0.0
    volta = r.atualizar(0.5, (40.0, 5.0, 1.0))
    assert volta.visivel and volta.x == 40.0  # reinicia, sem suavizar a partir da posição velha


def test_adversarios_mantem_id_por_proximidade():
    r = RastreadorRobos([1, 3])
    _, adv = r.atualizar(0.0, {}, [(0.0, 0.0), (50.0, 0.0)])
    ids = {round(e.x): e.id for e in adv}
    for k in range(1, 10):
        _, adv = r.atualizar(k * DT, {}, [(50.0 + k, 0.0), (0.0, k * 0.5)])  # ordem trocada
    novo = {e.id: e for e in adv}
    assert novo[ids[0]].x < 5 and novo[ids[50]].x > 50
    assert all(e.id < 0 for e in adv)


def test_adversario_some_e_e_esquecido():
    r = RastreadorRobos([])
    r.atualizar(0.0, {}, [(0.0, 0.0)])
    assert len(r.atualizar(0.4, {}, [])[1]) == 1
    assert r.atualizar(0.6, {}, [])[1] == []


def test_aliados_so_aparecem_depois_de_vistos():
    r = RastreadorRobos([1, 3])
    aliados, _ = r.atualizar(0.0, {3: (1.0, 2.0, 0.5)}, [])
    assert list(aliados) == [3]
