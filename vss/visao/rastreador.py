"""Rastreamento da bola com ``cv2.KalmanFilter`` (velocidade constante)."""

from __future__ import annotations

from dataclasses import replace

import cv2
import numpy as np

from vss.geometria import Ponto, diferenca_angular, distancia, normalizar_angulo
from vss.modelos import EstadoBola, EstadoRobo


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


class RastreadorRobo:
    """Suavização exponencial da pose, com o ângulo desenrolado (CLAUDE.md 5.5).

    Velocidades (cm/s, rad/s) por diferença finita, também suavizadas. Sem
    medida, mantém a última pose por ``tempo_max_sem_ver`` e depois marca
    ``visivel=False``. Um salto maior que ``salto_reinicio_cm`` reinicia.
    """

    def __init__(
        self,
        id: int,
        alfa_posicao: float = 0.6,
        alfa_angulo: float = 0.6,
        alfa_velocidade: float = 0.3,
        tempo_max_sem_ver: float = 0.3,
        salto_reinicio_cm: float = 20.0,
    ) -> None:
        self.id = id
        self.alfa_posicao = alfa_posicao
        self.alfa_angulo = alfa_angulo
        self.alfa_velocidade = alfa_velocidade
        self.tempo_max_sem_ver = tempo_max_sem_ver
        self.salto_reinicio_cm = salto_reinicio_cm
        self.estado: EstadoRobo | None = None
        self.t_visto = 0.0
        self._t = 0.0

    def atualizar(self, t: float, medida: tuple[float, float, float] | None) -> EstadoRobo | None:
        """``medida`` = (x, y, theta). Devolve None enquanto o robô nunca foi visto."""
        e = self.estado
        if medida is not None:
            x, y, theta = medida
            if e is None or not e.visivel or distancia((e.x, e.y), (x, y)) > self.salto_reinicio_cm:
                self.estado = EstadoRobo(self.id, x, y, normalizar_angulo(theta))
            else:
                dt = max(t - self._t, 1e-4)
                a, aa, b = self.alfa_posicao, self.alfa_angulo, self.alfa_velocidade
                nx, ny = e.x + a * (x - e.x), e.y + a * (y - e.y)
                ntheta = normalizar_angulo(e.theta + aa * diferenca_angular(theta, e.theta))
                self.estado = EstadoRobo(
                    self.id, nx, ny, ntheta,
                    vx=(1 - b) * e.vx + b * (nx - e.x) / dt,
                    vy=(1 - b) * e.vy + b * (ny - e.y) / dt,
                    w=(1 - b) * e.w + b * diferenca_angular(ntheta, e.theta) / dt,
                )
            self._t = self.t_visto = t
        elif e is not None and e.visivel and t - self.t_visto > self.tempo_max_sem_ver:
            self.estado = replace(e, vx=0.0, vy=0.0, w=0.0, visivel=False)
        return self.estado


class RastreadorRobos:
    """Aliados associados por ID; adversários por vizinho mais próximo."""

    def __init__(
        self, ids_aliados: list[int], distancia_max_adversario_cm: float = 20.0,
        tempo_esquecer_adversario: float = 0.5,
    ) -> None:
        self.aliados = {i: RastreadorRobo(i) for i in ids_aliados}
        self.adversarios: list[RastreadorRobo] = []
        self.distancia_max_adversario_cm = distancia_max_adversario_cm
        self.tempo_esquecer_adversario = tempo_esquecer_adversario
        self._proximo_id_adversario = -1

    def atualizar(
        self, t: float, aliados: dict[int, tuple[float, float, float]], adversarios: list[Ponto]
    ) -> tuple[dict[int, EstadoRobo], list[EstadoRobo]]:
        estados_aliados = {}
        for i, r in self.aliados.items():
            e = r.atualizar(t, aliados.get(i))
            if e is not None:
                estados_aliados[i] = e

        # vizinho mais próximo, guloso pela menor distância
        pares = sorted(
            (distancia((r.estado.x, r.estado.y), p), k, j)
            for k, r in enumerate(self.adversarios)
            for j, p in enumerate(adversarios)
            if r.estado is not None
        )
        trilha_de: dict[int, int] = {}
        usadas: set[int] = set()
        for d, k, j in pares:
            if d <= self.distancia_max_adversario_cm and k not in trilha_de.values() and j not in usadas:
                trilha_de[j] = k
                usadas.add(j)
        medidas_por_trilha = {k: adversarios[j] for j, k in trilha_de.items()}
        for k, r in enumerate(self.adversarios):
            p = medidas_por_trilha.get(k)
            r.atualizar(t, (p[0], p[1], 0.0) if p else None)
        for j, p in enumerate(adversarios):
            if j not in usadas:
                nova = RastreadorRobo(self._proximo_id_adversario, alfa_angulo=0.0)
                self._proximo_id_adversario -= 1
                nova.atualizar(t, (p[0], p[1], 0.0))
                self.adversarios.append(nova)
        self.adversarios = [r for r in self.adversarios if t - r.t_visto <= self.tempo_esquecer_adversario]
        return estados_aliados, [r.estado for r in self.adversarios]
