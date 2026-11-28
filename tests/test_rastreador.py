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
