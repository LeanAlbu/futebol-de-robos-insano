"""O simulador manual antigo continua importável depois de ir para simulador/."""

import importlib

import pytest


@pytest.mark.parametrize("modulo", ["config", "campo", "bola", "robo", "colisoes", "game", "sessao"])
def test_modulo_importa(modulo):
    importlib.import_module(f"simulador.{modulo}")


def test_game_tem_main():
    from simulador import game

    assert callable(game.main)
