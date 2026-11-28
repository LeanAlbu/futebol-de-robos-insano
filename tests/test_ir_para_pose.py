"""Aceite da Fase 1 automatizado: o robô vai até o ponto sem oscilar, em malha
fechada com a física do simulador e a visão com ruído e atraso."""

import math
import random
from collections import deque
from dataclasses import replace

import pytest

from ferramentas.teste_controle import Medicao
from simulador.fisica import BolaSim, montar_mundo
from vss.configuracao import ConfigRobo, ConfigSimulador
from vss.controle.ir_para_pose import GanhosControle, IrParaPose, ganhos_do_robo
from vss.modelos import ComandoRoda, EstadoRobo

DT = 1 / 60


def _malha_fechada(inicio, alvo, v_max=87.8, ruido=0.3, ruido_ang=1.0, atraso=2, segundos=4.0, theta_final=None, seed=0):
    rng = random.Random(seed)
    mundo = montar_mundo(ConfigSimulador(adversarios=()), {3: ("atacante", 7.0, v_max)})
    mundo.bola = BolaSim(-60.0, -55.0)
    r = mundo.robo(3)
    r.x, r.y, r.theta = inicio
    ctrl = IrParaPose(7.0, v_max)
    fila = deque()
    med = Medicao(0.0, alvo, math.hypot(r.x - alvo[0], r.y - alvo[1]))
    resumo = None
    for _ in range(round(segundos / DT)):
        e = mundo.estado_real().aliados[3]
        fila.append(replace(e, x=e.x + rng.gauss(0, ruido), y=e.y + rng.gauss(0, ruido),
                            theta=e.theta + math.radians(rng.gauss(0, ruido_ang))))
        medido = fila.popleft() if len(fila) > atraso else fila[0]
        mundo.aplicar([ComandoRoda(3, *ctrl.comando(medido, alvo, theta_final))])
        mundo.passo(DT)
        resumo = med.registrar(mundo.t, math.hypot(r.x - alvo[0], r.y - alvo[1]), r.w) or resumo
    return r, med, resumo


CASOS = [
    ((-40.0, 0.0, 0.0), (40.0, 0.0)),  # reto, longe
    ((-40.0, 0.0, 0.0), (-40.0, 30.0)),  # alvo de lado
    ((0.0, 0.0, 0.0), (-30.0, 5.0)),  # alvo atrás: vai de ré
    ((20.0, -30.0, 1.0), (-50.0, 40.0)),  # diagonal
    ((0.0, 0.0, 0.0), (3.0, 3.0)),  # alvo muito perto
    ((60.0, 50.0, -2.5), (-60.0, -50.0)),  # campo inteiro
    ((-67.0, 0.0, math.pi / 2), (-67.0, 15.0)),  # goleiro andando de lado
]


@pytest.mark.parametrize(("inicio", "alvo"), CASOS)
@pytest.mark.parametrize("cenario", [
    dict(),  # visão simulada padrão: 0,3 cm, 1 grau, 2 quadros
    dict(ruido=0.0, ruido_ang=0.0, atraso=0),
    dict(ruido=0.5, ruido_ang=2.0, atraso=4),
    dict(v_max=175.0),  # atacante na corrida
])
def test_chega_sem_oscilar(inicio, alvo, cenario):
    r, med, resumo = _malha_fechada(inicio, alvo, **cenario)
    assert med.t_chegada is not None and med.t_chegada < 3.0
    assert resumo is not None and "sem oscilar" in resumo
    assert med.maior_afastamento <= 3.0 and med.trocas_giro <= 2
    assert math.hypot(r.x - alvo[0], r.y - alvo[1]) < 2.0


def test_alvo_atras_vai_de_re():
    ctrl = IrParaPose(7.0, 88.0)
    e, d = ctrl.comando(EstadoRobo(1, 0.0, 0.0, 0.0), (-30.0, 0.0))
    assert e < 0 and d < 0 and e == pytest.approx(d)
    assert ctrl.de_re


def test_histerese_frente_re_nao_troca_com_alvo_de_lado():
    ctrl = IrParaPose(7.0, 88.0)
    sentidos = []
    for k in range(40):  # alvo oscilando em volta de 90 graus (bem de lado)
        a = math.radians(90 + (8 if k % 2 else -8))
        ctrl.comando(EstadoRobo(1, 0.0, 0.0, 0.0), (20 * math.cos(a), 20 * math.sin(a)))
        sentidos.append(ctrl.de_re)
    assert len(set(sentidos)) == 1


def test_parado_no_alvo_e_gira_ate_o_angulo_final():
    ctrl = IrParaPose(7.0, 88.0)
    assert ctrl.comando(EstadoRobo(1, 10.0, 10.0, 0.0), (10.5, 10.0)) == (0.0, 0.0)
    e, d = ctrl.comando(EstadoRobo(1, 10.0, 10.0, 0.0), (10.5, 10.0), theta_final=math.pi / 2)
    assert e < 0 < d and e == pytest.approx(-d)  # gira no lugar, anti-horário
    assert ctrl.comando(EstadoRobo(1, 10.0, 10.0, math.pi / 2), (10.5, 10.0), theta_final=math.pi / 2) == (0.0, 0.0)


def test_angulo_final_em_malha_fechada():
    r, _, _ = _malha_fechada((0.0, 0.0, 0.0), (20.0, 20.0), theta_final=math.radians(-90))
    assert abs(math.degrees(math.remainder(r.theta + math.pi / 2, 2 * math.pi))) < 6


def test_comando_sempre_no_intervalo():
    ctrl = IrParaPose(7.0, 50.0)
    rng = random.Random(3)
    for _ in range(300):
        robo = EstadoRobo(1, rng.uniform(-70, 70), rng.uniform(-60, 60), rng.uniform(-math.pi, math.pi))
        e, d = ctrl.comando(robo, (rng.uniform(-70, 70), rng.uniform(-60, 60)), rng.choice([None, 1.0]))
        assert -1 <= e <= 1 and -1 <= d <= 1
        ComandoRoda(1, e, d)  # não levanta erro


def test_ganhos_do_robo_vem_do_yaml():
    base = GanhosControle()
    assert ganhos_do_robo(ConfigRobo(1, 500, 0.8, 3.4, 7.0)) == base
    g = ganhos_do_robo(ConfigRobo(1, 500, 0.8, 3.4, 7.0, ganho_v=2.0, ganho_w=5.0))
    assert (g.kv, g.kw) == (2.0, 5.0)
