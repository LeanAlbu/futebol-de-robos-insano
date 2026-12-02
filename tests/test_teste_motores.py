"""Testes puros das sequências de bancada; nenhuma porta é aberta."""

import pytest

from ferramentas.teste_motores import montar_sequencias


def test_monta_frente_re_giro_e_curva():
    etapas = montar_sequencias(3, 0.4)

    assert [etapa.nome for etapa in etapas] == ["frente", "ré", "giro no lugar", "curva"]
    assert [(etapa.comando.v_esq, etapa.comando.v_dir) for etapa in etapas] == [
        (0.4, 0.4),
        (-0.4, -0.4),
        (-0.4, 0.4),
        (0.2, 0.4),
    ]
    assert all(etapa.comando.id == 3 for etapa in etapas)


@pytest.mark.parametrize("velocidade", [0, -0.1, 1.01, float("nan"), float("inf")])
def test_rejeita_velocidade_invalida(velocidade):
    with pytest.raises(ValueError, match="velocidade"):
        montar_sequencias(1, velocidade)


@pytest.mark.parametrize("id_robo", [-1, 256, 1.5])
def test_rejeita_id_invalido(id_robo):
    with pytest.raises(ValueError, match="id_robo"):
        montar_sequencias(id_robo, 0.3)
