"""Sessão do simulador sem janela (driver de vídeo dummy do SDL)."""

from dataclasses import replace
from pathlib import Path

import pygame
import pytest

from simulador.sessao import SessaoSimulador
from vss.configuracao import carregar
from vss.modelos import ComandoRoda

PASTA_CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture
def config(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    return carregar(PASTA_CONFIG)


def _sessao(config, **sim):
    geral, robos = config
    geral = replace(geral, simulador=replace(geral.simulador, **sim))
    s = SessaoSimulador(geral, robos)
    s.abrir()
    return s


def test_aliados_dos_papeis_e_adversarios_da_config(config):
    s = _sessao(config)
    try:
        estado = s.passo()
        assert set(estado.aliados) == set(config[0].papeis)
        assert len(estado.adversarios) == len(config[0].simulador.adversarios)
        assert estado.bola.visivel
    finally:
        s.fechar()


def test_clique_vira_ponto_em_cm(config):
    s = _sessao(config)
    try:
        u, v = s.desenhista.px((30.0, -20.0))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(u, v), button=1))
        s.passo()
        (x, y), = s.pegar_cliques()
        assert (x, y) == pytest.approx((30.0, -20.0), abs=0.3)
        assert s.pegar_cliques() == []
    finally:
        s.fechar()


def test_visao_simulada_tem_atraso(config):
    s = _sessao(config, ruido_posicao_cm=0.0, ruido_angulo_graus=0.0, atraso_quadros=3)
    try:
        id_robo = min(config[0].papeis)
        vistos, reais = [], []
        for _ in range(12):
            s.aplicar([ComandoRoda(id_robo, 1.0, 1.0)])
            vistos.append(s.passo().aliados[id_robo].x)
            reais.append(s.mundo.robo(id_robo).x)
        assert vistos[-1] == pytest.approx(reais[-4])  # 3 quadros atrás
    finally:
        s.fechar()


def test_visao_simulada_tem_ruido(config):
    s = _sessao(config, ruido_posicao_cm=0.5, atraso_quadros=0)
    try:
        estado = s.passo()
        assert estado.bola.x != s.mundo.bola.x
    finally:
        s.fechar()


def test_esc_fecha(config):
    s = _sessao(config)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert s.passo() is None
    s.fechar()


def test_teclas_j_e_p_trocam_apenas_estado_do_jogo(config):
    s = _sessao(config)
    try:
        posicoes = {r.id: (r.x, r.y, r.theta) for r in s.mundo.robos}
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_j))
        estado = s.passo()
        assert estado.estado_jogo.fase.name == "JOGANDO"
        assert {r.id: (r.x, r.y, r.theta) for r in s.mundo.robos} == posicoes

        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
        estado = s.passo()
        assert estado.estado_jogo.fase.name == "PARADO"
        assert {r.id: (r.x, r.y, r.theta) for r in s.mundo.robos} == posicoes
    finally:
        s.fechar()
