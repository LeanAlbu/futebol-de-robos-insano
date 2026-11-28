"""Ponto de entrada do time autônomo.

    python main.py --fonte sim|camera|video --atuador sim|serial|nenhum

Loop: fonte (estado em cm) -> referência do time -> decisão -> atuador.
Regra da competição: nada de controle manual de robô aqui. O operador só
poderá trocar o estado do jogo (Fase 7), nunca mandar movimento.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from vss.atuadores.base import Atuador
from vss.configuracao import ConfigGeral, ErroConfiguracao, carregar
from vss.fontes.base import Fonte
from vss.geometria import para_referencia_do_time
from vss.modelos import ComandoRoda, EstadoMundo, FaseJogo

log = logging.getLogger("vss")

FONTES = ("sim", "camera", "video")
ATUADORES = ("sim", "serial", "nenhum")
NAO_IMPLEMENTADO = {
    ("fonte", "camera"): "Fase 2",
    ("fonte", "video"): "Fase 2",
    ("atuador", "serial"): "Fase 4",
    ("atuador", "nenhum"): "Fase 2",
}
INTERVALO_LOG_S = 2.0


def criar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Time VSSS autônomo (UFT).")
    p.add_argument("--fonte", choices=FONTES, default="sim", help="de onde vem o estado do mundo")
    p.add_argument("--atuador", choices=ATUADORES, default="sim", help="para onde vão os comandos")
    p.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parent / "config",
        help="pasta com geral.yaml e robos.yaml",
    )
    p.add_argument(
        "--quadros", type=int, default=0, help="encerra depois de N quadros (0 = até fechar)"
    )
    return p


def validar(args: argparse.Namespace) -> str | None:
    """Mensagem de erro para combinações que ainda não funcionam, ou ``None``."""
    for tipo, valor in (("fonte", args.fonte), ("atuador", args.atuador)):
        fase = NAO_IMPLEMENTADO.get((tipo, valor))
        if fase:
            return (
                f"{tipo.capitalize()} '{valor}' ainda não implementado ({fase}). "
                "Por enquanto use --fonte sim --atuador sim."
            )
    if args.atuador == "sim" and args.fonte != "sim":
        return "O atuador 'sim' só funciona com a fonte 'sim'."
    return None


def decidir(estado: EstadoMundo, geral: ConfigGeral) -> list[ComandoRoda]:
    """Fase 0: ainda sem estratégia (Fase 6).

    Em PARADO todos os comandos são zero (seção 8.1). Como ainda não existe
    outro estado, o resultado é sempre zero para os robôs com papel.
    """
    if estado.estado_jogo.fase is not FaseJogo.PARADO:
        log.warning("estado %s sem estratégia ainda; mandando zero", estado.estado_jogo.fase.name)
    return [ComandoRoda.parado(i) for i in sorted(geral.papeis)]


class Cronometro:
    """Soma o tempo de cada etapa do loop e loga as médias periodicamente."""

    ETAPAS = ("fonte", "estrategia", "envio")

    def __init__(self) -> None:
        self._zerar(time.perf_counter())

    def _zerar(self, agora: float) -> None:
        self.inicio = agora
        self.quadros = 0
        self.soma = dict.fromkeys(self.ETAPAS, 0.0)

    def registrar(self, duracoes: dict[str, float]) -> None:
        for etapa, d in duracoes.items():
            self.soma[etapa] += d
        self.quadros += 1
        agora = time.perf_counter()
        if agora - self.inicio >= INTERVALO_LOG_S:
            n = self.quadros
            medias = "  ".join(f"{e} {1000 * self.soma[e] / n:.2f} ms" for e in self.ETAPAS)
            log.info("%.1f fps  %s", n / (agora - self.inicio), medias)
            self._zerar(agora)


def rodar(fonte: Fonte, atuador: Atuador, geral: ConfigGeral, max_quadros: int = 0) -> int:
    """Roda o loop até a fonte acabar, Ctrl+C ou ``max_quadros``. Devolve os quadros rodados."""
    ids = sorted(geral.papeis)
    quadros = 0
    with fonte, atuador:
        cronometro = Cronometro()  # depois de abrir, para não contar a criação da janela
        try:
            while True:
                t0 = time.perf_counter()
                estado = fonte.ler()
                if estado is None:
                    break
                t1 = time.perf_counter()
                estado = para_referencia_do_time(estado, geral.atacando_para_direita)
                comandos = decidir(estado, geral)
                t2 = time.perf_counter()
                atuador.enviar(comandos)
                t3 = time.perf_counter()
                cronometro.registrar({"fonte": t1 - t0, "estrategia": t2 - t1, "envio": t3 - t2})
                quadros += 1
                if max_quadros and quadros >= max_quadros:
                    break
        except KeyboardInterrupt:
            log.info("interrompido pelo teclado (Ctrl+C)")
        finally:
            atuador.parar(ids)
    return quadros


def criar_simulacao(geral: ConfigGeral) -> tuple[Fonte, Atuador]:
    # import aqui para os modos sem simulador não dependerem do pygame
    from simulador.sessao import SessaoSimulador
    from vss.atuadores.simulador import AtuadorSimulador
    from vss.fontes.simulador import FonteSimulador

    sessao = SessaoSimulador(fps=geral.fps_alvo)
    return FonteSimulador(sessao), AtuadorSimulador(sessao)


def main(argv: list[str] | None = None) -> int:
    args = criar_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    erro = validar(args)
    if erro:
        print(erro, file=sys.stderr)
        return 2
    try:
        geral, _robos = carregar(args.config)
    except ErroConfiguracao as e:
        print(f"Erro de configuração: {e}", file=sys.stderr)
        return 2

    log.info(
        "time %s, atacando para a %s, robôs %s",
        geral.cor.value,
        "direita" if geral.atacando_para_direita else "esquerda",
        geral.papeis,
    )
    fonte, atuador = criar_simulacao(geral)
    quadros = rodar(fonte, atuador, geral, args.quadros)
    log.info("encerrado depois de %d quadros", quadros)
    return 0


if __name__ == "__main__":
    sys.exit(main())
