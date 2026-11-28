"""Interface comum dos atuadores."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from vss.modelos import ComandoRoda


class Atuador(ABC):
    """Recebe os comandos de roda de todos os robôs, uma vez por quadro.

    Os comandos já vêm no sistema do robô (roda esquerda/direita), então
    não dependem do lado de ataque.
    """

    def abrir(self) -> None:
        """Prepara o destino (porta serial, simulador)."""

    @abstractmethod
    def enviar(self, comandos: list[ComandoRoda]) -> None:
        """Envia um comando por robô."""

    def parar(self, ids: Iterable[int]) -> None:
        """Manda rodas paradas para cada robô. Chamado sempre ao encerrar."""
        self.enviar([ComandoRoda.parado(i) for i in ids])

    def fechar(self) -> None:
        """Libera os recursos."""

    def __enter__(self) -> Atuador:
        self.abrir()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.fechar()
