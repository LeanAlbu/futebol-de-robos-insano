# VSSS autônomo (UFT)

Time de futebol de robôs da categoria IEEE Very Small Size Soccer, trabalho final de
Visão Computacional (Ciência da Computação, UFT). A câmera filma o campo de cima, o
computador acha a bola e os robôs, decide a jogada e manda a velocidade de cada roda
por rádio. O contexto completo do projeto está em [CLAUDE.md](CLAUDE.md); o estado atual,
as fases que faltam e o que a equipe ainda precisa decidir estão na seção 1 dele.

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

ESC ou fechar a janela encerra. O simulador mostra o campo oficial em cm, os robôs do
time (`time.papeis` em `geral.yaml`), os adversários simulados e o placar. Depois da
autorização do juiz, `j` troca o estado para JOGANDO; `p` para o jogo. Essas teclas mudam
somente o estado, nunca comandam movimento. Em JOGANDO, o goleiro acompanha a previsão
vertical da bola, tira da própria área a bola parada sob sua posse e o atacante se
posiciona atrás dela para conduzi-la ao gol adversário.
Os tempos de cada etapa do loop aparecem no terminal a cada 2 s. Ruído e atraso da visão
simulada, adversários e escala da janela ficam em `geral.yaml`, seção `simulador`.

Teste do controle (aceite da Fase 1, ferramenta de bancada, fora do jogo): clique no
campo e o robô vai até o ponto; `r` recomeça. A cada chegada sai o tempo, o erro e se
oscilou:

```powershell
python -m ferramentas.teste_controle --robo 3
```

| Opção | Valores | Situação |
|---|---|---|
| `--fonte` | `sim`, `camera`, `video` | todas funcionam |
| `--atuador` | `sim`, `serial`, `nenhum` | `sim` (só com `--fonte sim`) e `nenhum`; serial na Fase 4 |
| `--config` | pasta | padrão `config/` |
| `--quadros` | N | encerra depois de N quadros (0 = até fechar) |
| `--video` | arquivo | vídeo para `--fonte video` |
| `--rapido` | | com vídeo, processa sem esperar o tempo real |

## Visão no campo (Fase 2)

Na ordem, com a câmera ligada no notebook:

1. Descobrir o índice da câmera e quais modos dão 60 fps, e preencher `camera` em
   `config/geral.yaml`:
   ```powershell
   python -m ferramentas.sondar_camera
   ```
2. Calibrar: clicar nos pontos pedidos (base das paredes, pontas dos triângulos dos
   cantos, bocas dos gols) e depois clicar na bola para a faixa laranja. `s` salva em
   `config/calibracao.json`. Refazer no local da apresentação; se só a luz mudou,
   use `--so-cores`:
   ```powershell
   python -m vss.visao.calibrar
   ```
3. Ver a bola em cm, ao vivo. Clicar na imagem mostra a posição do ponto em cm; `m`
   mostra a máscara:
   ```powershell
   python main.py --fonte camera --atuador nenhum
   ```
4. Medir o erro (aceite da Fase 2: < 1,5 cm). Coloque a bola em cada marca pintada e
   aperte espaço; a tabela vai para `medicoes/`:
   ```powershell
   python -m ferramentas.medir_bola
   ```
5. Gravar vídeo do campo para trabalhar sem ele (vai para `gravacoes/`, fora do git):
   ```powershell
   python -m ferramentas.gravar_video --segundos 60
   ```
   ```powershell
   python main.py --fonte video --video gravacoes\campo_AAAAMMDD_HHMMSS.avi --atuador nenhum
   ```

As ferramentas de calibração e medição também aceitam `--video arquivo.avi`.

## Robôs na visão (Fase 3)

1. Em `config/robos.yaml`, escreva as cores de ID de cada robô em `etiqueta: [esquerda, direita]`
   (olhando para a frente do robô). Os nomes são livres, mas têm que ser os mesmos da
   calibração. O layout está confirmado; as cores a equipe escolhe quando os robôs
   estiverem prontos.
2. Calibre a cor do time e as cores de ID com os robôs no campo. As teclas 1 a 9 escolhem a
   cor; com tudo calibrado, os robôs aparecem com ID e seta:
   ```powershell
   python -m vss.visao.calibrar --so-cores
   ```
3. Veja tudo ao vivo (`m` alterna entre imagem e as máscaras de bola, time, IDs e adversário):
   ```powershell
   python main.py --fonte camera --atuador nenhum
   ```
4. Aceite (erro de ângulo < 5°, ID estável, nenhuma bola falsa na borda). Repita para cada
   robô; no fim aparece a sugestão de `offset_angulo_graus`:
   ```powershell
   python -m ferramentas.medir_robos --robo 3
   ```

Etiqueta: deixe uma borda preta de pelo menos 5 mm em volta da faixa do time. Dois robôs
encostados emendam as faixas; o detector separa duas ou três faixas emendadas, mas a borda
preta evita o problema.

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
  controle/        cinemática diferencial e ir até o ponto
  visao/           captura, calibração, segmentação HSV, detector, Kalman, overlay
  fontes/          interface Fonte + simulador, câmera e vídeo
  atuadores/       interface Atuador + simulador e nenhum
simulador/         fisica.py (cm), desenho.py, sessao.py; game.py = simulador manual antigo
ferramentas/       sondar_camera, gravar_video, medir_bola, medir_robos, teste_controle
tests/             pytest (inclui imagens e vídeo sintéticos)
docs/              regras, projeto de construção, artigo de referência
```
