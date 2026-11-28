import json

import numpy as np
import pytest
from conftest import ALTURA, CANTOS_CM, CANTOS_PX, FAIXA_LARANJA, LARGURA, calibracao_sintetica

from vss.visao.calibracao import (
    PONTOS_REFERENCIA,
    Calibracao,
    ErroCalibracao,
    FaixaHSV,
    calcular_homografia,
    poligono_campo_cm,
)


def test_homografia_de_4_pontos_e_exata(calib):
    assert calib.px_para_cm(CANTOS_PX) == pytest.approx(np.array(CANTOS_CM), abs=1e-3)
    assert calib.cm_para_px(CANTOS_CM) == pytest.approx(np.array(CANTOS_PX), abs=1e-3)


def test_ida_e_volta_px_cm(calib):
    rng = np.random.default_rng(0)
    pontos = rng.uniform([-80, -65], [80, 65], size=(50, 2))
    assert calib.px_para_cm(calib.cm_para_px(pontos)) == pytest.approx(pontos, abs=1e-6)


def test_lista_vazia(calib):
    assert calib.px_para_cm([]).shape == (0, 2)


def test_mais_pontos_com_ruido_de_clique():
    verdade = calibracao_sintetica()
    cm = [p for _, p in PONTOS_REFERENCIA]
    rng = np.random.default_rng(1)
    px = verdade.cm_para_px(cm) + rng.uniform(-0.5, 0.5, size=(len(cm), 2))  # meio pixel de erro no clique
    calib = Calibracao.dos_pontos((LARGURA, ALTURA), [tuple(p) for p in px], cm)
    assert calib.erros_reprojecao_cm().mean() < 0.15
    centro = calib.px_para_cm(verdade.cm_para_px([(0.0, 0.0)]))[0]
    assert np.hypot(*centro) < 0.2


def test_poucos_pontos_ou_alinhados_dao_erro():
    with pytest.raises(ValueError, match="4 pontos"):
        calcular_homografia(CANTOS_PX[:3], CANTOS_CM[:3])
    alinhados_px = [(0, 0), (10, 10), (20, 20), (30, 30), (40, 40)]
    alinhados_cm = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)]
    with pytest.raises(ValueError):
        calcular_homografia(alinhados_px, alinhados_cm)


def test_pontos_de_referencia_ficam_nas_paredes():
    assert len(PONTOS_REFERENCIA) == 10
    for _, (x, y) in PONTOS_REFERENCIA:
        assert abs(y) == 65 or abs(x) == 75
    assert (-68.0, 65.0) in [p for _, p in PONTOS_REFERENCIA]  # ponta do triângulo de 7 cm


def test_salvar_e_carregar(tmp_path, calib):
    calib.faixas["azul"] = FaixaHSV(100, 125, 90, 255, 60, 255)
    caminho = tmp_path / "calibracao.json"
    calib.salvar(caminho)
    lida = Calibracao.carregar(caminho)
    assert lida.resolucao == (LARGURA, ALTURA)
    assert lida.homografia == pytest.approx(calib.homografia)
    assert lida.faixas == {"laranja": FAIXA_LARANJA, "azul": calib.faixas["azul"]}
    assert len(lida.pontos_px) == 4
    assert json.loads(caminho.read_text(encoding="utf-8"))["erros_reprojecao_cm"] == [0.0] * 4


def test_carregar_inexistente_ou_corrompido(tmp_path):
    with pytest.raises(ErroCalibracao, match="vss.visao.calibrar"):
        Calibracao.carregar(tmp_path / "nao_existe.json")
    ruim = tmp_path / "ruim.json"
    ruim.write_text('{"resolucao": [10, 10]}', encoding="utf-8")
    with pytest.raises(ErroCalibracao, match="inválido"):
        Calibracao.carregar(ruim)


def test_mascara_do_campo_inclui_gols(calib):
    m = calib.mascara_campo()
    assert m.shape == (ALTURA, LARGURA)

    def valor(p):
        u, v = np.round(calib.cm_para_px([p])[0]).astype(int)
        return m[v, u]

    assert valor((0, 0)) == 255
    assert valor((80, 0)) == 255  # dentro do gol
    assert valor((80, 30)) == 0  # ao lado do gol, atrás da parede
    assert m[5, 5] == 0


def test_escala_media(calib):
    # 150 cm viram ~755 px na largura
    assert calib.escala_px_por_cm() == pytest.approx(5.0, abs=0.15)


def test_poligono_do_campo_tem_os_gols():
    xs = [x for x, _ in poligono_campo_cm()]
    assert min(xs) == -85 and max(xs) == 85


def test_resolucao_diferente_da_erro(calib):
    calib.conferir_resolucao(LARGURA, ALTURA)
    with pytest.raises(ErroCalibracao, match="1280x720"):
        calib.conferir_resolucao(640, 480)


def test_faixa_hsv_em_dict():
    f = FaixaHSV(170, 10, 50, 255, 60, 250)
    assert f.circular
    assert FaixaHSV.de_dict(f.para_dict()) == f
