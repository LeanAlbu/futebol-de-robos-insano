import os
from pathlib import Path

import pytest

import main
from vss.atuadores.base import Atuador
from vss.configuracao import carregar
from vss.fontes.base import Fonte
from vss.modelos import EstadoBola, EstadoJogo, EstadoMundo

PASTA_CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.mark.parametrize(
    ("argv", "trecho"),
    [
        (["--fonte", "camera", "--atuador", "serial"], "Fonte 'camera' ainda não implementado (Fase 2)"),
        (["--fonte", "video"], "Fonte 'video' ainda não implementado"),
        (["--atuador", "serial"], "Atuador 'serial' ainda não implementado (Fase 4)"),
        (["--atuador", "nenhum"], "Atuador 'nenhum' ainda não implementado"),
    ],
)
def test_opcoes_nao_implementadas_saem_com_mensagem(argv, trecho, capsys):
    assert main.main(argv) == 2
    assert trecho in capsys.readouterr().err


def test_atuador_sim_exige_fonte_sim(monkeypatch):
    # finge que a câmera já existe: a combinação camera + atuador sim continua proibida
    monkeypatch.delitem(main.NAO_IMPLEMENTADO, ("fonte", "camera"))
    args = main.criar_parser().parse_args(["--fonte", "camera", "--atuador", "sim"])
    assert main.validar(args) == "O atuador 'sim' só funciona com a fonte 'sim'."


def test_opcao_inexistente_e_rejeitada_pelo_argparse():
    with pytest.raises(SystemExit):
        main.criar_parser().parse_args(["--fonte", "teclado"])


class FonteFalsa(Fonte):
    def __init__(self, n: int) -> None:
        self.n = n
        self.aberta = self.fechada = False

    def abrir(self):
        self.aberta = True

    def ler(self):
        if self.n == 0:
            return None
        self.n -= 1
        return EstadoMundo(0.0, EstadoBola(10.0, 0.0), {}, [], EstadoJogo())

    def fechar(self):
        self.fechada = True


class AtuadorFalso(Atuador):
    def __init__(self) -> None:
        self.enviados = []

    def enviar(self, comandos):
        self.enviados.append(list(comandos))


def test_loop_em_parado_so_manda_zero_e_para_no_fim():
    geral, _ = carregar(PASTA_CONFIG)
    fonte, atuador = FonteFalsa(5), AtuadorFalso()
    assert main.rodar(fonte, atuador, geral) == 5
    assert fonte.aberta and fonte.fechada
    assert len(atuador.enviados) == 6  # 5 quadros + parar() no fim
    for pacote in atuador.enviados:
        assert sorted(c.id for c in pacote) == sorted(geral.papeis)
        assert all(c.v_esq == 0.0 and c.v_dir == 0.0 for c in pacote)


def test_loop_respeita_max_quadros():
    geral, _ = carregar(PASTA_CONFIG)
    assert main.rodar(FonteFalsa(100), AtuadorFalso(), geral, max_quadros=7) == 7


def test_simulador_abre_e_roda_sem_janela(monkeypatch):
    # critério de aceite da Fase 0, sem abrir janela de verdade
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    assert os.environ["SDL_VIDEODRIVER"] == "dummy"
    assert main.main(["--fonte", "sim", "--atuador", "sim", "--quadros", "30"]) == 0
