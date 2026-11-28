"""Interface comum das fontes de estado do mundo."""

from __future__ import annotations

from abc import ABC, abstractmethod

from vss.modelos import EstadoMundo


class Fonte(ABC):
    """Produz um :class:`EstadoMundo` por quadro, em cm, no sistema da imagem.

    O sistema da imagem tem x para a direita da câmera (ou da tela do
    simulador). Quem chama converte para o sistema do time com
    ``geometria.para_referencia_do_time``.
    """

    def abrir(self) -> None:
        """Prepara a fonte (janela, câmera, arquivo)."""

    @abstractmethod
    def ler(self) -> EstadoMundo | None:
        """Espera o próximo quadro e devolve o estado. ``None`` = a fonte acabou."""

    def fechar(self) -> None:
        """Libera os recursos."""

    def __enter__(self) -> Fonte:
        self.abrir()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.fechar()
