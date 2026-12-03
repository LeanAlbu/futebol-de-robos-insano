"""Testes de estratégia em cm, incluindo partida fechada no simulador."""

import math
from dataclasses import replace
from pathlib import Path

import pytest

from simulador.fisica import BolaSim, montar_mundo
from simulador.sessao import SessaoSimulador
from vss.configuracao import carregar
from vss.controle.cinematica import velocidade_maxima_roda
from vss.estrategia.atacante import Atacante
from vss.estrategia.conducao import CONTATO, ameaca_o_proprio_gol
from vss.estrategia.dupla import EstrategiaDoisRobos
from vss.estrategia.goleiro import Goleiro
from vss.geometria import CAMPO, na_area, para_referencia_do_time
from vss.modelos import EstadoBola, EstadoJogo, EstadoMundo, EstadoRobo, FaseJogo

PASTA_CONFIG = Path(__file__).resolve().parents[1] / "config"


@pytest.fixture
def configuracao():
    return carregar(PASTA_CONFIG)


def test_goleiro_prevê_y_e_respeita_largura_do_gol(configuracao):
    _, robos = configuracao
    goleiro = Goleiro(robos[1])
    estado = EstadoMundo(
        0.0,
        bola=EstadoBola(20.0, 10.0, vy=40.0, visivel=True),
        aliados={}, adversarios=[], estado_jogo=EstadoJogo(FaseJogo.JOGANDO),
    )
    x, y = goleiro.alvo(estado)
    assert x == pytest.approx(-67.0)
    assert y == pytest.approx(16.25)


def test_atacante_na_frente_da_bola_contorna_ate_ficar_atras(configuracao):
    """Seguir os alvos leva para trás da bola, sem tocar nela e sem parar no meio."""
    _, robos = configuracao
    atacante = Atacante(robos[3])
    bola = EstadoBola(10.0, 4.0, visivel=True)
    estado = EstadoMundo(0.0, bola, {}, [], EstadoJogo(FaseJogo.JOGANDO))
    x, y = 25.0, 4.0
    for _ in range(200):
        ax, ay = atacante.alvo(estado, EstadoRobo(3, x, y))
        if atacante.condutor.empurrando:
            break
        d = math.hypot(ax - x, ay - y)
        assert d > 1.0, "alvo em cima do robô: ele ficaria parado"
        x, y = x + (ax - x) / d, y + (ay - y) / d
        assert math.hypot(x - bola.x, y - bola.y) > CONTATO
    assert atacante.condutor.empurrando and x < bola.x


@pytest.mark.parametrize("atacando_para_direita", [True, False])
def test_atacante_marca_sem_gol_contra_no_simulador(configuracao, atacando_para_direita):
    geral, robos = configuracao
    geral = replace(
        geral,
        atacando_para_direita=atacando_para_direita,
        simulador=replace(geral.simulador, adversarios=()),
    )
    aliados = {
        i: (geral.papeis[i], robos[i].distancia_rodas_cm, velocidade_maxima_roda(robos[i]))
        for i in geral.papeis
    }
    mundo = montar_mundo(geral.simulador, aliados, atacando_para_direita)
    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    estrategia = EstrategiaDoisRobos(geral, robos)

    for _ in range(60 * 8):
        estado = para_referencia_do_time(mundo.estado_real(), atacando_para_direita)
        mundo.aplicar(estrategia.decidir(estado))
        mundo.passo(1 / 60)
        if mundo.placar["nos"] or mundo.placar["eles"]:
            break

    assert mundo.placar == {"nos": 1, "eles": 0}


def test_goleiro_intercepta_chute_reto_no_simulador(configuracao):
    geral, robos = configuracao
    geral = replace(geral, papeis={1: "goleiro"}, simulador=replace(geral.simulador, adversarios=()))
    mundo = montar_mundo(
        geral.simulador,
        {1: ("goleiro", robos[1].distancia_rodas_cm, velocidade_maxima_roda(robos[1]))},
        geral.atacando_para_direita,
    )
    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    mundo.bola = BolaSim(-40.0, 0.0, -70.0, 0.0)
    estrategia = EstrategiaDoisRobos(geral, robos)

    for _ in range(60 * 4):
        mundo.aplicar(estrategia.decidir(mundo.estado_real()))
        mundo.passo(1 / 60)

    assert mundo.placar["eles"] == 0
    assert mundo.bola.x > -CAMPO.meio_x


def test_goleiro_remove_bola_parada_da_propria_area(configuracao):
    geral, robos = configuracao
    geral = replace(geral, papeis={1: "goleiro"}, simulador=replace(geral.simulador, adversarios=()))
    mundo = montar_mundo(
        geral.simulador,
        {1: ("goleiro", robos[1].distancia_rodas_cm, velocidade_maxima_roda(robos[1]))},
        geral.atacando_para_direita,
    )
    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    mundo.bola = BolaSim(-62.0, 0.0)
    estrategia = EstrategiaDoisRobos(geral, robos)

    for _ in range(60 * 10):
        mundo.aplicar(estrategia.decidir(mundo.estado_real()))
        mundo.passo(1 / 60)
        if not na_area((mundo.bola.x, mundo.bola.y), propria=True):
            break

    assert mundo.t <= 10.0
    assert not na_area((mundo.bola.x, mundo.bola.y), propria=True)


def test_estrategia_para_fora_de_jogo_e_se_robo_ou_bola_nao_visivel(configuracao):
    geral, robos = configuracao
    estrategia = EstrategiaDoisRobos(geral, robos)
    mundo = montar_mundo(
        geral.simulador,
        {i: (geral.papeis[i], robos[i].distancia_rodas_cm, velocidade_maxima_roda(robos[i]))
         for i in geral.papeis},
        geral.atacando_para_direita,
    )
    parado = estrategia.decidir(mundo.estado_real())
    assert all(c.v_esq == c.v_dir == 0.0 for c in parado)

    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    estado = mundo.estado_real()
    estado.bola.visivel = False
    comandos = estrategia.decidir(estado)
    atacante = next(c for c in comandos if c.id == 3)
    assert (atacante.v_esq, atacante.v_dir) == (0.0, 0.0)


def test_atacante_nao_persegue_bola_dentro_da_propria_area(configuracao):
    geral, robos = configuracao
    estrategia = EstrategiaDoisRobos(geral, robos)
    mundo = montar_mundo(
        geral.simulador,
        {i: (geral.papeis[i], robos[i].distancia_rodas_cm, velocidade_maxima_roda(robos[i]))
         for i in geral.papeis},
        geral.atacando_para_direita,
    )
    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    mundo.bola.x, mundo.bola.y = -65.0, 0.0
    atacante = next(c for c in estrategia.decidir(mundo.estado_real()) if c.id == 3)
    assert (atacante.v_esq, atacante.v_dir) == (0.0, 0.0)


# --- o jogo não pode travar (visão com ruído e atraso, adversários ligados) ------


def _jogar(configuracao, segundos, direita=True, semente=0, bola=None, atacante=None, parar_no_gol=False):
    """Mesma ordem do main.py, sem janela. Devolve mundo, estratégia e o maior tempo
    seguido com a bola parada. ``bola`` e ``atacante`` no referencial do time."""
    geral, robos = configuracao
    geral = replace(geral, atacando_para_direita=direita, simulador=replace(geral.simulador, semente=semente))
    sessao = SessaoSimulador(geral, robos)
    mundo, estrategia = sessao.mundo, EstrategiaDoisRobos(geral, robos)
    mundo.estado_jogo = EstadoJogo(FaseJogo.JOGANDO)
    s = 1 if direita else -1
    if bola:
        mundo.bola = BolaSim(s * bola[0], s * bola[1])
    if atacante:
        r = mundo.robo(3)
        r.x, r.y, r.theta = s * atacante[0], s * atacante[1], 0.0 if direita else math.pi
    ref, maior = (0.0, mundo.bola.x, mundo.bola.y), 0.0
    for _ in range(round(segundos * 60)):
        mundo.passo(1 / 60)
        estado = para_referencia_do_time(sessao._visao_simulada(), direita)
        sessao.aplicar(estrategia.decidir(estado))
        b = mundo.bola
        if mundo.pausa_ate or math.hypot(b.x - ref[1], b.y - ref[2]) > 1.5:
            ref = (mundo.t, b.x, b.y)
        maior = max(maior, mundo.t - ref[0])
        if parar_no_gol and sum(mundo.placar.values()):
            break
    return mundo, estrategia, maior


def test_robo_parado_na_frente_da_bola_volta_a_jogar(configuracao):
    """Estado em que o atacante da primeira versão ficava parado para sempre."""
    _, _, parada = _jogar(configuracao, 12, bola=(10.0, 51.6), atacante=(17.4, 36.0))
    assert parada < 8.0


@pytest.mark.parametrize("direita", [True, False])
def test_partida_com_ruido_e_adversarios_nao_trava(configuracao, direita):
    mundo, _, parada = _jogar(configuracao, 40, direita=direita, semente=1)
    assert parada < 12.0
    assert mundo.placar["nos"] >= 1 and mundo.placar["eles"] == 0


@pytest.mark.parametrize("bola", [(-66.0, 38.0), (58.0, 62.5), (-72.0, 10.0), (-62.0, 28.0), (-58.0, -20.0)])
def test_bola_parada_em_lugar_dificil_e_jogada_sem_gol_contra(configuracao, bola):
    mundo, _, parada = _jogar(configuracao, 14, bola=bola, parar_no_gol=True)
    assert parada < 10.0
    assert mundo.placar["eles"] == 0


def test_goleiro_tira_bola_da_area_em_10_s_com_ruido(configuracao):
    for bola in [(-62.0, 0.0), (-62.0, 28.0), (-72.0, -30.0)]:
        mundo, _, _ = _jogar(configuracao, 10, bola=bola, parar_no_gol=True)
        assert mundo.placar["eles"] == 0 and not na_area((mundo.bola.x, mundo.bola.y), propria=True), bola


def test_empurrao_nunca_ameaca_o_proprio_gol():
    assert ameaca_o_proprio_gol((-40.0, 10.0), -1.0, 0.0)
    assert ameaca_o_proprio_gol((-72.0, 50.0), 0.1, -0.99)  # pela parede de fundo
    assert not ameaca_o_proprio_gol((-40.0, 10.0), 1.0, 0.0)
    assert not ameaca_o_proprio_gol((-72.0, 50.0), 0.1, 0.99)
