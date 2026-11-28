import math
import random

import pytest

from simulador.fisica import BolaSim, MundoSimulado, RoboSim, dentro, montar_mundo, poligono_campo
from vss.configuracao import ConfigSimulador
from vss.modelos import ComandoRoda

DT = 1 / 60
CFG = ConfigSimulador(adversarios=())


def _mundo(robos=(), **kw) -> MundoSimulado:
    m = MundoSimulado(CFG, list(robos), **kw)
    m.bola = BolaSim(-60.0, -55.0)  # longe, para não atrapalhar
    return m


def _rodar(m: MundoSimulado, segundos: float, comandos=()):
    for _ in range(round(segundos / DT)):
        m.aplicar(comandos)
        m.passo(DT)


def test_poligono_do_campo():
    p = poligono_campo()
    assert dentro((0, 0), p) and dentro((80, 0), p) and dentro((-84, 19), p)  # centro e dentro dos gols
    assert not dentro((80, 30), p)  # atrás da parede, ao lado do gol
    assert not dentro((-74, 64), p)  # atrás do triângulo do canto
    assert dentro((-70, 60), p)


def test_robo_anda_reto_e_gira_no_lugar():
    r = RoboSim(1, 0.0, 0.0, 0.0, v_max_roda=80.0)
    m = _mundo([r])
    _rodar(m, 0.5, [ComandoRoda(1, 1.0, 1.0)])
    assert r.x == pytest.approx(80 * 0.5 - 80 * 0.08, abs=1.5)  # menos o atraso do motor
    assert abs(r.y) < 1e-6 and abs(r.theta) < 1e-9
    x0 = r.x
    _rodar(m, 0.1, [ComandoRoda(1, -0.5, 0.5)])  # ~11 rad/s: 0,1 s é menos de meia volta
    assert 0 < r.theta < math.pi  # roda direita mais rápida: anti-horário
    assert r.x - x0 == pytest.approx(80 * 0.08 * (1 - math.exp(-0.1 / 0.08)), abs=0.5)  # só a inércia do motor


def test_robo_para_na_parede_sem_atravessar():
    r = RoboSim(1, 60.0, 50.0, math.radians(30), v_max_roda=80.0)
    m = _mundo([r])
    _rodar(m, 3.0, [ComandoRoda(1, 1.0, 1.0)])
    meio = 7.5 / 2
    assert all(dentro(c, m.poligono) or min(abs(c[0]) - 75, abs(c[1]) - 65) < 0.05 for c in r.cantos(meio))
    assert r.x < 75 and r.y < 65


def test_bola_quica_na_parede_com_restituicao():
    m = _mundo()
    m.bola = BolaSim(0.0, 50.0, 0.0, 100.0)
    _rodar(m, 0.3)
    assert m.bola.vy < 0
    rapidez = abs(m.bola.vy)
    assert rapidez == pytest.approx(100 * 0.8 * math.exp(-0.8 * 0.3), rel=0.05)


def test_bola_nunca_sai_do_campo():
    rng = random.Random(1)
    m = _mundo()
    for _ in range(40):
        a = rng.uniform(-math.pi, math.pi)
        m.bola = BolaSim(rng.uniform(-60, 60), rng.uniform(-50, 50), 350 * math.cos(a), 350 * math.sin(a))
        for _ in range(90):
            m.passo(DT)
            raio_ok = dentro((m.bola.x, m.bola.y), m.poligono)
            assert raio_ok or m.pausa_ate  # só sai do polígono... nunca, nem no gol (o gol está dentro)
        m.pausa_ate = 0.0


def test_quina_do_canto_devolve_a_bola():
    m = _mundo()
    m.bola = BolaSim(-60.0, 50.0, -150.0, 150.0)  # direto para o canto superior esquerdo
    _rodar(m, 0.6)
    assert m.bola.x > -75 and m.bola.y < 65
    assert math.hypot(m.bola.vx, m.bola.vy) > 10  # não ficou presa


@pytest.mark.parametrize(("direita", "lado_bola", "placar"), [(True, 1, "nos"), (True, -1, "eles"), (False, 1, "eles"), (False, -1, "nos")])
def test_gol_quando_a_bola_passa_inteira(direita, lado_bola, placar):
    m = _mundo(atacando_para_direita=direita)
    m.bola = BolaSim(lado_bola * 70.0, 0.0, lado_bola * 120.0, 0.0)
    _rodar(m, 0.3)
    assert m.placar[placar] == 1 and sum(m.placar.values()) == 1
    _rodar(m, 1.0)  # pausa depois do gol
    assert (m.bola.x, m.bola.y) == (0.0, 0.0)


def test_bola_na_linha_nao_e_gol():
    m = _mundo()
    m.bola = BolaSim(75.5, 0.0, 0.0, 0.0)  # centro passou, a bola inteira não
    _rodar(m, 0.2)
    assert m.placar == {"nos": 0, "eles": 0}


def test_robo_empurra_a_bola_para_frente_sem_chute():
    r = RoboSim(1, 0.0, 0.0, 0.0, v_max_roda=80.0)
    m = _mundo([r])
    m.bola = BolaSim(3.75 + 2.2, 0.0)
    _rodar(m, 0.5, [ComandoRoda(1, 0.5, 0.5)])
    assert m.bola.x > r.x + 5.8  # na frente do robô
    assert abs(m.bola.y) < 0.5  # na direção da frente, não "pela normal" de qualquer jeito
    assert m.bola.vx < 40 * 1.5  # empurrão, não chute


def test_bola_encostada_de_lado_nao_e_lancada_para_frente():
    r = RoboSim(1, 0.0, 0.0, 0.0, v_max_roda=80.0)
    m = _mundo([r])
    m.bola = BolaSim(0.0, 3.75 + 2.1)  # encostada na lateral
    _rodar(m, 0.3, [ComandoRoda(1, 0.6, 0.6)])
    assert abs(m.bola.vx) < 1.0


def test_robos_nao_se_sobrepoem():
    a = RoboSim(1, -10.0, 0.0, 0.0, v_max_roda=80.0)
    b = RoboSim(2, 10.0, 0.0, math.pi, v_max_roda=80.0)
    m = _mundo([a, b])
    _rodar(m, 1.0, [ComandoRoda(1, 1.0, 1.0), ComandoRoda(2, 1.0, 1.0)])
    assert math.hypot(a.x - b.x, a.y - b.y) >= 7.5 - 1e-6


def test_goleiro_adversario_segue_a_bola():
    cfg = ConfigSimulador(adversarios=("goleiro",))
    m = montar_mundo(cfg, {}, atacando_para_direita=True)
    goleiro = m.robos[0]
    assert goleiro.x == pytest.approx(67.0)
    m.bola = BolaSim(30.0, 12.0)
    _rodar(m, 2.0)
    assert goleiro.y == pytest.approx(12.0, abs=2.0)
    assert goleiro.x == pytest.approx(67.0, abs=2.0)


def test_montar_mundo_posicoes_por_papel_e_lado():
    m = montar_mundo(CFG, {1: ("goleiro", 7.0, 80.0), 3: ("atacante", 7.0, 100.0)}, atacando_para_direita=False)
    assert m.robo(1).x == pytest.approx(67.0)  # atacando para a esquerda: nosso gol é o da direita
    assert m.robo(3).x > 0 and m.robo(3).v_max_roda == 100.0
    assert {r.id for r in m.robos if r.aliado} == {1, 3}
