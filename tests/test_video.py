"""Fim a fim: vídeo sintético gravado em MJPG -> FonteVideo / main.py."""

import shutil
from pathlib import Path

import cv2
import pytest
import yaml
from conftest import ALTURA, LARGURA, calibracao_sintetica, desenhar_disco, quadro_vazio

import main
from vss.configuracao import carregar_geral
from vss.fontes.video import FonteVideo, ler_instantes

RAIZ = Path(__file__).resolve().parent.parent


def _trajetoria(k: int) -> tuple[float, float]:
    return (-40.0 + 0.5 * k, 20.0 - 0.25 * k)


@pytest.fixture
def pasta_config(tmp_path):
    pasta = tmp_path / "config"
    pasta.mkdir()
    geral = yaml.safe_load((RAIZ / "config" / "geral.yaml").read_text(encoding="utf-8"))
    geral["visao"]["mostrar_overlay"] = False
    (pasta / "geral.yaml").write_text(yaml.safe_dump(geral), encoding="utf-8")
    shutil.copy(RAIZ / "config" / "robos.yaml", pasta / "robos.yaml")
    calibracao_sintetica().salvar(pasta / "calibracao.json")
    return pasta


@pytest.fixture
def video(tmp_path):
    caminho = tmp_path / "campo.avi"
    calib = calibracao_sintetica()
    gravador = cv2.VideoWriter(str(caminho), cv2.VideoWriter_fourcc(*"MJPG"), 60, (LARGURA, ALTURA))
    assert gravador.isOpened()
    for k in range(40):
        gravador.write(desenhar_disco(quadro_vazio(), calib, _trajetoria(k)))
    gravador.release()
    return caminho


def test_fonte_video_acha_a_bola_mesmo_com_compressao(pasta_config, video):
    geral = carregar_geral(pasta_config / "geral.yaml")
    estados = []
    with FonteVideo(geral, video, tempo_real=False) as fonte:
        while (e := fonte.ler()) is not None:
            estados.append(e)
    assert len(estados) == 40
    assert all(e.bola.visivel for e in estados)
    x, y = _trajetoria(39)
    assert (estados[-1].bola.x, estados[-1].bola.y) == pytest.approx((x, y), abs=0.4)
    assert estados[-1].bola.vx == pytest.approx(30, abs=5)  # 0,5 cm por quadro a 60 fps
    assert estados[1].t == pytest.approx(1 / 60)


def test_instantes_do_csv_da_gravacao(pasta_config, video):
    video.with_suffix(".csv").write_text("quadro,t_s\n0,0.0\n1,0.02\n", encoding="utf-8")
    assert ler_instantes(video) == [0.0, 0.02]
    geral = carregar_geral(pasta_config / "geral.yaml")
    with FonteVideo(geral, video, tempo_real=False) as fonte:
        fonte.ler()
        assert fonte.ler().t == 0.02


def test_main_com_video(pasta_config, video):
    argv = ["--fonte", "video", "--video", str(video), "--atuador", "nenhum", "--config", str(pasta_config), "--rapido"]
    assert main.main(argv) == 0


def test_main_camera_sem_calibracao_avisa_antes_de_abrir_a_camera(pasta_config, capsys):
    (pasta_config / "calibracao.json").unlink()
    assert main.main(["--fonte", "camera", "--atuador", "nenhum", "--config", str(pasta_config)]) == 2
    assert "vss.visao.calibrar" in capsys.readouterr().err


def test_main_video_inexistente(pasta_config, tmp_path, capsys):
    argv = ["--fonte", "video", "--video", str(tmp_path / "nada.avi"), "--atuador", "nenhum", "--config", str(pasta_config)]
    assert main.main(argv) == 2
    assert "não abriu o vídeo" in capsys.readouterr().err
