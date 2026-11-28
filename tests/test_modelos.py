import math

import pytest

from vss.modelos import ComandoRoda, EstadoJogo, FaseJogo


@pytest.mark.parametrize(("e", "d"), [(0.0, 0.0), (1.0, -1.0), (-0.5, 0.25)])
def test_comando_roda_aceita_valores_em_menos_um_a_um(e, d):
    c = ComandoRoda(3, e, d)
    assert (c.v_esq, c.v_dir) == (e, d)


@pytest.mark.parametrize(("e", "d"), [(1.01, 0.0), (0.0, -1.5), (math.nan, 0.0), (0.0, math.inf)])
def test_comando_roda_rejeita_fora_do_intervalo_e_nan(e, d):
    with pytest.raises(ValueError, match="fora de"):
        ComandoRoda(1, e, d)


def test_comando_parado():
    assert ComandoRoda.parado(4) == ComandoRoda(4, 0.0, 0.0)


def test_estado_jogo_comeca_parado():
    assert EstadoJogo().fase is FaseJogo.PARADO
    assert EstadoJogo().bola_parada is None
