"""Fonte ao vivo de câmera USB ou OBS Virtual Camera."""

from __future__ import annotations

import logging
import time
from dataclasses import replace

import numpy as np

from vss.configuracao import ConfigGeral, ConfigRobo
from vss.fontes.visao import FonteComVisao
from vss.modelos import EstadoJogo, EstadoMundo, FaseJogo
from vss.visao.calibracao import Calibracao, ErroCalibracao
from vss.visao.captura import Captura, ErroCamera, abrir_camera, abrir_camera_meet

log = logging.getLogger("vss.camera")
LIMITE_QUADRO_S = 0.25


class FonteCamera(FonteComVisao):
    def __init__(
        self, geral: ConfigGeral, robos: dict[int, ConfigRobo] | None = None,
        *, meet: bool = False, jogo_ao_vivo: bool = False,
    ) -> None:
        super().__init__(geral, robos)
        self.meet = meet
        self.jogo_ao_vivo = jogo_ao_vivo
        self.captura: Captura | None = None
        self._n = 0
        self._jogando = False
        self._amostra_anterior: np.ndarray | None = None
        self._ultima_mudanca = 0.0
        self.perdidos = 0  # quadros que a câmera mandou e o processamento não usou

    def abrir(self) -> None:
        caminho = self.geral.caminho_calibracao_meet if self.meet else self.geral.caminho_calibracao
        if self.meet and not caminho.is_file():
            raise ErroCalibracao(f"{caminho} ausente. Rode: python -m vss.visao.calibrar --meet")
        calib = Calibracao.carregar(caminho)
        cap = abrir_camera_meet(self.geral.meet) if self.meet else abrir_camera(self.geral.camera)
        self._n = self.perdidos = 0
        self._jogando = False
        self._amostra_anterior = None
        self.captura = Captura(cap).iniciar()
        try:
            primeiro = self.captura.proximo(0)
            if primeiro is None:
                raise ErroCamera(self.captura.erro or "a câmera não mandou quadros")
            altura, largura = primeiro[2].shape[:2]
            self._preparar_visao(calib, largura, altura)
        except Exception:
            self.fechar()  # o "with" não chama fechar se abrir falhar
            raise

    def ler(self) -> EstadoMundo | None:
        espera = 0.5 if self.jogo_ao_vivo and self._n else 2.0
        r = self.captura.proximo(self._n, timeout=espera)
        if r is None:
            mensagem = self.captura.erro or f"captura sem quadros por {espera:g} s"
            if self.jogo_ao_vivo:
                raise ErroCamera(mensagem)
            log.error("captura parou: %s", mensagem)
            return None
        n, t, quadro = r
        if self._n:
            self.perdidos += n - self._n - 1
        self._n = n
        texto = f"captura {self.captura.fps:5.1f} fps | latencia {self.latencia_ms:4.1f} ms | perdidos {self.perdidos}"
        if not self.jogo_ao_vivo:
            return self._processar(quadro, t, t, [texto])

        congelado = self.meet and self._video_congelado(quadro, t)
        fase = "PARADO" if not self._jogando or congelado else "JOGANDO"
        dica = "video congelado" if congelado else "j: iniciar   p: parar"
        estado = self._processar(quadro, t, t, [texto, f"{fase} | {dica}"])
        if estado is None:
            return None

        if congelado or time.perf_counter() - t >= LIMITE_QUADRO_S:
            self._jogando = False
            return estado
        if self.ultima_tecla in (ord("p"), ord("P")):
            self._jogando = False

        # Para atuar, a detecção precisa vir do quadro atual. O rastreador
        # pode continuar mostrando predições no overlay durante uma oclusão.
        resultado = self.ultimo_resultado
        brutos = resultado.robos_brutos
        ids_detectados = {r.id for r in brutos.robos} if brutos is not None else set()
        aliados = {i: r for i, r in estado.aliados.items() if i in ids_detectados}
        if resultado.escolhido is None or not (aliados.keys() & self.geral.papeis.keys()):
            return estado
        if self.ultima_tecla in (ord("j"), ord("J")):
            self._jogando = True
        if not self._jogando:
            return estado
        return replace(estado, aliados=aliados, estado_jogo=EstadoJogo(FaseJogo.JOGANDO))

    def _video_congelado(self, quadro: np.ndarray, t: float) -> bool:
        x, y, largura, altura = self.processador.detector.roi
        amostra = quadro[y:y + altura:4, x:x + largura:4]
        if not np.array_equal(amostra, self._amostra_anterior):
            self._amostra_anterior = amostra.copy()
            self._ultima_mudanca = t
        return t - self._ultima_mudanca >= LIMITE_QUADRO_S

    def fechar(self) -> None:
        if self.captura is not None:
            self.captura.parar()
            self.captura = None
        super().fechar()
