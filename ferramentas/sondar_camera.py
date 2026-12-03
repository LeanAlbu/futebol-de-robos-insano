"""Lista as câmeras e mede o fps real de cada modo em MJPG.

    python -m ferramentas.sondar_camera [--backend dshow|msmf] [--max-indice 4]

Só lê quadros na memória para medir; não grava nem mostra imagem nenhuma.
Use o resultado para preencher ``camera`` em ``config/geral.yaml``.
"""

from __future__ import annotations

import argparse
import time

import cv2

from vss.visao.captura import BACKENDS, fourcc_texto

MODOS = [(640, 480), (1280, 720), (1920, 1080)]


def medir_modo(indice: int, backend: int, largura: int, altura: int, quadros: int) -> str:
    cap = cv2.VideoCapture(indice, backend)
    if not cap.isOpened():
        return "não abriu"
    try:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, largura)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, altura)
        cap.set(cv2.CAP_PROP_FPS, 60)
        real = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        fps_declarado = cap.get(cv2.CAP_PROP_FPS)
        formato = fourcc_texto(cap.get(cv2.CAP_PROP_FOURCC))
        for _ in range(15):  # deixa a câmera estabilizar
            cap.read()
        ok = 0
        t0 = time.perf_counter()
        for _ in range(quadros):
            ok += cap.read()[0]
        fps_medido = ok / (time.perf_counter() - t0)
        return (
            f"{real[0]}x{real[1]} {formato}  declarado {fps_declarado:.0f} fps  "
            f"medido {fps_medido:.1f} fps  ({ok}/{quadros} quadros)"
        )
    finally:
        cap.release()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--backend", choices=sorted(BACKENDS), default="dshow")
    p.add_argument("--max-indice", type=int, default=4)
    p.add_argument("--quadros", type=int, default=120)
    p.add_argument("--meet", action="store_true", help="lista as entradas sem tentar forçar MJPG")
    args = p.parse_args()
    backend = BACKENDS[args.backend]

    achou = False
    for indice in range(args.max_indice + 1):
        cap = cv2.VideoCapture(indice, backend)
        aberta = cap.isOpened()
        if args.meet and aberta:
            ok, quadro = cap.read()
            if ok:
                altura, largura = quadro.shape[:2]
                print(f"Índice {indice} ({args.backend}): {largura}x{altura}")
                achou = True
        cap.release()
        if args.meet:
            continue
        if not aberta:
            continue
        achou = True
        print(f"\nCâmera índice {indice} ({args.backend}):")
        for largura, altura in MODOS:
            print(f"  pedido {largura}x{altura} @ 60: {medir_modo(indice, backend, largura, altura, args.quadros)}")
    if not achou:
        print(f"Nenhuma câmera encontrada nos índices 0..{args.max_indice} com {args.backend}.")


if __name__ == "__main__":
    main()
