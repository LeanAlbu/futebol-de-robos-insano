"""Junta segmentação, detecção e rastreamento: quadro -> bola e robôs em cm."""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field

import numpy as np

from vss.configuracao import ConfigRobo
from vss.geometria import CAMPO, Campo, Ponto, corrigir_paralaxe, distancia
from vss.modelos import CorTime, EstadoBola, EstadoRobo
from vss.visao.calibracao import Calibracao, ErroCalibracao
from vss.visao.detector import Candidato, DetectorBola
from vss.visao.detector_robos import DetectorRobos, ResultadoRobos
from vss.visao.rastreador import RastreadorBola, RastreadorRobos

log = logging.getLogger("vss.visao")

OUTRA_COR = {CorTime.AZUL: CorTime.AMARELO, CorTime.AMARELO: CorTime.AZUL}


@dataclass
class ResultadoVisao:
    bola: EstadoBola
    candidatos: list[Candidato]
    escolhido: Candidato | None
    mascara_bola: np.ndarray  # do tamanho do ROI do campo
    tempos_ms: dict[str, float] = field(default_factory=dict)
    aliados: dict[int, EstadoRobo] = field(default_factory=dict)
    adversarios: list[EstadoRobo] = field(default_factory=list)
    robos_brutos: ResultadoRobos | None = None  # detecções do quadro, antes do rastreamento


def tabela_de_ids(robos: dict[int, ConfigRobo]) -> dict[tuple[str, str], int]:
    """(cor esquerda, cor direita) -> id, só dos robôs com as duas cores definidas."""
    tabela: dict[tuple[str, str], int] = {}
    for id_robo, r in sorted(robos.items()):
        esquerda, direita = r.etiqueta
        if esquerda and direita:
            if (esquerda, direita) in tabela:
                raise ErroCalibracao(
                    f"robôs {tabela[(esquerda, direita)]} e {id_robo} com a mesma etiqueta {esquerda}+{direita}"
                )
            tabela[(esquerda, direita)] = id_robo
    return tabela


class ProcessadorVisao:
    def __init__(
        self,
        calib: Calibracao,
        corrigir_paralaxe: bool = False,
        altura_camera_cm: float | None = None,
        campo: Campo = CAMPO,
        robos: dict[int, ConfigRobo] | None = None,
        cor_time: CorTime | None = None,
    ) -> None:
        if "laranja" not in calib.faixas:
            raise ErroCalibracao(
                "a calibração não tem a faixa 'laranja' da bola. "
                "Rode: python -m vss.visao.calibrar --so-cores"
            )
        self.calib = calib
        self.campo = campo
        self.detector = DetectorBola(calib, calib.faixas["laranja"], campo)
        self.rastreador = RastreadorBola()
        self.detector_robos, self.motivo_sem_robos = self._criar_detector_robos(robos or {}, cor_time)
        if self.motivo_sem_robos:
            log.warning("visão dos robôs desligada: %s", self.motivo_sem_robos)
        ids = sorted(self.detector_robos.tabela.values()) if self.detector_robos else []
        self.rastreador_robos = RastreadorRobos(ids)

        self._paralaxe: tuple[Ponto, float] | None = None
        self._altura_etiqueta = 0.0
        if corrigir_paralaxe:
            if altura_camera_cm is None:
                raise ErroCalibracao("corrigir_paralaxe ligado, mas camera.altura_montagem_cm está vazio")
            self._paralaxe = (calib.ponto_abaixo_da_camera_cm(), altura_camera_cm)
            alturas = [r.altura_etiqueta_cm for r in (robos or {}).values() if r.altura_etiqueta_cm]
            self._altura_etiqueta = max(alturas) if alturas else 0.0
            log.info("paralaxe: câmera a %.0f cm sobre %s cm, etiqueta a %.1f cm",
                     altura_camera_cm, self._paralaxe[0], self._altura_etiqueta)

    def _criar_detector_robos(
        self, robos: dict[int, ConfigRobo], cor_time: CorTime | None
    ) -> tuple[DetectorRobos | None, str | None]:
        if cor_time is None or not robos:
            return None, "sem configuração dos robôs"
        tabela = tabela_de_ids(robos)
        if not tabela:
            return None, "etiquetas sem cores em robos.yaml (TODO da equipe)"
        cores_id = sorted({c for par in tabela for c in par})
        faltando = [c for c in [cor_time.value, *cores_id] if c not in self.calib.faixas]
        if faltando:
            return None, f"faltam as faixas HSV de {', '.join(faltando)} (python -m vss.visao.calibrar --so-cores)"
        adversario = self.calib.faixas.get(OUTRA_COR[cor_time].value)
        if adversario is None:
            log.warning("sem faixa HSV de %s: adversários não serão vistos", OUTRA_COR[cor_time].value)
        offsets = {robos[i].id: math.radians(robos[i].offset_angulo_graus) for i in tabela.values()}
        detector = DetectorRobos(
            self.calib, self.calib.faixas[cor_time.value],
            {c: self.calib.faixas[c] for c in cores_id}, tabela, offsets, adversario,
        )
        return detector, None

    def _corrigir(self, p: Ponto, altura_cm: float) -> Ponto:
        if self._paralaxe is None:
            return p
        abaixo, altura_camera = self._paralaxe
        return corrigir_paralaxe(p, abaixo, altura_camera, altura_cm)

    def processar(self, quadro: np.ndarray, t: float) -> ResultadoVisao:
        altura, largura = quadro.shape[:2]
        self.calib.conferir_resolucao(largura, altura)
        t0 = time.perf_counter()
        hsv = self.detector.hsv_roi(quadro)  # uma conversão só, usada por todas as cores

        brutos: ResultadoRobos | None = None
        medidas: dict[int, tuple[float, float, float]] = {}
        adversarios_cm: list[Ponto] = []
        obstaculos: list[Ponto] = []  # pegadas de robô onde laranja não é bola
        if self.detector_robos is not None:
            brutos = self.detector_robos.detectar(hsv)
            h = self._altura_etiqueta
            for d in brutos.robos:
                x, y = self._corrigir((d.x, d.y), h)
                obstaculos.append((x, y))
                if d.id is None:
                    continue
                anterior = self.rastreador_robos.aliados[d.id].estado
                # duas etiquetas com o mesmo ID: fica a mais perto da posição anterior
                if d.id in medidas and anterior is not None:
                    if distancia((x, y), (anterior.x, anterior.y)) >= distancia(medidas[d.id][:2], (anterior.x, anterior.y)):
                        continue
                medidas[d.id] = (x, y, d.theta)
            obstaculos += [self._corrigir(p, h) for p in brutos.faixas_sem_id]
            adversarios_cm = [self._corrigir(p, h) for p in brutos.adversarios]
            obstaculos += adversarios_cm
        t1 = time.perf_counter()

        candidatos, mascara = self.detector.candidatos_hsv(hsv)
        for c in candidatos:
            c.cm = self._corrigir(c.cm, self.campo.bola_diametro / 2)
        raio = self.detector.raio_pegada_robo_cm
        candidatos = [c for c in candidatos if all(distancia(c.cm, o) >= raio for o in obstaculos)]
        t2 = time.perf_counter()
        escolhido = self.detector.escolher(candidatos, self.rastreador.previsao(t))
        bola = self.rastreador.atualizar(t, escolhido.cm if escolhido else None)
        aliados, adversarios = self.rastreador_robos.atualizar(t, medidas, adversarios_cm)
        t3 = time.perf_counter()
        return ResultadoVisao(
            bola, candidatos, escolhido, mascara,
            {"robos": 1000 * (t1 - t0), "bola": 1000 * (t2 - t1), "rastreamento": 1000 * (t3 - t2)},
            aliados, adversarios, brutos,
        )
