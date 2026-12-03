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

## Jogar com a imagem do Google Meet

O notebook recebe o vídeo e roda a visão e a estratégia. A base ESP32 fica ligada
ao notebook por USB e precisa estar no alcance de rádio do robô. O robô recebe
por ESP-NOW as velocidades das duas rodas.

### 1. Receber e calibrar a imagem

1. No Meet, fixe a imagem da webcam do campo. No OBS, use **Captura de janela**
   para o navegador e recorte até ficar só o vídeo. Mantenha visíveis o campo
   inteiro, os dois gols e as etiquetas do topo dos robôs. Mantenha o recorte,
   a resolução e o zoom fixos durante o jogo.
   [Google Meet](https://support.google.com/meet/answer/13584351?hl=pt-BR)
   · [Captura de janela no OBS](https://obsproject.com/kb/window-capture-sources)
2. Clique em **Iniciar câmera virtual** no OBS. Liste as entradas abaixo e coloque
   o índice da OBS Virtual Camera em `meet.indice` de `config/geral.yaml`.
   Se houver dúvida, compare a lista com a câmera virtual ligada e desligada.
   [Câmera virtual do OBS](https://obsproject.com/kb/virtual-camera-guide)
   ```powershell
   python -m ferramentas.sondar_camera --meet
   ```
3. Ajuste a cor do seu time, o lado de ataque e os IDs em `time` no mesmo YAML.
   Com um único robô de linha, deixe apenas o ID dele como `atacante` em
   `time.papeis`. Preencha em `config/robos.yaml` as duas cores físicas da
   etiqueta de cada robô. Calibre os pontos pedidos, a bola, as cores do time
   e as cores das etiquetas. Pressione `s` para salvar `config/calibracao-meet.json`.
   ```powershell
   python -m vss.visao.calibrar --meet
   python main.py --fonte meet --atuador nenhum
   ```
   Confira se a janela mostra a bola, o ID e a seta apontando para a frente
   do robô. Se o enquadramento mudar, refaça a calibração.

### 2. Gravar a base e o robô

1. No Arduino IDE, use **ESP32C3 Dev Module**, com o core Espressif **3.x**.
   Para a base ligada por USB, ative **USB CDC On Boot**. Defina
   `CANAL_ESPNOW_TODO` em `firmware/base/base.ino`, grave e abra o monitor
   serial a 115200. Reinicie a base e copie o **MAC da base (STA)**.
2. Em `firmware/robo/robo.ino`, preencha `MAC_BASE` com os seis bytes em
   hexadecimal, `CANAL_ESPNOW` com o mesmo canal da base, `ID_ROBO` com o
   ID em `time.papeis` e `LIMITE_PWM_PCT` com `limite_pwm` do robô vezes 100
   (por exemplo, `0.50` vira `50`). Grave o sketch em cada robô com seu ID.
3. Feche o monitor serial e configure `serial.porta` com a porta USB da
   **base**, como `COM3`. Na bancada com as rodas suspensas, confirme que
   ambas giram para a frente no teste de avanço. Ajuste
   `INVERTER_ESQUERDO` ou `INVERTER_DIREITO` no sketch do robô se necessário.
   ```powershell
   python -m ferramentas.teste_motores --porta COM3 --robo 3 --velocidade 0.25 --duracao 0.5 --executar
   ```

### 3. Rodar o jogo

```powershell
python main.py --fonte meet --atuador serial
```

Na janela de visão, o jogo começa parado. Após a autorização do juiz, pressione
`j` para iniciar, `p` para parar e `Esc` para sair. Sem detecção da bola ou da
etiqueta no quadro atual, o comando correspondente fica em zero. Quadros do
campo repetidos por 250 ms pausam o jogo e exigem novo `j` após o vídeo voltar.
Se o robô ficar 100 ms sem um pacote válido da base, ele para.

A latência mostrada na janela começa na captura pelo OpenCV. A transmissão da
webcam, o Meet e o OBS adicionam atraso antes dessa medição. Valide o movimento
no campo com a chamada real antes da partida.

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
| `--fonte` | `sim`, `camera`, `video`, `meet` | `meet` lê a câmera virtual do OBS |
| `--atuador` | `sim`, `serial`, `nenhum` | `sim` com fonte `sim`; `serial` com fonte `camera` ou `meet` |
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
