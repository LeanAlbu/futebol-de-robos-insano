from dataclasses import replace

from conftest import CORES_DE, calibracao_com_cores, desenhar_disco, desenhar_robo, quadro_vazio

import main
from vss.configuracao import carregar
from vss.fontes import camera
from vss.fontes.camera import FonteCamera
from vss.modelos import FaseJogo
from vss.visao.captura import ErroCamera
from test_main import PASTA_CONFIG

import pytest


def test_meet_para_com_perda_da_bola_e_precisa_rearmar_depois_de_congelar(monkeypatch):
    geral, robos = carregar(PASTA_CONFIG)
    geral = replace(geral, papeis={3: "atacante"}, visao=replace(geral.visao, mostrar_overlay=False))
    robos = {3: replace(robos[3], etiqueta=CORES_DE[3])}
    calib = calibracao_com_cores()
    fonte = FonteCamera(geral, robos, meet=True, jogo_ao_vivo=True)
    fonte._preparar_visao(calib, *calib.resolucao)
    robo = desenhar_robo(quadro_vazio(), calib, -20, 15, 0, 3)
    jogo = desenhar_disco(robo.copy(), calib, (0, 0))
    novo = desenhar_disco(robo.copy(), calib, (5, 0))
    sequencia = iter([
        (1, 1.00, jogo),
        (2, 1.03, jogo),
        (3, 1.06, robo),
        (4, 1.09, jogo),
        (5, 1.36, jogo),
        (6, 1.39, novo),
        (7, 1.42, novo),
    ])

    class CapturaFalsa:
        fps = 30
        erro = None

        def proximo(self, n, timeout):
            self.quadro = next(sequencia, None)
            return self.quadro

    fonte.captura = CapturaFalsa()
    monkeypatch.setattr(camera.time, "perf_counter", lambda: fonte.captura.quadro[1])
    estrategia = main.EstrategiaDoisRobos(geral, robos)
    for tecla, jogando in [
        (-1, False), (ord("j"), True), (-1, False), (-1, True),
        (-1, False), (-1, False), (ord("j"), True),
    ]:
        fonte.ultima_tecla = tecla
        estado = fonte.ler()
        assert (estado.estado_jogo.fase is FaseJogo.JOGANDO) is jogando
        comando, = main.decidir(estado, geral, estrategia)
        assert bool(comando.v_esq or comando.v_dir) is jogando
    with pytest.raises(ErroCamera, match="sem quadros"):
        fonte.ler()


def test_serial_com_meet_usa_base_configurada_sem_abri_la():
    geral, robos = carregar(PASTA_CONFIG)
    geral = replace(geral, serial=replace(geral.serial, porta="COM3"), papeis={3: "atacante"})
    robos[3] = replace(robos[3], etiqueta=CORES_DE[3])
    args = main.criar_parser().parse_args(["--fonte", "meet", "--atuador", "serial"])
    fonte, atuador = main.criar_fonte_e_atuador(args, geral, robos)
    assert fonte.meet and fonte.jogo_ao_vivo
    assert atuador.porta == "COM3"
