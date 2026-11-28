"""Teste do controle "ir até o ponto" no simulador (aceite da Fase 1).

    python -m ferramentas.teste_controle [--robo 3]

Ferramenta de bancada, fora do jogo (o main.py não tem controle por clique).
Clique no campo: o robô vai até o ponto sozinho, de frente ou de ré, lendo a
"visão simulada" (com ruído e atraso de geral.yaml). r recomeça, Esc sai.

A cada chegada mede, com a posição real do simulador: tempo até ficar a menos
de 2 cm, erro final e, no 1 s seguinte, o maior afastamento e quantas vezes o
giro trocou de sentido. Oscilação = afastamento > 3 cm ou mais de 2 trocas.
"""

from __future__ import annotations

import argparse
import logging
import math
import os
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from simulador.sessao import SessaoSimulador
from vss.atuadores.simulador import AtuadorSimulador
from vss.configuracao import carregar
from vss.controle.ir_para_pose import IrParaPose
from vss.fontes.simulador import FonteSimulador
from vss.modelos import ComandoRoda

RAIZ = Path(__file__).resolve().parents[1]
RAIO_CHEGADA_CM = 2.0
JANELA_OSCILACAO_S = 1.0


class Medicao:
    """Métricas de uma ida até o alvo."""

    def __init__(self, t0: float, alvo: tuple[float, float], distancia_inicial: float) -> None:
        self.t0, self.alvo, self.distancia_inicial = t0, alvo, distancia_inicial
        self.t_chegada: float | None = None
        self.maior_afastamento = 0.0
        self.trocas_giro = 0
        self._ultimo_giro = 0.0
        self.terminou = False

    def registrar(self, t: float, distancia: float, giro: float) -> str | None:
        """Atualiza com a posição real; devolve o resumo quando a medição termina."""
        if self.terminou:
            return None
        if self.t_chegada is None:
            if distancia < RAIO_CHEGADA_CM:
                self.t_chegada = t
            return None
        self.maior_afastamento = max(self.maior_afastamento, distancia)
        if abs(giro) > 0.02:
            if abs(self._ultimo_giro) > 0.02 and (giro > 0) != (self._ultimo_giro > 0):
                self.trocas_giro += 1
            self._ultimo_giro = giro
        if t - self.t_chegada >= JANELA_OSCILACAO_S:
            self.terminou = True
            oscilou = self.maior_afastamento > 3.0 or self.trocas_giro > 2
            return (
                f"{self.distancia_inicial:5.1f} cm em {self.t_chegada - self.t0:4.2f} s | erro final {distancia:4.2f} cm | "
                f"maior afastamento {self.maior_afastamento:4.2f} cm | trocas do giro {self.trocas_giro} | "
                f"{'OSCILOU' if oscilou else 'sem oscilar'}"
            )
        return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, default=RAIZ / "config")
    p.add_argument("--robo", type=int, help="id do robô (padrão: o primeiro de time.papeis)")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    geral, robos = carregar(args.config)
    id_robo = args.robo if args.robo is not None else min(geral.papeis)
    if id_robo not in geral.papeis or id_robo not in robos:
        print(f"O robô {id_robo} precisa estar em time.papeis (geral.yaml) e em robos.yaml")
        return 2
    sessao = SessaoSimulador(geral, robos, fps=geral.fps_alvo)
    controle = IrParaPose.para_robo(robos[id_robo])
    alvo = None
    medicao: Medicao | None = None
    resultados: list[str] = []

    with FonteSimulador(sessao) as fonte, AtuadorSimulador(sessao) as atuador:
        while (estado := fonte.ler()) is not None:
            if pygame.K_r in sessao.pegar_teclas():
                sessao.reiniciar()
                alvo, medicao = None, None
                continue
            real = sessao.mundo.robo(id_robo)
            for clique in sessao.pegar_cliques():
                alvo = clique
                controle.reiniciar()
                medicao = Medicao(estado.t, alvo, math.hypot(real.x - alvo[0], real.y - alvo[1]))
            medido = estado.aliados.get(id_robo)
            if alvo is None or medido is None:
                comando = ComandoRoda.parado(id_robo)
            else:
                comando = ComandoRoda(id_robo, *controle.comando(medido, alvo))
            atuador.enviar([comando])

            sessao.trilha.append((real.x, real.y))
            sessao.marcadores = [(alvo, (0, 230, 120))] if alvo else []
            if medicao is not None and alvo is not None:
                resumo = medicao.registrar(sessao.mundo.t, math.hypot(real.x - alvo[0], real.y - alvo[1]), real.w)
                if resumo:
                    resultados.append(resumo)
                    print(resumo)
            sessao.textos_extra = [
                f"Robo {id_robo}: clique no campo para mandar ate o ponto | r recomeca",
                resultados[-1] if resultados else "",
            ]

    if resultados:
        oscilacoes = sum("OSCILOU" in r for r in resultados)
        print(f"\n{len(resultados)} chegadas, {oscilacoes} com oscilação. Aceite: {'OK' if oscilacoes == 0 else 'NAO'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
