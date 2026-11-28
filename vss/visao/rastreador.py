"""Rastreamento da bola com ``cv2.KalmanFilter`` (velocidade constante)."""

from __future__ import annotations

import cv2
import numpy as np

from vss.geometria import Ponto, distancia
from vss.modelos import EstadoBola


class RastreadorBola:
    """Estado (x, y, vx, vy) em cm e cm/s, com dt variável entre quadros.

    Sem detecção, segue a previsão por até ``tempo_max_sem_ver`` segundos;
    depois marca ``visivel=False`` e congela a última posição. Uma detecção
    muito longe da previsão (bola reposicionada pelo juiz) reinicia o filtro.
    """

    def __init__(
        self,
        tempo_max_sem_ver: float = 0.3,
        ruido_medida_cm: float = 0.5,
        ruido_aceleracao_cm_s2: float = 400.0,
        distancia_reinicio_cm: float = 30.0,
    ) -> None:
        self.tempo_max_sem_ver = tempo_max_sem_ver
        self.q = ruido_aceleracao_cm_s2**2
        self.distancia_reinicio_cm = distancia_reinicio_cm
        self.kf = cv2.KalmanFilter(4, 2, 0, cv2.CV_32F)
        self.kf.measurementMatrix = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], np.float32)
        self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * ruido_medida_cm**2
        self._iniciado = False
        self._perdida = False
        self._t = 0.0
        self._t_visto = 0.0
        self._ultimo = EstadoBola(0.0, 0.0, visivel=False)

    def _reiniciar(self, t: float, p: Ponto) -> None:
        self.kf.statePost = np.array([[p[0]], [p[1]], [0], [0]], np.float32)
        self.kf.errorCovPost = np.diag([1.0, 1.0, 100.0**2, 100.0**2]).astype(np.float32)
        self._iniciado, self._perdida = True, False
        self._t = self._t_visto = t

    def previsao(self, t: float) -> Ponto | None:
        """Onde a bola deve estar em ``t``, sem alterar o filtro."""
        if not self._iniciado or self._perdida:
            return None
        x, y, vx, vy = self.kf.statePost.ravel()
        dt = t - self._t
        return (float(x + vx * dt), float(y + vy * dt))

    def atualizar(self, t: float, medida_cm: Ponto | None) -> EstadoBola:
        """Avança o filtro até ``t`` e incorpora a medida, se houver."""
        if medida_cm is not None and (not self._iniciado or self._perdida):
            self._reiniciar(t, medida_cm)
            return self._estado(t)
        if not self._iniciado or self._perdida:
            return self._ultimo

        dt = max(t - self._t, 1e-4)
        self._t = t
        self.kf.transitionMatrix = np.array(
            [[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, 1, 0], [0, 0, 0, 1]], np.float32
        )
        a, b, c = dt**4 / 4, dt**3 / 2, dt**2
        self.kf.processNoiseCov = (
            np.array([[a, 0, b, 0], [0, a, 0, b], [b, 0, c, 0], [0, b, 0, c]], np.float32) * self.q
        )
        previsto = self.kf.predict()  # também copia a previsão para statePost

        if medida_cm is not None:
            if distancia((float(previsto[0, 0]), float(previsto[1, 0])), medida_cm) > self.distancia_reinicio_cm:
                self._reiniciar(t, medida_cm)
            else:
                self.kf.correct(np.array([[medida_cm[0]], [medida_cm[1]]], np.float32))
                self._t_visto = t
        elif t - self._t_visto > self.tempo_max_sem_ver:
            self._perdida = True
            self._ultimo = EstadoBola(self._ultimo.x, self._ultimo.y, visivel=False, t=self._t_visto)
            return self._ultimo
        return self._estado(t)

    def _estado(self, t: float) -> EstadoBola:
        x, y, vx, vy = (float(v) for v in self.kf.statePost.ravel())
        self._ultimo = EstadoBola(x, y, vx, vy, visivel=True, t=self._t_visto)
        return self._ultimo
