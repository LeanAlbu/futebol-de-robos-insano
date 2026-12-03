"""Ferramenta de calibração (CLAUDE.md 5.2): pontos do campo e cores HSV.

    python -m vss.visao.calibrar                        # câmera de config/geral.yaml
    python -m vss.visao.calibrar --video gravacoes/x.avi
    python -m vss.visao.calibrar --so-cores             # mantém os pontos já salvos
    python -m vss.visao.calibrar --so-cores --cores verde,rosa

Etapa 1, pontos: clique em cada ponto pedido, na base da parede (no chão).
    n pula o ponto, z desfaz, p congela a imagem, Enter conclui (mínimo 4).
Etapa 2, cores: teclas 1 a 9 escolhem a cor (laranja, azul, amarelo e as
    cores de ID das etiquetas em robos.yaml; --cores acrescenta outras). Clique
    num pixel da cor para centralizar a faixa e ajuste fino nas barras da janela
    HSV. Com o time e as cores de ID calibrados, os robôs aparecem com ID e seta.
    H mín > H máx = faixa que passa pelo vermelho. v alterna imagem/máscara.
Sempre: s salva, c abre os ajustes da câmera (DirectShow), Esc sai.

Os cantos do campo ficam escondidos pelos triângulos, por isso os pontos são
as pontas dos triângulos, as bocas dos gols e a linha central nas paredes.
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from vss.configuracao import ConfigGeral, ConfigRobo, ErroConfiguracao, carregar_geral, carregar_robos
from vss.geometria import Ponto
from vss.visao.calibracao import PONTOS_REFERENCIA, Calibracao, ErroCalibracao, FaixaHSV
from vss.visao.captura import Captura, ErroCamera, abrir_camera, abrir_camera_meet
from vss.visao.detector import DetectorBola
from vss.visao.detector_robos import DetectorRobos
from vss.visao.overlay import AMARELO, CIANO, VERDE, VERMELHO, desenhar_campo, desenhar_robo, escrever
from vss.visao.processador import tabela_de_ids
from vss.visao.segmentacao import amostrar_faixa, mascara_hsv

log = logging.getLogger("vss.calibrar")

JANELA = "VSSS - calibracao"
JANELA_HSV = "HSV"
BARRAS = [("H min", 179), ("H max", 179), ("S min", 255), ("S max", 255), ("V min", 255), ("V max", 255)]
CORES_BASE = ["laranja", "azul", "amarelo"]
# só a posição inicial das barras; nada é salvo sem ajuste no local
FAIXAS_INICIAIS = {
    "laranja": FaixaHSV(5, 22, 120, 255, 120, 255),
    "azul": FaixaHSV(95, 130, 120, 255, 80, 255),
    "amarelo": FaixaHSV(22, 38, 120, 255, 120, 255),
    "verde": FaixaHSV(40, 85, 80, 255, 60, 255),
    "rosa": FaixaHSV(140, 170, 80, 255, 80, 255),
    "magenta": FaixaHSV(140, 170, 80, 255, 80, 255),
    "ciano": FaixaHSV(85, 100, 100, 255, 80, 255),
    "roxo": FaixaHSV(125, 145, 60, 255, 50, 255),
}
FAIXA_GENERICA = FaixaHSV(0, 179, 80, 255, 80, 255)  # cor sem palpite: clique nela
TECLA_ENTER = 13
TECLA_ESC = 27


class FonteQuadros:
    """Quadros ao vivo da câmera ou de um vídeo em laço."""

    def __init__(self, geral: ConfigGeral, video: Path | None, meet: bool = False) -> None:
        self.geral = geral
        self.video = video
        self.meet = meet
        self._captura: Captura | None = None
        self._cap: cv2.VideoCapture | None = None
        self._n = 0
        self._intervalo = 1 / 60

    def abrir(self) -> None:
        if self.video is None:
            self._cap = abrir_camera_meet(self.geral.meet) if self.meet else abrir_camera(self.geral.camera)
            self._captura = Captura(self._cap).iniciar()
            return
        self._cap = cv2.VideoCapture(str(self.video))
        if not self._cap.isOpened():
            raise ErroCamera(f"não abriu o vídeo {self.video}")
        self._intervalo = 1 / (self._cap.get(cv2.CAP_PROP_FPS) or 60)

    def quadro(self) -> np.ndarray:
        if self._captura is not None:
            r = self._captura.proximo(self._n)
            if r is None:
                raise ErroCamera(self._captura.erro or "a câmera não mandou quadro em 2 s")
            self._n = r[0]
            return r[2]
        time.sleep(self._intervalo)
        ok, quadro = self._cap.read()
        if not ok:  # fim do vídeo: volta ao começo
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, quadro = self._cap.read()
            if not ok:
                raise ErroCamera(f"não leu quadros de {self.video}")
        return quadro

    def abrir_ajustes(self) -> None:
        if self._captura is None or self.meet:
            print("Ajustes de exposição só existem com a câmera USB direta.")
            return
        if not self._cap.set(cv2.CAP_PROP_SETTINGS, 1):
            print("Este backend não abre a janela de ajustes (use backend: dshow).")

    def exposicao(self) -> float | None:
        return self._cap.get(cv2.CAP_PROP_EXPOSURE) if self._captura is not None and not self.meet else None

    def fechar(self) -> None:
        if self._captura is not None:
            self._captura.parar()
        elif self._cap is not None:
            self._cap.release()


class Calibrador:
    def __init__(
        self, fonte: FonteQuadros, caminho: Path, so_cores: bool, cores: list[str] | None = None,
        robos: dict[int, ConfigRobo] | None = None, cor_time: str = "azul",
    ) -> None:
        self.fonte = fonte
        self.cores = list(cores or CORES_BASE)
        self.tabela = tabela_de_ids(robos or {})
        self.cor_time = cor_time
        self.caminho = caminho
        self.anterior: Calibracao | None = None
        if caminho.exists():
            self.anterior = Calibracao.carregar(caminho)
        elif so_cores:
            raise ErroCalibracao(f"--so-cores precisa de uma calibração salva em {caminho}")
        self.calib: Calibracao | None = self.anterior if so_cores else None
        self.faixas: dict[str, FaixaHSV] = dict(self.anterior.faixas) if self.anterior else {}
        self.etapa = "cores" if so_cores else "pontos"
        self.pontos_px: list[Ponto | None] = []
        self.congelado: np.ndarray | None = None
        self.clique: tuple[int, int] | None = None
        self.cor = self.cores[0]
        self.ver_mascara = False
        self.salvo = True
        self.aviso = ""
        self._barras_definidas: FaixaHSV | None = None
        self._detector: DetectorBola | None = None
        self._mascara_campo: np.ndarray | None = None

    # --- pontos -------------------------------------------------------------

    def _validos(self) -> tuple[list[Ponto], list[Ponto]]:
        pares = [(px, ref[1]) for px, ref in zip(self.pontos_px, PONTOS_REFERENCIA) if px is not None]
        return [p for p, _ in pares], [c for _, c in pares]

    def _calib_provisoria(self, resolucao: tuple[int, int]) -> Calibracao | None:
        px, cm = self._validos()
        if len(px) < 4:
            return None
        try:
            return Calibracao.dos_pontos(resolucao, px, cm, self.faixas)
        except ValueError:
            return None

    def _desenhar_pontos(self, quadro: np.ndarray) -> np.ndarray:
        img = quadro.copy()
        resolucao = (quadro.shape[1], quadro.shape[0])
        provisoria = self._calib_provisoria(resolucao)
        if provisoria is not None:
            desenhar_campo(img, provisoria)
        for i, p in enumerate(self.pontos_px):
            if p is not None:
                cv2.drawMarker(img, (int(p[0]), int(p[1])), VERDE, cv2.MARKER_CROSS, 16, 2)
                cv2.putText(img, str(i + 1), (int(p[0]) + 6, int(p[1]) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, VERDE, 1)
        i = len(self.pontos_px)
        if i < len(PONTOS_REFERENCIA):
            nome, cm = PONTOS_REFERENCIA[i]
            linhas = [f"Ponto {i + 1}/{len(PONTOS_REFERENCIA)}: {nome}  ({cm[0]:+.0f}, {cm[1]:+.0f}) cm",
                      "clique na base da parede (chao) | n pula | z desfaz | p congela"]
        else:
            linhas = ["Todos os pontos passados: Enter conclui, z desfaz"]
        if provisoria is not None:
            erros = provisoria.erros_reprojecao_cm()
            linhas.append(f"{len(erros)} pontos | erro de reprojecao medio {erros.mean():.2f} cm, max {erros.max():.2f} cm")
        linhas.append("x da imagem para a direita = +x do campo | s salva | Esc sai")
        if self.congelado is not None:
            linhas.append("IMAGEM CONGELADA (p)")
        escrever(img, linhas + ([self.aviso] if self.aviso else []))
        return img

    def _concluir_pontos(self, resolucao: tuple[int, int]) -> None:
        calib = self._calib_provisoria(resolucao)
        if calib is None:
            self.aviso = "precisa de pelo menos 4 pontos nao alinhados"
            return
        self.calib = calib
        self.salvo = False
        erros = calib.erros_reprojecao_cm()
        print("\nPontos usados e erro de reprojeção (cm):")
        for p, c, e in zip(calib.pontos_px, calib.pontos_cm, erros):
            print(f"  px ({p[0]:7.1f}, {p[1]:7.1f}) -> cm ({c[0]:+6.1f}, {c[1]:+6.1f})  erro {e:.2f}")
        print(f"  médio {erros.mean():.2f} cm, máximo {erros.max():.2f} cm")
        self.etapa = "cores"
        self.aviso = ""

    # --- cores --------------------------------------------------------------

    def _criar_barras(self) -> None:
        cv2.namedWindow(JANELA_HSV, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(JANELA_HSV, 420, 260)
        for nome, maximo in BARRAS:
            cv2.createTrackbar(nome, JANELA_HSV, 0, maximo, lambda _v: None)
        self._carregar_barras(self.faixas.get(self.cor, FAIXAS_INICIAIS.get(self.cor, FAIXA_GENERICA)))

    def _carregar_barras(self, f: FaixaHSV) -> None:
        for (nome, _), valor in zip(BARRAS, (f.h_min, f.h_max, f.s_min, f.s_max, f.v_min, f.v_max)):
            cv2.setTrackbarPos(nome, JANELA_HSV, valor)
        self._barras_definidas = f

    def _ler_barras(self) -> FaixaHSV:
        f = FaixaHSV(*(cv2.getTrackbarPos(nome, JANELA_HSV) for nome, _ in BARRAS))
        if f != self._barras_definidas:  # o usuário mexeu nas barras
            self.faixas[self.cor] = f
            self._barras_definidas = f
            self.salvo = False
        return f

    def _trocar_cor(self, cor: str) -> None:
        self.cor = cor
        self._carregar_barras(self.faixas.get(cor, FAIXAS_INICIAIS.get(cor, FAIXA_GENERICA)))

    def _desenhar_cores(self, quadro: np.ndarray) -> np.ndarray:
        faixa = self._ler_barras()
        hsv = cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV)
        if self._mascara_campo is None:
            self._mascara_campo = self.calib.mascara_campo()
        mascara = cv2.bitwise_and(mascara_hsv(hsv, faixa), self._mascara_campo)
        if self.ver_mascara:
            img = cv2.cvtColor(mascara, cv2.COLOR_GRAY2BGR)
        else:
            img = quadro.copy()
            img[mascara > 0] = (255, 0, 255)
        desenhar_campo(img, self.calib, CIANO)
        teclas = " ".join(f"{i + 1} {c}" for i, c in enumerate(self.cores[:9]))
        linhas = [f"Cor: {self.cor}  {'ajustada' if self.cor in self.faixas else 'NAO ajustada'}   ({teclas})",
                  f"H {faixa.h_min}-{faixa.h_max}{' (passa pelo vermelho)' if faixa.circular else ''}  "
                  f"S {faixa.s_min}-{faixa.s_max}  V {faixa.v_min}-{faixa.v_max}",
                  "clique num pixel da cor | v mascara | s salva | c ajustes da camera | Esc sai"]
        if self.cor == "laranja":
            if self._detector is None:
                self._detector = DetectorBola(self.calib, faixa)
            self._detector.faixa = faixa
            candidatos, _ = self._detector.candidatos(quadro)
            for c in candidatos:
                cv2.circle(img, (int(c.px[0]), int(c.px[1])), 14, AMARELO, 2)
            linhas.append(f"candidatos a bola: {len(candidatos)} "
                          + " ".join(f"({c.cm[0]:+.1f}, {c.cm[1]:+.1f})" for c in candidatos[:3]))
        linhas.append(self._previa_robos(hsv, img))
        exposicao = self.fonte.exposicao()
        if exposicao is not None:
            linhas.append(f"exposicao atual da camera: {exposicao:g} (copie para camera.exposicao)")
        escrever(img, linhas + ([self.aviso] if self.aviso else []))
        return img

    def _previa_robos(self, hsv: np.ndarray, img: np.ndarray) -> str:
        """Detecta os robôs com as faixas atuais e desenha ID e seta."""
        if not self.tabela:
            return "robos: etiquetas sem cores em robos.yaml"
        cores_id = sorted({c for par in self.tabela for c in par})
        faltando = [c for c in [self.cor_time, *cores_id] if c not in self.faixas]
        if faltando:
            return f"robos: falta calibrar {', '.join(faltando)}"
        detector = DetectorRobos(self.calib, self.faixas[self.cor_time], {c: self.faixas[c] for c in cores_id}, self.tabela)
        x, y, w, h = detector.roi
        r = detector.detectar(hsv[y: y + h, x: x + w])
        for d in r.robos:
            rotulo = str(d.id) if d.id is not None else f"? {d.cores[0]}+{d.cores[1]}"
            desenhar_robo(img, self.calib, (d.x, d.y), d.theta, VERDE if d.id is not None else VERMELHO, rotulo)
        ids = sorted(d.id for d in r.robos if d.id is not None)
        return f"robos ({self.cor_time}): ids {ids or '-'} | faixas sem os 2 quadrados: {len(r.faixas_sem_id)}"

    # --- laço ---------------------------------------------------------------

    def _mouse(self, evento: int, x: int, y: int, *_: object) -> None:
        if evento == cv2.EVENT_LBUTTONDOWN:
            self.clique = (x, y)

    def _tratar_clique(self, quadro: np.ndarray) -> None:
        x, y = self.clique
        self.clique = None
        if self.etapa == "pontos":
            if len(self.pontos_px) < len(PONTOS_REFERENCIA):
                self.pontos_px.append((float(x), float(y)))
        else:
            hsv = cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV)
            h, s, v = hsv[y, x]
            faixa = amostrar_faixa(hsv, x, y)
            self.faixas[self.cor] = faixa
            self._carregar_barras(faixa)
            self.salvo = False
            self.aviso = f"pixel clicado: H {h} S {s} V {v}"

    def _salvar(self, resolucao: tuple[int, int]) -> None:
        calib = self.calib or self._calib_provisoria(resolucao)
        if calib is None:
            self.aviso = "nada para salvar: faltam pontos"
            return
        calib.faixas = dict(self.faixas)
        calib.salvar(self.caminho)
        self.calib = calib
        self.salvo = True
        self.aviso = f"salvo em {self.caminho} (cores: {', '.join(sorted(self.faixas)) or 'nenhuma'})"
        print(self.aviso)

    def rodar(self) -> None:
        cv2.namedWindow(JANELA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.setMouseCallback(JANELA, self._mouse)
        quadro = self.fonte.quadro()
        resolucao = (quadro.shape[1], quadro.shape[0])
        fator = min(1.0, 1280 / resolucao[0], 720 / resolucao[1])
        cv2.resizeWindow(JANELA, int(resolucao[0] * fator), int(resolucao[1] * fator))
        if self.calib is not None:
            self.calib.conferir_resolucao(*resolucao)
        barras_criadas = False
        while True:
            if self.congelado is None:
                quadro = self.fonte.quadro()
            else:
                quadro = self.congelado
            if self.clique is not None:
                self._tratar_clique(quadro)
            if self.etapa == "cores" and not barras_criadas:
                self._criar_barras()
                barras_criadas = True
            img = self._desenhar_pontos(quadro) if self.etapa == "pontos" else self._desenhar_cores(quadro)
            cv2.imshow(JANELA, img)
            tecla = cv2.waitKey(10) & 0xFF
            if tecla == TECLA_ESC or cv2.getWindowProperty(JANELA, cv2.WND_PROP_VISIBLE) < 1:
                break
            if tecla == ord("s"):
                self._salvar(resolucao)
            elif tecla == ord("c"):
                self.fonte.abrir_ajustes()
            elif tecla == ord("p"):
                self.congelado = None if self.congelado is not None else quadro.copy()
            elif self.etapa == "pontos":
                if tecla == ord("n") and len(self.pontos_px) < len(PONTOS_REFERENCIA):
                    self.pontos_px.append(None)
                elif tecla == ord("z") and self.pontos_px:
                    self.pontos_px.pop()
                elif tecla == TECLA_ENTER:
                    self._concluir_pontos(resolucao)
            elif ord("1") <= tecla <= ord("9") and tecla - ord("1") < len(self.cores):
                self._trocar_cor(self.cores[tecla - ord("1")])
            elif tecla == ord("v"):
                self.ver_mascara = not self.ver_mascara
        cv2.destroyAllWindows()
        if not self.salvo:
            print("Saiu sem salvar as últimas mudanças (tecla s salva).")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Calibração do campo e das cores.")
    p.add_argument("--config", type=Path, default=Path(__file__).resolve().parents[2] / "config")
    entrada = p.add_mutually_exclusive_group()
    entrada.add_argument("--video", type=Path, help="calibrar sobre um vídeo gravado em vez da câmera")
    entrada.add_argument("--meet", action="store_true", help="calibrar sobre a OBS Virtual Camera")
    p.add_argument("--so-cores", action="store_true", help="mantém os pontos salvos, só ajusta as cores")
    p.add_argument("--cores", default="", help="cores extras separadas por vírgula, ex.: verde,rosa")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    geral = carregar_geral(args.config / "geral.yaml")
    caminho_calibracao = geral.caminho_calibracao_meet if args.meet else geral.caminho_calibracao
    try:
        robos = carregar_robos(args.config / "robos.yaml")
    except ErroConfiguracao as e:
        print(f"Aviso: {e}; sem prévia dos robôs")
        robos = {}
    cores = list(CORES_BASE)
    try:
        cores_id = [c for par in tabela_de_ids(robos) for c in par]
    except ErroCalibracao as e:
        print(f"Erro em robos.yaml: {e}")
        return 2
    extras = cores_id + [c.strip() for c in args.cores.split(",")]
    if caminho_calibracao.exists():
        extras += list(Calibracao.carregar(caminho_calibracao).faixas)
    for c in extras:
        if c and c not in cores:
            cores.append(c)
    fonte = FonteQuadros(geral, args.video, args.meet)
    try:
        calibrador = Calibrador(fonte, caminho_calibracao, args.so_cores, cores, robos, geral.cor.value)
        fonte.abrir()
        calibrador.rodar()
    except (ErroCamera, ErroCalibracao) as e:
        print(f"Erro: {e}")
        return 2
    finally:
        fonte.fechar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
