"""Grava o campo com a câmera de geral.yaml, para desenvolver a visão sem o campo.

    python -m ferramentas.gravar_video [--saida gravacoes/campo.avi] [--segundos 30]

Grava em MJPG (.avi) na resolução da câmera e salva o instante de cada quadro
num .csv ao lado, que a FonteVideo usa como relógio. Esc ou q para.
"""

from __future__ import annotations

import argparse
import csv
import logging
from datetime import datetime
from pathlib import Path

import cv2

from vss.configuracao import carregar_geral
from vss.visao.captura import Captura, ErroCamera, abrir_camera
from vss.visao.overlay import escrever

RAIZ = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, default=RAIZ / "config")
    p.add_argument("--saida", type=Path)
    p.add_argument("--segundos", type=float, default=0, help="0 = até apertar Esc")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    geral = carregar_geral(args.config / "geral.yaml")
    saida = args.saida or RAIZ / "gravacoes" / f"campo_{datetime.now():%Y%m%d_%H%M%S}.avi"
    saida.parent.mkdir(parents=True, exist_ok=True)

    try:
        captura = Captura(abrir_camera(geral.camera)).iniciar()
    except ErroCamera as e:
        print(f"Erro: {e}")
        return 2
    try:
        primeiro = captura.proximo(0)
        if primeiro is None:
            print(f"Erro: {captura.erro or 'a câmera não mandou quadros'}")
            return 2
        altura, largura = primeiro[2].shape[:2]
        gravador = cv2.VideoWriter(str(saida), cv2.VideoWriter_fourcc(*"MJPG"), geral.camera.fps, (largura, altura))
        if not gravador.isOpened():
            print(f"Erro: não consegui criar {saida}")
            return 2

        n_ultimo, t0, gravados, perdidos = primeiro[0] - 1, primeiro[1], 0, 0
        with open(saida.with_suffix(".csv"), "w", newline="", encoding="utf-8") as arq:
            tabela = csv.writer(arq)
            tabela.writerow(["quadro", "t_s"])
            while True:
                r = captura.proximo(n_ultimo)
                if r is None:
                    print(f"Captura parou: {captura.erro or 'sem quadros'}")
                    break
                n, t, quadro = r
                perdidos += n - n_ultimo - 1
                n_ultimo = n
                gravador.write(quadro)
                tabela.writerow([gravados, f"{t - t0:.6f}"])
                gravados += 1
                duracao = t - t0
                if gravados % 2 == 0:  # prévia a cada 2 quadros para não atrasar a gravação
                    previa = cv2.resize(quadro, (640, int(640 * altura / largura)))
                    escrever(previa, [f"GRAVANDO {duracao:5.1f} s  {gravados} quadros  captura {captura.fps:4.1f} fps",
                                      f"perdidos {perdidos} | Esc para"])
                    cv2.imshow("gravar_video", previa)
                    if cv2.pollKey() & 0xFF in (27, ord("q")):  # waitKey(1) segura ~15 ms no Windows
                        break
                if args.segundos and duracao >= args.segundos:
                    break
        gravador.release()
    finally:
        captura.parar()
        cv2.destroyAllWindows()

    print(f"Gravado: {saida} ({largura}x{altura}, {gravados} quadros em {duracao:.1f} s, "
          f"{gravados / max(duracao, 1e-9):.1f} fps, {perdidos} perdidos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
