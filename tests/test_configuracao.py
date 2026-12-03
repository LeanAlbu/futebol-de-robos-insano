from pathlib import Path

import pytest

from vss.configuracao import ErroConfiguracao, carregar, carregar_geral, carregar_robos
from vss.modelos import CorTime

PASTA_CONFIG = Path(__file__).resolve().parent.parent / "config"


def test_carrega_os_arquivos_do_repositorio():
    geral, robos = carregar(PASTA_CONFIG)
    assert geral.cor in (CorTime.AZUL, CorTime.AMARELO)
    assert isinstance(geral.atacando_para_direita, bool)
    assert set(geral.papeis) <= set(robos)
    assert geral.serial.baud == 115200


def test_robos_do_repositorio_batem_com_o_hardware():
    robos = carregar_robos(PASTA_CONFIG / "robos.yaml")
    assert set(robos) == {1, 2, 3, 4}
    assert robos[1].rpm == robos[2].rpm == 500
    assert robos[3].rpm == robos[4].rpm == 1000
    assert robos[1].limite_pwm == 0.80
    assert robos[3].limite_pwm == 0.50


def test_padrao_vale_para_todos_e_nulls_sao_aceitos():
    robos = carregar_robos(PASTA_CONFIG / "robos.yaml")
    for r in robos.values():
        assert r.distancia_rodas_cm == 6.4  # medido em 02/12/2026
        assert r.etiqueta == (None, None)  # TODO das cores de ID
    assert robos[1].zona_morta is None


def _escrever(tmp_path: Path, nome: str, texto: str) -> Path:
    caminho = tmp_path / nome
    caminho.write_text(texto, encoding="utf-8")
    return caminho


GERAL_OK = """
time:
  cor: {cor}
  atacando_para_direita: false
  papeis: {{1: goleiro}}
loop: {{fps_alvo: 30}}
camera: {{indice: 0, backend: dshow, largura: 640, altura: 480, fps: 30, altura_montagem_cm: null}}
serial: {{porta: null, baud: 115200}}
"""


def test_cor_amarela_e_lado_esquerdo(tmp_path):
    geral = carregar_geral(_escrever(tmp_path, "geral.yaml", GERAL_OK.format(cor="amarelo")))
    assert geral.cor is CorTime.AMARELO
    assert geral.atacando_para_direita is False
    assert geral.fps_alvo == 30


def test_visao_tem_padrao_e_calibracao_fica_na_pasta_config(tmp_path):
    geral = carregar_geral(_escrever(tmp_path, "geral.yaml", GERAL_OK.format(cor="azul")))
    assert geral.visao.corrigir_paralaxe is False
    assert geral.visao.mostrar_overlay is True
    assert geral.caminho_calibracao == tmp_path / "calibracao.json"
    assert geral.camera.fourcc == "MJPG" and geral.camera.exposicao is None


def test_cor_invalida_da_erro_claro(tmp_path):
    caminho = _escrever(tmp_path, "geral.yaml", GERAL_OK.format(cor="laranja"))
    with pytest.raises(ErroConfiguracao, match="azul"):
        carregar_geral(caminho)


def test_chave_desconhecida_da_erro(tmp_path):
    caminho = _escrever(
        tmp_path,
        "robos.yaml",
        "padrao: {diametro_roda_cm: 3.4, distancia_rodas_cm: 7.0}\n"
        "robos:\n  1: {rpm: 500, limite_pwm: 0.8, limte_pwm: 0.5}\n",
    )
    with pytest.raises(ErroConfiguracao, match="limte_pwm"):
        carregar_robos(caminho)


def test_limite_pwm_fora_do_intervalo_da_erro(tmp_path):
    caminho = _escrever(
        tmp_path,
        "robos.yaml",
        "padrao: {diametro_roda_cm: 3.4, distancia_rodas_cm: 7.0}\n"
        "robos:\n  1: {rpm: 500, limite_pwm: 80}\n",
    )
    with pytest.raises(ErroConfiguracao, match="limite_pwm"):
        carregar_robos(caminho)


def test_papel_de_robo_sem_cadastro_da_erro(tmp_path):
    _escrever(tmp_path, "geral.yaml", GERAL_OK.format(cor="azul").replace("1: goleiro", "7: goleiro"))
    _escrever(
        tmp_path,
        "robos.yaml",
        "padrao: {diametro_roda_cm: 3.4, distancia_rodas_cm: 7.0}\n"
        "robos:\n  1: {rpm: 500, limite_pwm: 0.8}\n",
    )
    with pytest.raises(ErroConfiguracao, match=r"\[7\]"):
        carregar(tmp_path)
