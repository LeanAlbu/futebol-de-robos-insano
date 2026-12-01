"""Testes de estratégia em cm, incluindo partida fechada no simulador."""

from dataclasses import replace
from pathlib import Path

import pytest

from simulador.fisica import BolaSim, montar_mundo
from vss.configuracao import carregar
from vss.controle.cinematica import velocidade_maxima_roda
from vss.estrategia.atacante import Atacante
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


def test_atacante_usa_o_ponto_atras_da_bola_se_esta_no_lado_do_gol(configuracao):
    _, robos = configuracao
    atacante = Atacante(robos[3])
    bola = EstadoBola(10.0, 4.0, visivel=True)
    estado = EstadoMundo(0.0, bola, {}, [], EstadoJogo(FaseJogo.JOGANDO))
    robo = EstadoRobo(3, 25.0, 4.0)
    alvo = atacante.alvo(estado, robo)
    assert alvo[0] > bola.x  # sai pelo lado e contorna antes de buscar a bola
    assert alvo[1] != bola.y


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
