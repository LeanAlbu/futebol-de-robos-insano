"""Física do simulador em cm e segundos (CLAUDE.md seção 9). Não usa pygame.

- Campo oficial: 150 x 130, gols 40 x 10 abertos, triângulos de 7 cm nos cantos
- Robô quadrado de 7,5 cm, tração diferencial, motor com atraso de 1ª ordem
- Bola de 4,27 cm com atrito exponencial e quique nas paredes
- Robô só empurra a bola (sem chute): impulso na normal da face que encosta
- Gol quando a bola passa inteira da linha; placar e bola de volta ao centro

O sistema é o da imagem: x para a direita da tela, y para cima.
Simplificações: robô contra robô usa círculos inscritos; robô contra parede
empurra os cantos de volta para dentro, sem girar o robô.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from vss.configuracao import ConfigSimulador
from vss.geometria import CAMPO, Campo, Ponto
from vss.modelos import ComandoRoda, EstadoBola, EstadoJogo, EstadoMundo, EstadoRobo

PAUSA_DEPOIS_DO_GOL_S = 1.0
VELOCIDADE_MAX_BOLA = 400.0  # cm/s, só para não atravessar parede


def poligono_campo(c: Campo = CAMPO) -> list[Ponto]:
    """Contorno interno das paredes: área de jogo, bocas dos gols e triângulos dos cantos."""
    mx, my, t = c.meio_x, c.meio_y, c.triangulo_canto
    yg, xg = c.gol_largura / 2, c.meio_x + c.gol_profundidade
    return [
        (-mx + t, my), (mx - t, my), (mx, my - t), (mx, yg), (xg, yg), (xg, -yg), (mx, -yg),
        (mx, -my + t), (mx - t, -my), (-mx + t, -my), (-mx, -my + t), (-mx, -yg), (-xg, -yg),
        (-xg, yg), (-mx, yg), (-mx, my - t),
    ]


def dentro(p: Ponto, poligono: list[Ponto]) -> bool:
    """Ponto dentro do polígono (raio horizontal, vale para polígono côncavo)."""
    x, y = p
    resultado = False
    n = len(poligono)
    for i in range(n):
        (x1, y1), (x2, y2) = poligono[i], poligono[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            resultado = not resultado
    return resultado


def mais_proximo_no_segmento(p: Ponto, a: Ponto, b: Ponto) -> Ponto:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    comprimento2 = dx * dx + dy * dy
    t = 0.0 if comprimento2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / comprimento2))
    return (ax + t * dx, ay + t * dy)


@dataclass
class RoboSim:
    id: int
    x: float
    y: float
    theta: float
    distancia_rodas: float = 7.0
    v_max_roda: float = 80.0  # cm/s com comando 1,0
    aliado: bool = True
    comportamento: str = "comandado"  # comandado | parado | goleiro
    cmd_esq: float = 0.0  # comando normalizado [-1, 1]
    cmd_dir: float = 0.0
    v_esq: float = 0.0  # velocidade real da roda (cm/s), com o atraso do motor
    v_dir: float = 0.0

    @property
    def v(self) -> float:
        return (self.v_esq + self.v_dir) / 2

    @property
    def w(self) -> float:
        return (self.v_dir - self.v_esq) / self.distancia_rodas

    def cantos(self, meio: float) -> list[Ponto]:
        c, s = math.cos(self.theta), math.sin(self.theta)
        return [(self.x + c * a - s * b, self.y + s * a + c * b) for a, b in ((meio, meio), (-meio, meio), (-meio, -meio), (meio, -meio))]

    def estado(self) -> EstadoRobo:
        c, s = math.cos(self.theta), math.sin(self.theta)
        return EstadoRobo(self.id, self.x, self.y, self.theta, self.v * c, self.v * s, self.w)


@dataclass
class BolaSim:
    x: float = 0.0
    y: float = 0.0
    vx: float = 0.0
    vy: float = 0.0


@dataclass
class MundoSimulado:
    config: ConfigSimulador
    robos: list[RoboSim]
    atacando_para_direita: bool = True
    campo: Campo = CAMPO
    subpassos: int = 4
    bola: BolaSim = field(default_factory=BolaSim)
    t: float = 0.0
    placar: dict[str, int] = field(default_factory=lambda: {"nos": 0, "eles": 0})
    pausa_ate: float = 0.0
    estado_jogo: EstadoJogo = field(default_factory=EstadoJogo)

    def __post_init__(self) -> None:
        self.poligono = poligono_campo(self.campo)
        self.segmentos = [(self.poligono[i], self.poligono[(i + 1) % len(self.poligono)]) for i in range(len(self.poligono))]
        self._controles: dict[int, object] = {}

    # --- comandos -------------------------------------------------------------

    def robo(self, id_robo: int) -> RoboSim | None:
        return next((r for r in self.robos if r.id == id_robo and r.aliado), None)

    def aplicar(self, comandos: Iterable[ComandoRoda]) -> None:
        for c in comandos:
            r = self.robo(c.id)
            if r is not None and r.comportamento == "comandado":
                r.cmd_esq, r.cmd_dir = c.v_esq, c.v_dir

    def _comportamentos(self) -> None:
        """Adversários simples: parado, ou goleiro seguindo o y da bola na frente do gol."""
        from vss.controle.ir_para_pose import IrParaPose

        lado_gol_deles = 1 if self.atacando_para_direita else -1
        for r in self.robos:
            if r.comportamento == "parado":
                r.cmd_esq = r.cmd_dir = 0.0
            elif r.comportamento == "goleiro":
                ctrl = self._controles.setdefault(r.id if r.aliado else -100 + r.id, IrParaPose(r.distancia_rodas, r.v_max_roda))
                lado = lado_gol_deles if not r.aliado else -lado_gol_deles
                limite = self.campo.gol_largura / 2 - 3
                alvo = (lado * (self.campo.meio_x - 8), max(-limite, min(limite, self.bola.y)))
                r.cmd_esq, r.cmd_dir = ctrl.comando(r.estado(), alvo)

    # --- passo ----------------------------------------------------------------

    def passo(self, dt: float) -> None:
        self._comportamentos()
        h = dt / self.subpassos
        for _ in range(self.subpassos):
            self._mover_robos(h)
            self._mover_bola(h)
        self.t += dt
        self._conferir_gol()

    def _mover_robos(self, h: float) -> None:
        tau = self.config.constante_tempo_motor_s
        a = 1.0 if tau <= 0 else 1 - math.exp(-h / tau)
        for r in self.robos:
            r.v_esq += a * (r.cmd_esq * r.v_max_roda - r.v_esq)
            r.v_dir += a * (r.cmd_dir * r.v_max_roda - r.v_dir)
            v, w = r.v, r.w
            r.x += v * math.cos(r.theta + w * h / 2) * h
            r.y += v * math.sin(r.theta + w * h / 2) * h
            r.theta = math.atan2(math.sin(r.theta + w * h), math.cos(r.theta + w * h))
            self._robo_na_parede(r)
        self._robos_entre_si()

    def _robo_na_parede(self, r: RoboSim) -> None:
        for _ in range(2):
            maior, correcao = 0.0, (0.0, 0.0)
            for canto in r.cantos(self.campo.robo_lado / 2):
                if dentro(canto, self.poligono):
                    continue
                q = min((mais_proximo_no_segmento(canto, a, b) for a, b in self.segmentos),
                        key=lambda q: (q[0] - canto[0]) ** 2 + (q[1] - canto[1]) ** 2)
                d = math.hypot(q[0] - canto[0], q[1] - canto[1])
                if d > maior:
                    maior, correcao = d, (q[0] - canto[0], q[1] - canto[1])
            if maior == 0:
                return
            fator = (maior + 0.01) / maior
            r.x += correcao[0] * fator
            r.y += correcao[1] * fator

    def _robos_entre_si(self) -> None:
        minimo = self.campo.robo_lado
        for i, a in enumerate(self.robos):
            for b in self.robos[i + 1:]:
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy)
                if 0 < d < minimo:
                    k = (minimo - d) / (2 * d)
                    a.x -= dx * k
                    a.y -= dy * k
                    b.x += dx * k
                    b.y += dy * k

    def _mover_bola(self, h: float) -> None:
        b = self.bola
        if self.t < self.pausa_ate:
            return
        b.x += b.vx * h
        b.y += b.vy * h
        amortecimento = math.exp(-self.config.atrito_bola_por_s * h)
        b.vx *= amortecimento
        b.vy *= amortecimento
        if math.hypot(b.vx, b.vy) < 0.5:
            b.vx = b.vy = 0.0
        self._bola_na_parede()
        for r in self.robos:
            self._bola_no_robo(r)
        rapidez = math.hypot(b.vx, b.vy)
        if rapidez > VELOCIDADE_MAX_BOLA:
            b.vx *= VELOCIDADE_MAX_BOLA / rapidez
            b.vy *= VELOCIDADE_MAX_BOLA / rapidez

    def _bola_na_parede(self) -> None:
        b, raio, e = self.bola, self.campo.bola_diametro / 2, self.config.restituicao_parede
        for a, c in self.segmentos:
            q = mais_proximo_no_segmento((b.x, b.y), a, c)
            dx, dy = b.x - q[0], b.y - q[1]
            d = math.hypot(dx, dy)
            if 0 < d < raio:
                nx, ny = dx / d, dy / d
                b.x, b.y = q[0] + nx * raio, q[1] + ny * raio
                vn = b.vx * nx + b.vy * ny
                if vn < 0:
                    b.vx -= (1 + e) * vn * nx
                    b.vy -= (1 + e) * vn * ny

    def _bola_no_robo(self, r: RoboSim) -> None:
        """Bola contra o quadrado do robô: só a componente normal, robô de massa infinita."""
        b, raio, meio = self.bola, self.campo.bola_diametro / 2, self.campo.robo_lado / 2
        c, s = math.cos(r.theta), math.sin(r.theta)
        lx = c * (b.x - r.x) + s * (b.y - r.y)  # bola no sistema do robô
        ly = -s * (b.x - r.x) + c * (b.y - r.y)
        qx, qy = max(-meio, min(meio, lx)), max(-meio, min(meio, ly))
        dx, dy = lx - qx, ly - qy
        d = math.hypot(dx, dy)
        if d >= raio:
            return
        if d == 0:  # centro da bola dentro do robô: sai pela face mais próxima
            if meio - abs(lx) < meio - abs(ly):
                dx, dy, d = math.copysign(1, lx), 0.0, 1.0
                qx = math.copysign(meio, lx)
            else:
                dx, dy, d = 0.0, math.copysign(1, ly), 1.0
                qy = math.copysign(meio, ly)
        nlx, nly = dx / d, dy / d
        nx, ny = c * nlx - s * nly, s * nlx + c * nly
        cx, cy = r.x + c * qx - s * qy, r.y + s * qx + c * qy  # ponto de contato
        b.x, b.y = cx + nx * raio, cy + ny * raio
        v, w = r.v, r.w
        vrx = v * c - w * (cy - r.y)  # velocidade do robô no ponto de contato
        vry = v * s + w * (cx - r.x)
        vn = (b.vx - vrx) * nx + (b.vy - vry) * ny
        if vn < 0:
            k = (1 + self.config.restituicao_robo) * vn
            b.vx -= k * nx
            b.vy -= k * ny

    def _conferir_gol(self) -> None:
        if self.t < self.pausa_ate:
            return
        if self.pausa_ate:  # fim da pausa depois do gol: bola no centro
            self.pausa_ate = 0.0
            self.bola = BolaSim()
            return
        raio = self.campo.bola_diametro / 2
        if self.bola.x - raio > self.campo.meio_x:
            lado = "direita"
        elif self.bola.x + raio < -self.campo.meio_x:
            lado = "esquerda"
        else:
            return
        nosso_gol_marcado = (lado == "direita") == self.atacando_para_direita
        self.placar["nos" if nosso_gol_marcado else "eles"] += 1
        self.bola.vx = self.bola.vy = 0.0
        self.pausa_ate = self.t + PAUSA_DEPOIS_DO_GOL_S

    # --- leitura --------------------------------------------------------------

    def estado_real(self) -> EstadoMundo:
        b = self.bola
        return EstadoMundo(
            t=self.t,
            bola=EstadoBola(b.x, b.y, b.vx, b.vy, visivel=True, t=self.t),
            aliados={r.id: r.estado() for r in self.robos if r.aliado},
            adversarios=[r.estado() for r in self.robos if not r.aliado],
            estado_jogo=self.estado_jogo,
        )


def montar_mundo(
    config: ConfigSimulador,
    aliados: dict[int, tuple[str, float, float]],
    atacando_para_direita: bool = True,
    campo: Campo = CAMPO,
) -> MundoSimulado:
    """Mundo com os aliados ``{id: (papel, distância entre rodas, v_max da roda)}`` e os
    adversários de ``config.adversarios``, nas posições iniciais de cada papel."""
    s = 1 if atacando_para_direita else -1
    frente = 0.0 if atacando_para_direita else math.pi
    inicio = {"goleiro": (-s * (campo.meio_x - 8), 0.0, math.pi / 2), "zagueiro": (-s * 40.0, -15.0, frente)}
    robos = []
    for k, (id_robo, (papel, l, vmax)) in enumerate(sorted(aliados.items())):
        x, y, th = inicio.get(papel, (-s * 20.0, 15.0 * (k % 2 * 2 - 1), frente))
        robos.append(RoboSim(id_robo, x, y, th, l, vmax, aliado=True))
    posicoes_adv = [(s * 25.0, 20.0), (s * 30.0, -25.0), (s * 45.0, 0.0)]
    for k, comportamento in enumerate(config.adversarios):
        if comportamento == "goleiro":
            x, y, th = s * (campo.meio_x - 8), 0.0, math.pi / 2
        else:
            x, y = posicoes_adv[k]
            th = frente + math.pi
        robos.append(RoboSim(k + 1, x, y, th, aliado=False, comportamento=comportamento))
    return MundoSimulado(config, robos, atacando_para_direita, campo)
