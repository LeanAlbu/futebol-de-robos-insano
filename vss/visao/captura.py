"""Abertura da câmera e captura numa thread que guarda só o último quadro.

Guardar só o último quadro evita fila no buffer: o processamento sempre pega a
imagem mais recente, mesmo que perca algum quadro, e a latência não acumula.
"""

from __future__ import annotations

import logging
import threading
import time

import cv2
import numpy as np

from vss.configuracao import ConfigCamera, ConfigMeet

log = logging.getLogger("vss.captura")

BACKENDS = {"dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF, "auto": cv2.CAP_ANY}
QUADROS_AQUECIMENTO = 30  # deixa foco e balanço de branco automáticos convergirem antes de travar


class ErroCamera(RuntimeError):
    """Câmera não abriu ou parou de mandar quadros."""


def fourcc_texto(valor: float) -> str:
    """Código FOURCC numérico (``CAP_PROP_FOURCC``) como texto, ex.: ``MJPG``."""
    v = int(valor)
    codigos = [(v >> (8 * i)) & 0xFF for i in range(4)]
    return "".join(map(chr, codigos)) if all(32 <= c < 127 for c in codigos) else "?"


def _ajustar(cap: cv2.VideoCapture, nome: str, prop: int, valor: float) -> None:
    aceito = cap.set(prop, valor)
    log.info("câmera: %s = %s -> %s (lido: %s)", nome, valor, "aceito" if aceito else "recusado", cap.get(prop))


def abrir_camera(cfg: ConfigCamera) -> cv2.VideoCapture:
    """Abre a câmera no modo pedido e trava os automáticos em modo "melhor esforço".

    Cada backend (DirectShow, Media Foundation) aceita um conjunto diferente de
    propriedades; o log diz o que foi aceito. Foco e balanço de branco ficam
    automáticos durante o aquecimento e depois são travados no valor atingido.
    A exposição só sai do automático se ``camera.exposicao`` estiver definida.
    """
    if cfg.backend not in BACKENDS:
        raise ErroCamera(f"backend '{cfg.backend}' desconhecido, use {sorted(BACKENDS)}")
    cap = cv2.VideoCapture(cfg.indice, BACKENDS[cfg.backend])
    if not cap.isOpened():
        raise ErroCamera(
            f"não abriu a câmera índice {cfg.indice} ({cfg.backend}). "
            "Rode 'python -m ferramentas.sondar_camera' para ver as câmeras."
        )
    # no DirectShow o FOURCC precisa vir antes da resolução
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*cfg.fourcc))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.largura)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.altura)
    cap.set(cv2.CAP_PROP_FPS, cfg.fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    real = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    log.info(
        "câmera %d: %dx%d %s, %.0f fps declarados",
        cfg.indice, real[0], real[1], fourcc_texto(cap.get(cv2.CAP_PROP_FOURCC)), cap.get(cv2.CAP_PROP_FPS),
    )
    if real != (cfg.largura, cfg.altura):
        log.warning("câmera: pedido %dx%d, recebido %dx%d", cfg.largura, cfg.altura, *real)

    for _ in range(QUADROS_AQUECIMENTO):
        cap.read()
    _ajustar(cap, "foco automático", cv2.CAP_PROP_AUTOFOCUS, 0)
    _ajustar(cap, "balanço de branco automático", cv2.CAP_PROP_AUTO_WB, 0)
    if cfg.exposicao is None:
        log.warning("câmera: exposição automática ligada (defina camera.exposicao em geral.yaml)")
    else:
        # 0.25 é "manual" na convenção que o OpenCV usa para V4L2/DirectShow
        _ajustar(cap, "exposição automática", cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        _ajustar(cap, "exposição", cv2.CAP_PROP_EXPOSURE, cfg.exposicao)
    return cap


def abrir_camera_meet(cfg: ConfigMeet) -> cv2.VideoCapture:
    """Abre a câmera virtual com a resolução e o FPS escolhidos no OBS."""
    if type(cfg.indice) is not int or cfg.indice < 0:
        raise ErroCamera("defina meet.indice em geral.yaml com o índice da OBS Virtual Camera")
    if cfg.backend not in BACKENDS:
        raise ErroCamera(f"backend do Meet '{cfg.backend}' desconhecido, use {sorted(BACKENDS)}")
    cap = cv2.VideoCapture(cfg.indice, BACKENDS[cfg.backend])
    if not cap.isOpened():
        cap.release()
        raise ErroCamera(
            f"não abriu a OBS Virtual Camera no índice {cfg.indice} ({cfg.backend}). "
            "Inicie a câmera virtual no OBS e confira o índice."
        )
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


class Captura:
    """Lê quadros numa thread; :meth:`proximo` devolve sempre o mais recente."""

    def __init__(self, cap: cv2.VideoCapture) -> None:
        self.cap = cap
        self._cond = threading.Condition()
        self._quadro: np.ndarray | None = None
        self._t = 0.0
        self._n = 0
        self._rodando = False
        self._thread: threading.Thread | None = None
        self.fps = 0.0
        self.erro: str | None = None

    def iniciar(self) -> Captura:
        self._rodando = True
        self._thread = threading.Thread(target=self._laco, name="captura", daemon=True)
        self._thread.start()
        return self

    def _laco(self) -> None:
        falhas = 0
        while self._rodando:
            ok, quadro = self.cap.read()
            t = time.perf_counter()
            if not ok:
                falhas += 1
                if falhas >= 30:
                    with self._cond:
                        self.erro = "a câmera parou de mandar quadros"
                        self._cond.notify_all()
                    return
                continue
            falhas = 0
            with self._cond:
                if self._n:
                    dt = t - self._t
                    if dt > 0:
                        self.fps = 1 / dt if self.fps == 0 else 0.9 * self.fps + 0.1 / dt
                self._quadro, self._t = quadro, t
                self._n += 1
                self._cond.notify_all()

    def proximo(self, depois_de: int, timeout: float = 2.0) -> tuple[int, float, np.ndarray] | None:
        """Espera um quadro com número maior que ``depois_de``.

        Devolve ``(numero, instante_captura, quadro)`` ou ``None`` se der
        timeout ou a captura parar (veja :attr:`erro`).
        """
        with self._cond:
            self._cond.wait_for(
                lambda: self._n > depois_de or self.erro is not None or not self._rodando, timeout
            )
            if self._n > depois_de:
                return self._n, self._t, self._quadro
            return None

    def parar(self) -> None:
        self._rodando = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self.cap.release()
