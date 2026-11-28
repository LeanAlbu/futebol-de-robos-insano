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
    assert set(r.tempos_ms) == {"robos", "bola", "rastreamento"}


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
    for modo in ("bola", "time", "ids", "adversario"):
        janela.modo = modo
        assert janela.desenhar(quadro, r, []).shape == quadro.shape
    janela.fechar()  # sem janela criada, não faz nada


def test_arcos_das_areas_nas_posicoes_oficiais():
    linhas = linhas_campo_cm()
    arcos = [linhas[4], linhas[6]]  # contorno, central, círculo, área esq., arco esq., área dir., arco dir.
    pontas = sorted((round(x, 6), round(y, 6)) for arco in arcos for x, y in (arco[0], arco[-1]))
    assert pontas == [(-60, -10), (-60, 10), (60, -10), (60, 10)]
    meio = sorted(round(arco[6][0], 6) for arco in arcos)
    assert meio == [-55, 55]  # 5 cm para fora da linha da área


# --- robôs no processador --------------------------------------------------------

import math

from conftest import CORES_DE, calibracao_com_cores, desenhar_lateral_laranja, desenhar_robo

from vss.configuracao import ConfigRobo
from vss.geometria import diferenca_angular, distancia
from vss.modelos import CorTime


def _config_robos(etiquetas=True, altura=None):
    return {
        i: ConfigRobo(i, 500 if i < 3 else 1000, 0.8, 3.4, 7.0,
                      etiqueta=CORES_DE[i] if etiquetas else (None, None), altura_etiqueta_cm=altura)
        for i in (1, 2, 3, 4)
    }


def _proc(calib=None, **kw):
    return ProcessadorVisao(calib or calibracao_com_cores(), robos=_config_robos(), cor_time=CorTime.AZUL, **kw)


def test_aliados_e_adversario_no_estado(calib):
    calib = calibracao_com_cores()
    proc = _proc(calib)
    q = quadro_vazio()
    desenhar_robo(q, calib, -40.0, 10.0, 30, 1)
    desenhar_robo(q, calib, 25.0, -20.0, -100, 3)
    desenhar_robo(q, calib, 50.0, 40.0, 0, 2, cor_time="amarelo")
    for k in range(5):
        r = proc.processar(q, k / 60)
    assert proc.motivo_sem_robos is None
    assert set(r.aliados) == {1, 3}
    assert distancia((r.aliados[1].x, r.aliados[1].y), (-40.0, 10.0)) < 0.3
    assert abs(math.degrees(diferenca_angular(r.aliados[3].theta, math.radians(-100)))) < 1.5
    assert [e.visivel for e in r.adversarios] == [True]


def test_bola_encostada_na_frente_do_robo_continua_bola():
    calib = calibracao_com_cores()
    q = desenhar_robo(quadro_vazio(), calib, 0.0, 0.0, 0, 3)
    desenhar_disco(q, calib, (3.75 + 2.2, 0.0))  # encostada na face da frente
    r = _proc(calib).processar(q, 0.0)
    assert r.bola.visivel and r.bola.x == pytest.approx(5.95, abs=0.3)


def test_mancha_laranja_redonda_na_pegada_do_robo_nao_e_bola():
    calib = calibracao_com_cores()
    q = desenhar_robo(quadro_vazio(), calib, 0.0, 0.0, 0, 3)
    desenhar_disco(q, calib, (0.0, 4.5))  # chassi laranja visto de lado parecendo redondo
    assert _proc(calib).processar(q, 0.0).bola.visivel is False
    # sem a visão dos robôs a mesma mancha viraria bola: é o filtro da pegada que resolve
    assert ProcessadorVisao(calib).processar(q, 0.0).bola.visivel is True


@pytest.mark.parametrize(("x", "y", "theta"), [(-70.0, 60.0, 0), (70.0, -60.0, 180), (0.0, 61.0, 90)])
def test_robo_na_borda_com_lateral_laranja_nao_gera_bola(x, y, theta):
    calib = calibracao_com_cores()
    q = desenhar_robo(quadro_vazio(), calib, x, y, theta, 1)
    desenhar_lateral_laranja(q, calib, x, y, theta)
    r = _proc(calib).processar(q, 0.0)
    assert r.candidatos == [] and r.bola.visivel is False
    assert 1 in r.aliados


def test_robos_desligados_explicam_o_motivo():
    calib = calibracao_com_cores()
    sem_etiquetas = ProcessadorVisao(calib, robos=_config_robos(etiquetas=False), cor_time=CorTime.AZUL)
    assert sem_etiquetas.detector_robos is None and "etiquetas" in sem_etiquetas.motivo_sem_robos
    del calib.faixas["rosa"]
    sem_rosa = ProcessadorVisao(calib, robos=_config_robos(), cor_time=CorTime.AZUL)
    assert "rosa" in sem_rosa.motivo_sem_robos
    assert "sem configuração" in ProcessadorVisao(calib).motivo_sem_robos


def test_etiquetas_repetidas_dao_erro():
    robos = _config_robos()
    robos[2] = ConfigRobo(2, 500, 0.8, 3.4, 7.0, etiqueta=("verde", "verde"))
    with pytest.raises(ErroCalibracao, match="mesma etiqueta"):
        ProcessadorVisao(calibracao_com_cores(), robos=robos, cor_time=CorTime.AZUL)


def test_paralaxe_nos_robos():
    calib = calibracao_com_cores()
    proc = ProcessadorVisao(calib, True, 200.0, robos=_config_robos(altura=6.0), cor_time=CorTime.AZUL)
    cx, cy = calib.ponto_abaixo_da_camera_cm()
    r = proc.processar(desenhar_robo(quadro_vazio(), calib, 60.0, 0.0, 0, 3), 0.0)
    k = (200 - 6.0) / 200
    assert r.aliados[3].x == pytest.approx(cx + (60 - cx) * k, abs=0.3)


def test_cabe_no_orcamento_com_robos():
    calib = calibracao_com_cores()
    q = quadro_vazio()
    for i, (x, y) in enumerate([(-40.0, 10.0), (25.0, -20.0), (0.0, 40.0)], start=1):
        desenhar_robo(q, calib, x, y, 20 * i, i)
    desenhar_disco(q, calib, (10.0, 10.0))
    proc = _proc(calib)
    proc.processar(q, 0.0)
    inicio = time.perf_counter()
    for k in range(30):
        proc.processar(q, k / 60)
    assert (time.perf_counter() - inicio) / 30 < 0.012
