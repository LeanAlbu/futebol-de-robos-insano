"""Sequências fixas de bancada para conferir o sentido dos motores.

Prévia sem porta:
    python -m ferramentas.teste_motores --robo 1 --velocidade 0.3 --duracao 0.5

Execução explícita na base serial:
    python -m ferramentas.teste_motores --robo 1 --velocidade 0.3 --duracao 0.5 \
        --porta COM3 --executar

Este teste não usa visão. Sem ``--executar``, apenas lista os comandos e não
abre a porta serial. Cada movimento é seguido de um comando de parada.
"""

from __future__ import annotations

import argparse
import math
import time
from dataclasses import dataclass

from vss.modelos import ComandoRoda


@dataclass(frozen=True)
class EtapaMotor:
    """Um comando de roda rotulado para a sequência de bancada."""

    nome: str
    comando: ComandoRoda


def montar_sequencias(id_robo: int, velocidade: float) -> list[EtapaMotor]:
    """Monta frente, ré, giro no lugar e curva, sem comunicação serial."""
    if not math.isfinite(velocidade) or not 0 < velocidade <= 1:
        raise ValueError("velocidade deve estar em (0, 1]")
    if not isinstance(id_robo, int) or not 0 <= id_robo <= 0xFF:
        raise ValueError("id_robo deve estar entre 0 e 255")

    return [
        EtapaMotor("frente", ComandoRoda(id_robo, velocidade, velocidade)),
        EtapaMotor("ré", ComandoRoda(id_robo, -velocidade, -velocidade)),
        EtapaMotor("giro no lugar", ComandoRoda(id_robo, -velocidade, velocidade)),
        EtapaMotor("curva", ComandoRoda(id_robo, velocidade / 2, velocidade)),
    ]


def executar_sequencias(porta: str, etapas: list[EtapaMotor], duracao_s: float) -> None:
    """Executa as etapas na serial; sempre tenta parar o robô ao terminar."""
    if not math.isfinite(duracao_s) or duracao_s <= 0:
        raise ValueError("duracao_s deve ser positiva")
    if not etapas:
        return

    from vss.atuadores.serial_base import AtuadorSerial

    id_robo = etapas[0].comando.id
    atuador = AtuadorSerial(porta)
    with atuador:
        try:
            for etapa in etapas:
                print(f"{etapa.nome}: {etapa.comando.v_esq:+.2f}, {etapa.comando.v_dir:+.2f}")
                atuador.enviar([etapa.comando])
                time.sleep(duracao_s)
                atuador.enviar([ComandoRoda.parado(id_robo)])
                time.sleep(0.25)
        finally:
            atuador.enviar([ComandoRoda.parado(id_robo)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--robo", type=int, required=True, help="ID do robô de bancada")
    parser.add_argument("--velocidade", type=float, required=True, help="comando normalizado entre 0 e 1")
    parser.add_argument("--duracao", type=float, required=True, help="duração de cada movimento em segundos")
    parser.add_argument("--porta", help="porta serial da base, por exemplo COM3")
    parser.add_argument("--executar", action="store_true", help="envia os comandos e movimenta o robô")
    args = parser.parse_args(argv)

    try:
        etapas = montar_sequencias(args.robo, args.velocidade)
        if not math.isfinite(args.duracao) or args.duracao <= 0:
            raise ValueError("duracao deve ser positiva")
    except ValueError as erro:
        parser.error(str(erro))

    if not args.executar:
        for etapa in etapas:
            print(f"{etapa.nome}: id={etapa.comando.id}, "
                  f"esquerda={etapa.comando.v_esq:+.2f}, direita={etapa.comando.v_dir:+.2f}, "
                  f"duração={args.duracao:.2f} s")
        print("Prévia apenas. Inclua --porta e --executar para enviar pela serial.")
        return 0
    if not args.porta:
        parser.error("--porta é obrigatório com --executar")

    executar_sequencias(args.porta, etapas, args.duracao)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
