# VSSS autônomo (UFT)

Time de futebol de robôs da categoria IEEE Very Small Size Soccer, trabalho final de
Visão Computacional (Ciência da Computação, UFT). A câmera filma o campo de cima, o
computador acha a bola e os robôs, decide a jogada e manda a velocidade de cada roda
por rádio. O contexto completo do projeto está em [CLAUDE.md](CLAUDE.md).

## Instalação (Windows, Python 3.11 ou mais novo)

Na pasta do projeto, no PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Se o PowerShell não deixar rodar o `Activate.ps1`, pule a ativação e use o Python da
venv direto, por exemplo `.\.venv\Scripts\python.exe main.py`.

## Rodar

```powershell
python main.py --fonte sim --atuador sim
```

ESC ou fechar a janela encerra. Na Fase 0 a janela mostra o campo antigo, o jogo fica
em PARADO e todos os comandos de roda são zero; os tempos de cada etapa do loop
aparecem no terminal a cada 2 s.

| Opção | Valores | Situação |
|---|---|---|
| `--fonte` | `sim`, `camera`, `video` | só `sim` (câmera e vídeo na Fase 2) |
| `--atuador` | `sim`, `serial`, `nenhum` | só `sim` (serial na Fase 4) |
| `--config` | pasta | padrão `config/` |
| `--quadros` | N | encerra depois de N quadros (0 = até fechar) |

O `main.py` não tem nenhum controle manual de robô (regra da competição).

Simulador manual antigo, controlado pelo teclado, mantido só para comparação:

```powershell
python -m simulador.game
```

## Testes

```powershell
python -m pytest
```

## Configuração

- `config/geral.yaml`: cor do time (azul ou amarelo), lado de ataque, papéis dos robôs,
  câmera e porta serial. Muda de partida para partida: edite aqui, não no código.
- `config/robos.yaml`: rpm, limite de PWM, roda e calibração de cada robô.

Itens marcados com `TODO` ainda precisam ser medidos pela equipe (lista na seção 12 do
CLAUDE.md).

## Estrutura

```
main.py            loop: fonte -> referência do time -> decisão -> atuador
config/            geral.yaml, robos.yaml
vss/
  modelos.py       EstadoMundo, EstadoRobo, EstadoBola, ComandoRoda, estado do jogo
  geometria.py     campo oficial, ângulos, lado de ataque, cm <-> pixel de desenho
  configuracao.py  leitura e validação dos YAML
  fontes/          interface Fonte + simulador
  atuadores/       interface Atuador + simulador
simulador/         simulador pygame (antigo, manual) + sessao.py usada pelo main.py
tests/             pytest
docs/              regras, projeto de construção, artigo de referência
```
