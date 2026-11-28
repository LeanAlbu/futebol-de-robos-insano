import time

import numpy as np
import pytest
from conftest import desenhar_disco, quadro_vazio

from vss.visao.calibracao import ErroCalibracao
from vss.visao.overlay import JanelaVisao, linhas_campo_cm
from vss.visao.processador import ProcessadorVisao


def test_bola_andando_vira_posicao_e_velocidade(calib):
    proc = ProcessadorVisao(calib)
    for k in range(30):
        t = k / 60
        r = proc.processar(desenhar_disco(quadro_vazio(), calib, (-40 + 30 * t, 10.0)), t)
    assert r.bola.visivel
    assert r.bola.x == pytest.approx(-40 + 30 * 29 / 60, abs=0.3)
    assert r.bola.vx == pytest.approx(30, abs=5)
    assert set(r.tempos_ms) == {"deteccao", "rastreamento"}


def test_sem_bola_fica_invisivel(calib):
    assert ProcessadorVisao(calib).processar(quadro_vazio(), 0.0).bola.visivel is False


def test_exige_faixa_laranja_e_resolucao_certa(calib):
    with pytest.raises(ErroCalibracao, match="laranja"):
        ProcessadorVisao(type(calib)(calib.resolucao, calib.homografia))
    with pytest.raises(ErroCalibracao, match="Calibre de novo"):
        ProcessadorVisao(calib).processar(np.zeros((480, 640, 3), np.uint8), 0.0)


def test_paralaxe_aproxima_do_ponto_abaixo_da_camera(calib):
    with pytest.raises(ErroCalibracao, match="altura_montagem_cm"):
        ProcessadorVisao(calib, corrigir_paralaxe=True)
    proc = ProcessadorVisao(calib, corrigir_paralaxe=True, altura_camera_cm=200.0)
    cx, cy = calib.ponto_abaixo_da_camera_cm()
    r = proc.processar(desenhar_disco(quadro_vazio(), calib, (60.0, 0.0)), 0.0)
    k = (200 - 4.27 / 2) / 200
    assert r.bola.x == pytest.approx(cx + (60 - cx) * k, abs=0.2)
    assert r.bola.y == pytest.approx(cy + (0 - cy) * k, abs=0.2)


def test_cabe_no_orcamento_de_60_fps(calib):
    """Detecção + rastreamento bem abaixo de 16,7 ms num quadro 1280x720."""
    proc = ProcessadorVisao(calib)
    quadro = desenhar_disco(quadro_vazio(), calib, (10.0, 10.0))
    proc.processar(quadro, 0.0)
    inicio = time.perf_counter()
    for k in range(30):
        proc.processar(quadro, k / 60)
    assert (time.perf_counter() - inicio) / 30 < 0.012


def test_overlay_desenha_sem_abrir_janela(calib):
    proc = ProcessadorVisao(calib)
    quadro = desenhar_disco(quadro_vazio(), calib, (0.0, 0.0))
    r = proc.processar(quadro, 0.0)
    janela = JanelaVisao(calib, proc.detector.roi)
    img = janela.desenhar(quadro, r, ["teste"])
    assert img.shape == quadro.shape and img.any()
    janela.mostrar_mascara = True
    assert janela.desenhar(quadro, r, []).any()
    janela.fechar()  # sem janela criada, não faz nada


def test_arcos_das_areas_nas_posicoes_oficiais():
    linhas = linhas_campo_cm()
    arcos = [linhas[4], linhas[6]]  # contorno, central, círculo, área esq., arco esq., área dir., arco dir.
    pontas = sorted((round(x, 6), round(y, 6)) for arco in arcos for x, y in (arco[0], arco[-1]))
    assert pontas == [(-60, -10), (-60, 10), (60, -10), (60, 10)]
    meio = sorted(round(arco[6][0], 6) for arco in arcos)
    assert meio == [-55, 55]  # 5 cm para fora da linha da área
