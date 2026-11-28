"""Mede o erro da posição da bola nas marcas pintadas do campo (aceite da Fase 2).

    python -m ferramentas.medir_bola [--video ARQ] [--quadros 30]

Para cada marca: coloque a bola em cima, espere parar e aperte espaço. O
programa junta N detecções e compara a média com a posição real da marca.
n pula a marca, Esc encerra. No fim imprime a tabela e salva um CSV em
medicoes/. As marcas não entram na calibração (que usa as paredes e os gols),
então o erro medido aqui é honesto.
"""

from __future__ import annotations

import argparse
import csv
import logging
import math
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np

from vss.configuracao import carregar
from vss.fontes.camera import FonteCamera
from vss.fontes.video import FonteVideo
from vss.fontes.visao import FonteComVisao
from vss.geometria import CAMPO, Campo, Ponto
from vss.visao.calibracao import ErroCalibracao
from vss.visao.captura import ErroCamera

RAIZ = Path(__file__).resolve().parents[1]
LIMITE_ACEITE_CM = 1.5


def marcas(c: Campo = CAMPO) -> list[tuple[str, Ponto]]:
    """Marcas pintadas, no sistema da imagem (x para a direita, y para cima)."""
    xm = c.meio_x - c.marca_da_linha_do_gol  # 37,5
    ybl = c.meio_y - c.marca_bl_da_parede  # 40
    d = c.circulo_bl_dx
    lista: list[tuple[str, Ponto]] = [("centro do campo", (0.0, 0.0))]
    for lado, s in (("esquerda", -1), ("direita", 1)):
        lista.append((f"cruz de penalti da {lado}", (s * xm, 0.0)))
    for vert, sy in (("de cima", 1), ("de baixo", -1)):
        for lado, sx in (("esquerda", -1), ("direita", 1)):
            lista.append((f"cruz de bola livre {vert} a {lado}", (sx * xm, sy * ybl)))
            lista.append((f"circulo de bola livre {vert} a {lado}, lado de fora", (sx * (xm + d), sy * ybl)))
            lista.append((f"circulo de bola livre {vert} a {lado}, lado do meio", (sx * (xm - d), sy * ybl)))
    return lista


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, default=RAIZ / "config")
    p.add_argument("--video", type=Path)
    p.add_argument("--quadros", type=int, default=30, help="detecções por marca")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    geral, robos = carregar(args.config)
    geral = replace(geral, visao=replace(geral.visao, mostrar_overlay=True))
    # com os robôs ligados, a lateral laranja do chassi não vira bola durante a medição
    fonte: FonteComVisao = FonteVideo(geral, args.video, robos=robos) if args.video else FonteCamera(geral, robos)
    lista = marcas()
    resultados: list[dict] = []
    fps: list[float] = []
    visao_ms: list[float] = []
    try:
        with fonte:
            i, amostras, coletando = 0, [], False
            while i < len(lista):
                nome, real = lista[i]
                estado_txt = f"coletando {len(amostras)}/{args.quadros}" if coletando else "espaco mede | n pula | Esc sai"
                fonte.textos_extra = [f"MARCA {i + 1}/{len(lista)}: {nome} ({real[0]:+.1f}, {real[1]:+.1f}) cm", estado_txt]
                if fonte.ler() is None:
                    break
                r = fonte.ultimo_resultado
                fps.append(fonte.fps_processamento)
                visao_ms.append(sum(r.tempos_ms.values()))
                tecla = fonte.ultima_tecla
                if coletando:
                    if r.escolhido is not None:
                        amostras.append(r.escolhido.cm)  # detecção crua, sem o filtro de Kalman
                    if len(amostras) >= args.quadros:
                        m = np.mean(amostras, axis=0)
                        dp = np.std(amostras, axis=0)
                        erro = math.hypot(m[0] - real[0], m[1] - real[1])
                        resultados.append({"marca": nome, "real_x": real[0], "real_y": real[1],
                                           "medido_x": round(m[0], 2), "medido_y": round(m[1], 2),
                                           "desvio_cm": round(float(np.hypot(*dp)), 3), "erro_cm": round(erro, 2)})
                        print(f"{nome:50s} erro {erro:5.2f} cm")
                        i, amostras, coletando = i + 1, [], False
                elif tecla == ord(" "):
                    coletando, amostras = True, []
                elif tecla == ord("n"):
                    i += 1
    except (ErroCamera, ErroCalibracao) as e:
        print(f"Erro: {e}")
        return 2

    if not resultados:
        print("Nenhuma marca medida.")
        return 1
    erros = [r["erro_cm"] for r in resultados]
    saida = RAIZ / "medicoes" / f"erro_bola_{datetime.now():%Y%m%d_%H%M%S}.csv"
    saida.parent.mkdir(exist_ok=True)
    with open(saida, "w", newline="", encoding="utf-8") as arq:
        w = csv.DictWriter(arq, fieldnames=list(resultados[0]))
        w.writeheader()
        w.writerows(resultados)

    fps_validos = [f for f in fps if f > 0]
    print(f"\n{len(resultados)} marcas | erro médio {np.mean(erros):.2f} cm | máximo {max(erros):.2f} cm "
          f"| aceite (< {LIMITE_ACEITE_CM} cm): {'OK' if max(erros) < LIMITE_ACEITE_CM else 'NAO'}")
    print(f"processamento médio {np.mean(fps_validos):.1f} fps | visão {np.mean(visao_ms):.1f} ms/quadro"
          f" | paralaxe {'ligada' if geral.visao.corrigir_paralaxe else 'desligada'}")
    print(f"CSV: {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
