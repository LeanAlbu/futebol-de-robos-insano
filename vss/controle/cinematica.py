"""Cinemática diferencial (CLAUDE.md 6.1) e conversão para comando normalizado.

    v_esq = v - w * L / 2
    v_dir = v + w * L / 2

``L`` é a distância entre as rodas. Ao saturar, os dois lados são escalados
pela mesma razão para preservar a curva.
"""

from __future__ import annotations

from vss.configuracao import ConfigRobo
from vss.geometria import rpm_para_cm_s

# CLAUDE.md seção 2: motor N20 de 6 V numa LiPo 2S de 7,4 V
TENSAO_BATERIA_V = 7.4
TENSAO_NOMINAL_MOTOR_V = 6.0


def vw_para_rodas(v: float, w: float, distancia_rodas_cm: float) -> tuple[float, float]:
    """(v cm/s, w rad/s) -> (v_esq, v_dir) em cm/s."""
    meio = w * distancia_rodas_cm / 2
    return v - meio, v + meio


def rodas_para_vw(v_esq: float, v_dir: float, distancia_rodas_cm: float) -> tuple[float, float]:
    """(v_esq, v_dir) em cm/s -> (v cm/s, w rad/s)."""
    return (v_esq + v_dir) / 2, (v_dir - v_esq) / distancia_rodas_cm


def saturar(v_esq: float, v_dir: float, limite: float) -> tuple[float, float]:
    """Se alguma roda passar de ``limite`` (em módulo), escala as duas pela mesma razão."""
    maior = max(abs(v_esq), abs(v_dir))
    if maior <= limite or maior == 0:
        return v_esq, v_dir
    k = limite / maior
    return v_esq * k, v_dir * k


def normalizar_rodas(v_esq: float, v_dir: float, velocidade_max_roda: float) -> tuple[float, float]:
    """cm/s -> comando em [-1, 1] (1 = limite de PWM do robô), preservando a curva."""
    e, d = saturar(v_esq / velocidade_max_roda, v_dir / velocidade_max_roda, 1.0)
    return max(-1.0, min(1.0, e)), max(-1.0, min(1.0, d))


def velocidade_maxima_roda(robo: ConfigRobo) -> float:
    """Velocidade da roda (cm/s) com comando 1,0.

    Usa o valor medido de ``robos.yaml`` se houver. Senão estima: o comando 1,0
    vale ``limite_pwm`` da bateria de 7,4 V, e o rpm nominal é a 6 V. É uma
    estimativa sem carga; medir no robô real (Fase 5).
    """
    if robo.velocidade_max_roda_cm_s:
        return robo.velocidade_max_roda_cm_s
    rpm_efetivo = robo.rpm * robo.limite_pwm * TENSAO_BATERIA_V / TENSAO_NOMINAL_MOTOR_V
    return rpm_para_cm_s(rpm_efetivo, robo.diametro_roda_cm)
