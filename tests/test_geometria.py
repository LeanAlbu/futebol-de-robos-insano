import math

import pytest

from vss.geometria import (
    CAMPO,
    angulo_para,
    cm_para_px,
    corrigir_paralaxe,
    diferenca_angular,
    distancia,
    espelhar_angulo,
    espelhar_mundo,
    espelhar_ponto,
    na_area,
    normalizar_angulo,
    para_referencia_do_time,
    px_para_cm,
    rpm_para_cm_s,
)
from vss.modelos import EstadoBola, EstadoJogo, EstadoMundo, EstadoRobo

PI = math.pi


# --- normalização de ângulo ---------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        (0.0, 0.0),
        (PI / 2, PI / 2),
        (-PI / 2, -PI / 2),
        (PI, PI),
        (-PI, PI),  # o intervalo é (-π, π]: -π vira π
        (3 * PI, PI),
        (-3 * PI, PI),
        (2 * PI, 0.0),
        (-3 * PI / 2, PI / 2),
        (3 * PI / 2, -PI / 2),
        (100 * PI + 0.1, 0.1),
        (-100 * PI - 0.1, -0.1),
    ],
)
def test_normalizar_angulo(entrada, esperado):
    assert normalizar_angulo(entrada) == pytest.approx(esperado, abs=1e-9)


@pytest.mark.parametrize("a", [x * 0.37 for x in range(-60, 61)])
def test_normalizar_angulo_fica_no_intervalo_e_preserva_direcao(a):
    r = normalizar_angulo(a)
    assert -PI < r <= PI
    assert math.cos(r) == pytest.approx(math.cos(a), abs=1e-9)
    assert math.sin(r) == pytest.approx(math.sin(a), abs=1e-9)


def test_diferenca_angular_passa_por_pi_pelo_caminho_curto():
    assert diferenca_angular(math.radians(170), math.radians(-170)) == pytest.approx(
        math.radians(-20)
    )
    assert diferenca_angular(math.radians(-170), math.radians(170)) == pytest.approx(
        math.radians(20)
    )


def test_distancia_e_angulo_para():
    assert distancia((0, 0), (3, 4)) == pytest.approx(5)
    assert angulo_para((0, 0), (0, 10)) == pytest.approx(PI / 2)
    assert angulo_para((1, 1), (-1, 1)) == pytest.approx(PI)


# --- espelhamento do lado de ataque --------------------------------------------


def test_espelhar_ponto_e_angulo():
    assert espelhar_ponto((10.0, 20.0)) == (-10.0, -20.0)
    assert espelhar_angulo(0.0) == pytest.approx(PI)
    assert espelhar_angulo(PI / 2) == pytest.approx(-PI / 2)
    assert espelhar_angulo(-PI / 4) == pytest.approx(3 * PI / 4)


@pytest.mark.parametrize("theta", [0.0, 1.0, -2.5, PI, 3.0])
def test_espelhar_angulo_duas_vezes_volta_ao_original(theta):
    assert espelhar_angulo(espelhar_angulo(theta)) == pytest.approx(normalizar_angulo(theta))


def _mundo() -> EstadoMundo:
    return EstadoMundo(
        t=1.5,
        bola=EstadoBola(-70.0, 10.0, vx=-30.0, vy=5.0, visivel=True, t=1.5),
        aliados={
            1: EstadoRobo(1, -65.0, 0.0, theta=0.0, vx=2.0, vy=-1.0, w=0.5),
            3: EstadoRobo(3, 20.0, -30.0, theta=PI / 2, visivel=False),
        },
        adversarios=[EstadoRobo(-1, 40.0, 15.0, theta=0.3)],
        estado_jogo=EstadoJogo(),
    )


def test_espelhar_mundo_gira_tudo_180_graus():
    e = espelhar_mundo(_mundo())
    assert (e.bola.x, e.bola.y, e.bola.vx, e.bola.vy) == (70.0, -10.0, 30.0, -5.0)
    r1 = e.aliados[1]
    assert (r1.x, r1.y, r1.vx, r1.vy) == (65.0, -0.0, -2.0, 1.0)
    assert r1.theta == pytest.approx(PI)
    assert r1.w == 0.5  # sentido de giro não muda com rotação
    assert e.aliados[3].theta == pytest.approx(-PI / 2)
    assert e.adversarios[0].x == -40.0


def test_espelhar_mundo_preserva_o_que_nao_e_posicao():
    original = _mundo()
    e = espelhar_mundo(original)
    assert e.t == original.t
    assert e.bola.visivel and e.bola.t == 1.5
    assert set(e.aliados) == {1, 3}
    assert e.aliados[3].visivel is False
    assert e.estado_jogo == original.estado_jogo


def test_espelhar_mundo_nao_altera_o_original():
    original = _mundo()
    espelhar_mundo(original)
    assert original.bola.x == -70.0
    assert original.aliados[1].x == -65.0


def test_espelhar_mundo_duas_vezes_volta_ao_original():
    original = _mundo()
    volta = espelhar_mundo(espelhar_mundo(original))
    assert volta.bola == original.bola
    assert volta.aliados[1].x == original.aliados[1].x
    assert volta.aliados[1].theta == pytest.approx(original.aliados[1].theta)


def test_referencia_do_time_atacando_para_a_esquerda():
    # na imagem a bola está perto do gol da esquerda, que é o gol adversário
    e = para_referencia_do_time(_mundo(), atacando_para_direita=False)
    assert (e.bola.x, e.bola.y) == (70.0, -10.0)
    assert distancia((e.bola.x, e.bola.y), CAMPO.gol_adversario) < 15


def test_referencia_do_time_atacando_para_a_direita_nao_muda_nada():
    original = _mundo()
    assert para_referencia_do_time(original, atacando_para_direita=True) is original


# --- cm <-> pixel de desenho ----------------------------------------------------

ESCALA = 4.0
ORIGEM = (400.0, 300.0)


def test_centro_do_campo_vai_para_a_origem_da_tela():
    assert cm_para_px((0.0, 0.0), ESCALA, ORIGEM) == (400, 300)


def test_y_do_campo_para_cima_vira_y_da_tela_para_baixo():
    # canto superior direito do campo: x = +75, y = +65
    assert cm_para_px((75.0, 65.0), ESCALA, ORIGEM) == (700, 40)
    assert cm_para_px((-75.0, -65.0), ESCALA, ORIGEM) == (100, 560)


@pytest.mark.parametrize("p", [(0.0, 0.0), (12.5, -33.25), (-75.0, 65.0)])
def test_cm_px_ida_e_volta(p):
    u, v = cm_para_px(p, ESCALA, ORIGEM)
    assert px_para_cm((u, v), ESCALA, ORIGEM) == pytest.approx(p, abs=0.5 / ESCALA)


def test_paralaxe():
    # objeto a 7,5 cm de altura, câmera a 200 cm: 100 cm do centro viram 96,25
    assert corrigir_paralaxe((100.0, 0.0), (0.0, 0.0), 200.0, 7.5) == pytest.approx((96.25, 0.0))
    assert corrigir_paralaxe((5.0, 3.0), (5.0, 3.0), 200.0, 7.5) == pytest.approx((5.0, 3.0))
    assert corrigir_paralaxe((10.0, 10.0), (2.0, -2.0), 250.0, 0.0) == pytest.approx((10.0, 10.0))
    with pytest.raises(ValueError):
        corrigir_paralaxe((1.0, 1.0), (0.0, 0.0), 5.0, 7.5)


def test_rpm_para_cm_s():
    assert rpm_para_cm_s(60, 1 / PI) == pytest.approx(1.0)
    assert rpm_para_cm_s(500, 3.4) == pytest.approx(89.01, abs=0.01)
    assert rpm_para_cm_s(-500, 3.4) == pytest.approx(-89.01, abs=0.01)


# --- campo oficial ----------------------------------------------------------------


def test_medidas_do_campo():
    assert (CAMPO.meio_x, CAMPO.meio_y) == (75.0, 65.0)
    assert CAMPO.gol_adversario == (75.0, 0.0)
    assert CAMPO.gol_proprio == (-75.0, 0.0)
    assert CAMPO.raio_arco == pytest.approx(12.5)


@pytest.mark.parametrize(
    ("p", "dentro"),
    [
        ((-70.0, 0.0), True),  # meio do retângulo
        ((-74.9, 34.9), True),  # canto do retângulo
        ((-70.0, 35.5), False),  # acima do retângulo
        ((-60.5, 0.0), True),  # logo depois da linha da área, no arco
        ((-55.2, 0.0), True),  # quase na ponta do arco (flecha de 5 cm)
        ((-54.8, 0.0), False),  # além da flecha
        ((-59.0, 9.5), False),  # na altura da ponta da corda, já fora do arco
        ((-59.5, 11.0), False),  # fora da corda de 20 cm
        ((-76.0, 0.0), False),  # dentro do gol, não da área
        ((70.0, 0.0), False),  # área do outro lado
    ],
)
def test_na_area_propria(p, dentro):
    assert na_area(p) is dentro


def test_na_area_adversaria_e_simetrica():
    assert na_area((70.0, 5.0), propria=False)
    assert na_area((60.5, 0.0), propria=False)
    assert not na_area((-70.0, 0.0), propria=False)
