"""Coordena os papéis fixos de goleiro e atacante durante o jogo."""

from __future__ import annotations

from vss.configuracao import ConfigGeral, ConfigRobo
from vss.estrategia.atacante import GOL_ADVERSARIO, Atacante, fora_da_propria_area
from vss.estrategia.conducao import escolher_empurrao
from vss.estrategia.goleiro import Goleiro
from vss.geometria import Ponto, distancia, na_area
from vss.modelos import ComandoRoda, EstadoMundo, FaseJogo


class EstrategiaDoisRobos:
    """Mantém os controladores entre quadros e decide de quem é a bola."""

    NOTA_MINIMA = 0.45  # empurrão do atacante pior que isso, perto da área: bola do goleiro
    SOLTA_CM = 8.0  # bola que o goleiro assumiu só muda de dono depois de andar isso

    def __init__(self, geral: ConfigGeral, robos: dict[int, ConfigRobo]) -> None:
        self.papeis = dict(geral.papeis)
        self.goleiros = {
            i: Goleiro(robos[i]) for i, papel in self.papeis.items()
            if papel == "goleiro" and i in robos
        }
        self.atacantes = {
            i: Atacante(robos[i]) for i, papel in self.papeis.items()
            if papel == "atacante" and i in robos
        }
        self.bola_do_goleiro = False
        self._assumida_em: Ponto = (0.0, 0.0)

    def _atualizar_dono(self, bola: Ponto, tem_goleiro: bool) -> None:
        """A bola é do goleiro na própria área, e em volta dela quando o atacante só
        conseguiria empurrá-la bem entrando na área."""
        if not tem_goleiro:
            self.bola_do_goleiro = False
            return
        if self.bola_do_goleiro and distancia(bola, self._assumida_em) < self.SOLTA_CM:
            return  # sem isso o ruído da visão faz os dois desistirem em turnos
        if na_area(bola, propria=True):
            self.bola_do_goleiro, self._assumida_em = True, bola
            return
        livre = escolher_empurrao(bola, GOL_ADVERSARIO)
        por_fora = escolher_empurrao(bola, GOL_ADVERSARIO, fora_da_propria_area)
        nota_livre = livre.nota if livre else -1.0
        nota_fora = por_fora.nota if por_fora else -1.0
        # longe da área as duas notas são iguais e a bola é sempre do atacante
        self.bola_do_goleiro = nota_fora < self.NOTA_MINIMA and nota_livre - nota_fora > 0.2
        self._assumida_em = bola

    def decidir(self, estado: EstadoMundo) -> list[ComandoRoda]:
        """Devolve um comando por robô configurado; em estados não ativos, para."""
        if estado.estado_jogo.fase is not FaseJogo.JOGANDO:
            return [ComandoRoda.parado(i) for i in sorted(self.papeis)]

        tem_goleiro = any(i in estado.aliados and estado.aliados[i].visivel for i in self.goleiros)
        if estado.bola.visivel:
            self._atualizar_dono((estado.bola.x, estado.bola.y), tem_goleiro)

        comandos = []
        for id_robo, papel in sorted(self.papeis.items()):
            robo = estado.aliados.get(id_robo)
            if robo is None or not robo.visivel:
                comandos.append(ComandoRoda.parado(id_robo))
            elif papel == "goleiro" and id_robo in self.goleiros:
                rodas = self.goleiros[id_robo].comando(estado, robo, self.bola_do_goleiro)
                comandos.append(ComandoRoda(id_robo, *rodas))
            elif papel == "atacante" and id_robo in self.atacantes:
                rodas = self.atacantes[id_robo].comando(estado, robo, self.bola_do_goleiro, tem_goleiro)
                comandos.append(ComandoRoda(id_robo, *rodas))
            else:
                # Zagueiro e papéis ainda não implementados aguardam a Fase 7.
                comandos.append(ComandoRoda.parado(id_robo))
        return comandos
