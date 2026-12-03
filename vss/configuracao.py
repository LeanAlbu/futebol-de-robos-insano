"""Leitura e validação de ``config/geral.yaml`` e ``config/robos.yaml``.

Valores ``null`` são TODOs ainda não medidos e são aceitos; o código que
precisar deles (visão, firmware) é que reclama na hora de usar.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import yaml

from vss.modelos import CorTime

PAPEIS_VALIDOS = {"goleiro", "zagueiro", "atacante"}


class ErroConfiguracao(ValueError):
    """Arquivo de configuração com valor faltando ou inválido."""


@dataclass(frozen=True)
class ConfigCamera:
    indice: int
    backend: str
    largura: int
    altura: int
    fps: int
    altura_montagem_cm: float | None
    fourcc: str = "MJPG"
    exposicao: float | None = None  # None = exposição automática


@dataclass(frozen=True)
class ConfigSerial:
    porta: str | None
    baud: int


@dataclass(frozen=True)
class ConfigMeet:
    indice: int | None = None
    backend: str = "dshow"
    calibracao: str = "calibracao-meet.json"


@dataclass(frozen=True)
class ConfigVisao:
    calibracao: str = "calibracao.json"  # relativo à pasta config/
    corrigir_paralaxe: bool = False
    mostrar_overlay: bool = True


@dataclass(frozen=True)
class ConfigSimulador:
    """Parâmetros do simulador (estimativas; não são medidas do robô real)."""

    escala_px_por_cm: float = 5.0
    ruido_posicao_cm: float = 0.3  # "visão simulada"
    ruido_angulo_graus: float = 1.0
    atraso_quadros: int = 2
    constante_tempo_motor_s: float = 0.08
    atrito_bola_por_s: float = 0.8  # desaceleração exponencial da bola
    restituicao_parede: float = 0.8
    restituicao_robo: float = 0.3
    adversarios: tuple[str, ...] = ("goleiro", "parado")  # parado | goleiro
    semente: int = 0


@dataclass(frozen=True)
class ConfigGeral:
    cor: CorTime
    atacando_para_direita: bool
    papeis: dict[int, str]  # id do robô -> papel
    fps_alvo: int
    camera: ConfigCamera
    serial: ConfigSerial
    visao: ConfigVisao = ConfigVisao()
    simulador: ConfigSimulador = ConfigSimulador()
    pasta: Path = Path("config")  # pasta de onde o arquivo foi lido
    meet: ConfigMeet = ConfigMeet()

    @property
    def caminho_calibracao(self) -> Path:
        return self.pasta / self.visao.calibracao

    @property
    def caminho_calibracao_meet(self) -> Path:
        return self.pasta / self.meet.calibracao


@dataclass(frozen=True)
class ConfigRobo:
    id: int
    rpm: int
    limite_pwm: float
    diametro_roda_cm: float
    distancia_rodas_cm: float
    limite_pwm_corrida: float | None = None
    zona_morta: float | None = None
    inverter_esquerdo: bool = False
    inverter_direito: bool = False
    offset_angulo_graus: float = 0.0
    etiqueta: tuple[str | None, str | None] = (None, None)  # cores de ID (esquerda, direita)
    altura_etiqueta_cm: float | None = None  # usada só na correção de paralaxe
    velocidade_max_roda_cm_s: float | None = None  # medida; None = estimada por rpm e roda
    ganho_v: float | None = None  # controle de posição; None = padrão de GanhosControle
    ganho_w: float | None = None


def _ler_yaml(caminho: Path) -> dict[str, Any]:
    try:
        dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ErroConfiguracao(f"arquivo não encontrado: {caminho}") from e
    if not isinstance(dados, dict):
        raise ErroConfiguracao(f"{caminho}: esperado um mapeamento no topo")
    return dados


def _secao(dados: dict[str, Any], chave: str, origem: str) -> dict[str, Any]:
    valor = dados.get(chave)
    if not isinstance(valor, dict):
        raise ErroConfiguracao(f"{origem}: seção '{chave}' faltando ou inválida")
    return valor


def _montar(cls: type, valores: dict[str, Any], origem: str) -> Any:
    """Cria a dataclass ``cls`` reclamando de chave desconhecida ou faltando."""
    conhecidas = {f.name for f in fields(cls)}
    desconhecidas = set(valores) - conhecidas
    if desconhecidas:
        raise ErroConfiguracao(f"{origem}: chave desconhecida {sorted(desconhecidas)}")
    try:
        return cls(**valores)
    except TypeError as e:
        raise ErroConfiguracao(f"{origem}: {e}") from e


def _montar_simulador(valores: dict[str, Any], origem: str) -> ConfigSimulador:
    valores = dict(valores)
    if "adversarios" in valores:
        valores["adversarios"] = tuple(valores["adversarios"] or ())
        invalidos = set(valores["adversarios"]) - {"parado", "goleiro"}
        if invalidos:
            raise ErroConfiguracao(f"{origem}: adversários {sorted(invalidos)} inválidos (use parado ou goleiro)")
        if len(valores["adversarios"]) > 3:
            raise ErroConfiguracao(f"{origem}: no máximo 3 adversários")
    return _montar(ConfigSimulador, valores, origem)


def carregar_geral(caminho: Path) -> ConfigGeral:
    """Lê ``geral.yaml``."""
    origem = str(caminho)
    dados = _ler_yaml(caminho)
    time = _secao(dados, "time", origem)

    cor_txt = time.get("cor")
    try:
        cor = CorTime(cor_txt)
    except ValueError as e:
        raise ErroConfiguracao(
            f"{origem}: time.cor = {cor_txt!r}, use 'azul' ou 'amarelo'"
        ) from e

    lado = time.get("atacando_para_direita")
    if not isinstance(lado, bool):
        raise ErroConfiguracao(f"{origem}: time.atacando_para_direita deve ser true/false")

    papeis_brutos = time.get("papeis") or {}
    papeis: dict[int, str] = {}
    for id_robo, papel in papeis_brutos.items():
        if not isinstance(id_robo, int) or papel not in PAPEIS_VALIDOS:
            raise ErroConfiguracao(
                f"{origem}: time.papeis {id_robo}: {papel!r} inválido "
                f"(papéis: {sorted(PAPEIS_VALIDOS)})"
            )
        papeis[id_robo] = papel

    loop = _secao(dados, "loop", origem)
    return ConfigGeral(
        cor=cor,
        atacando_para_direita=lado,
        papeis=papeis,
        fps_alvo=int(loop.get("fps_alvo", 60)),
        camera=_montar(ConfigCamera, _secao(dados, "camera", origem), f"{origem} camera"),
        serial=_montar(ConfigSerial, _secao(dados, "serial", origem), f"{origem} serial"),
        visao=_montar(ConfigVisao, dados.get("visao") or {}, f"{origem} visao"),
        simulador=_montar_simulador(dados.get("simulador") or {}, f"{origem} simulador"),
        pasta=caminho.parent,
        meet=_montar(ConfigMeet, dados.get("meet") or {}, f"{origem} meet"),
    )


def carregar_robos(caminho: Path) -> dict[int, ConfigRobo]:
    """Lê ``robos.yaml``, aplicando o bloco ``padrao`` a cada robô."""
    origem = str(caminho)
    dados = _ler_yaml(caminho)
    padrao = dados.get("padrao") or {}
    robos = _secao(dados, "robos", origem)

    resultado: dict[int, ConfigRobo] = {}
    for id_robo, proprios in robos.items():
        if not isinstance(id_robo, int):
            raise ErroConfiguracao(f"{origem}: id de robô {id_robo!r} não é inteiro")
        valores = {**padrao, **(proprios or {}), "id": id_robo}
        if "etiqueta" in valores:
            valores["etiqueta"] = tuple(valores["etiqueta"])
        robo = _montar(ConfigRobo, valores, f"{origem} robô {id_robo}")
        if robo.rpm <= 0:
            raise ErroConfiguracao(f"{origem} robô {id_robo}: rpm deve ser positivo")
        for nome in ("limite_pwm", "limite_pwm_corrida"):
            limite = getattr(robo, nome)
            if limite is not None and not 0.0 < limite <= 1.0:
                raise ErroConfiguracao(f"{origem} robô {id_robo}: {nome} fora de (0, 1]")
        resultado[id_robo] = robo
    return resultado


def carregar(pasta: Path) -> tuple[ConfigGeral, dict[int, ConfigRobo]]:
    """Lê os dois arquivos e confere se os robôs com papel existem em ``robos.yaml``."""
    geral = carregar_geral(pasta / "geral.yaml")
    robos = carregar_robos(pasta / "robos.yaml")
    sem_cadastro = set(geral.papeis) - set(robos)
    if sem_cadastro:
        raise ErroConfiguracao(
            f"geral.yaml: robôs {sorted(sem_cadastro)} têm papel mas não estão em robos.yaml"
        )
    return geral, robos
