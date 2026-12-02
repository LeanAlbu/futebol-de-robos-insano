"""Testes de montagem do protocolo serial, sem abrir uma porta real."""

import pytest

from vss.atuadores.serial_base import AtuadorSerial, montar_pacote
from vss.modelos import ComandoRoda


def test_montar_pacote_codifica_cabecalho_comandos_e_checksum():
    pacote = montar_pacote(
        [ComandoRoda(1, 1.0, -1.0), ComandoRoda(3, 0.254, -0.254)],
        sequencia=7,
    )

    # Header AA 55; seq 07; n 02; [id, left int8, right int8] × 2; XOR.
    sem_checksum = bytes((0xAA, 0x55, 7, 2, 1, 100, 156, 3, 25, 231))
    checksum = 0
    for byte in sem_checksum[2:]:
        checksum ^= byte
    assert pacote == sem_checksum + bytes((checksum,))


def test_montar_pacote_vazio_tem_checksum_da_sequencia_e_contagem():
    assert montar_pacote([], 0xA5) == bytes((0xAA, 0x55, 0xA5, 0, 0xA5))


@pytest.mark.parametrize("sequencia", [-1, 256, 1.5])
def test_montar_pacote_rejeita_sequencia_fora_de_um_byte(sequencia):
    with pytest.raises(ValueError, match="sequencia"):
        montar_pacote([], sequencia)


def test_montar_pacote_rejeita_ids_repetidos_e_invalidos():
    with pytest.raises(ValueError, match="repetido"):
        montar_pacote([ComandoRoda(2, 0, 0), ComandoRoda(2, 1, 1)], 0)
    with pytest.raises(ValueError, match="id de robô"):
        montar_pacote([ComandoRoda(256, 0, 0)], 0)


def test_atuador_nao_abre_porta_no_construtor_e_exige_abrir():
    atuador = AtuadorSerial("COM3")
    with pytest.raises(RuntimeError, match="chame abrir"):
        atuador.enviar([ComandoRoda.parado(1)])
