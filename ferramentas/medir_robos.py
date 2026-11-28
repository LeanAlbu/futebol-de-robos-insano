"""Aceite da Fase 3: ângulo, estabilidade do ID e bola falsa na borda.

    python -m ferramentas.medir_robos --robo 3 [--video ARQ] [--quadros 60]

Etapa 1, poses: coloque o robô ``--robo`` na marca pedida, com a frente na
    direção pedida (alinhe a lateral do robô com a linha pintada) e aperte
    espaço. Mede a taxa de detecção, trocas de ID, ângulo médio, erro e desvio.
Etapa 2, borda: tire a bola do campo, aperte espaço, passe o robô encostado nas
    paredes e nos cantos e aperte espaço de novo. Conta os quadros com candidato
    a bola (bola falsa) e a taxa de detecção do robô.
n pula, Esc encerra. Direções no sistema da imagem: direita = +x, cima = +y.
No fim sugere o offset_angulo_graus do robô e salva um CSV em medicoes/.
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
from vss.geometria import Ponto, diferenca_angular, distancia
from vss.visao.calibracao import ErroCalibracao
from vss.visao.captura import ErroCamera

RAIZ = Path(__file__).resolve().parents[1]
LIMITE_ANGULO_GRAUS = 5.0

POSES: list[tuple[str, Ponto, float]] = [
    ("centro, frente para o gol da direita", (0.0, 0.0), 0.0),
    ("centro, frente para cima", (0.0, 0.0), 90.0),
    ("centro, frente para o gol da esquerda", (0.0, 0.0), 180.0),
    ("centro, frente para baixo", (0.0, 0.0), -90.0),
    ("cruz de bola livre de cima a direita, frente para a direita", (37.5, 40.0), 0.0),
    ("cruz de bola livre de baixo a esquerda, frente para cima", (-37.5, -40.0), 90.0),
    ("cruz de penalti da direita, frente para a esquerda", (37.5, 0.0), 180.0),
    ("cruz de penalti da esquerda, frente para baixo", (-37.5, 0.0), -90.0),
]


def media_circular(angulos: list[float]) -> tuple[float, float]:
    """Média e desvio circulares (rad)."""
    s, c = float(np.mean(np.sin(angulos))), float(np.mean(np.cos(angulos)))
    r = min(math.hypot(s, c), 1.0)
    return math.atan2(s, c), math.sqrt(-2 * math.log(r)) if r > 0 else math.pi


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", type=Path, default=RAIZ / "config")
    p.add_argument("--robo", type=int, required=True, help="id do robô colocado nas poses")
    p.add_argument("--video", type=Path)
    p.add_argument("--quadros", type=int, default=60, help="quadros por pose")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    geral, robos = carregar(args.config)
    if args.robo not in robos:
        print(f"Robô {args.robo} não está em robos.yaml")
        return 2
    geral = replace(geral, visao=replace(geral.visao, mostrar_overlay=True))
    fonte: FonteComVisao = FonteVideo(geral, args.video, robos=robos) if args.video else FonteCamera(geral, robos)

    poses: list[dict] = []
    borda = {"quadros": 0, "bola_falsa": 0, "robo_visto": 0}
    try:
        with fonte:
            if fonte.processador.detector_robos is None:
                print(f"Visão dos robôs desligada: {fonte.processador.motivo_sem_robos}")
                return 2
            i, coletando, amostras = 0, False, []
            etapa_borda, medindo_borda = False, False
            while True:
                if not etapa_borda and i >= len(POSES):
                    etapa_borda = True
                if etapa_borda:
                    fonte.textos_extra = [
                        "BORDA: sem bola no campo. Espaco comeca/para; passe o robo pelas paredes e cantos",
                        f"{'MEDINDO' if medindo_borda else 'parado'} | quadros {borda['quadros']} | "
                        f"bola falsa {borda['bola_falsa']} | robo visto {borda['robo_visto']} | Esc termina",
                    ]
                else:
                    nome, alvo, graus = POSES[i]
                    fonte.textos_extra = [
                        f"POSE {i + 1}/{len(POSES)}: robo {args.robo} na {nome} ({graus:+.0f} graus)",
                        f"coletando {len(amostras)}/{args.quadros}" if coletando else "espaco mede | n pula | Esc sai",
                    ]
                if fonte.ler() is None:
                    break
                r = fonte.ultimo_resultado
                tecla = fonte.ultima_tecla
                brutos = r.robos_brutos.robos if r.robos_brutos else []

                if etapa_borda:
                    if tecla == ord(" "):
                        medindo_borda = not medindo_borda
                    if medindo_borda:
                        borda["quadros"] += 1
                        borda["bola_falsa"] += bool(r.candidatos)
                        borda["robo_visto"] += any(d.id == args.robo for d in brutos)
                    continue

                if coletando:
                    perto = [d for d in brutos if distancia((d.x, d.y), alvo) < 10]
                    amostras.append(perto)
                    if len(amostras) >= args.quadros:
                        poses.append(_resumir(nome, alvo, graus, amostras, args.robo))
                        print(f"{nome:58s} erro {poses[-1]['erro_graus']:+6.2f} graus")
                        i, coletando, amostras = i + 1, False, []
                elif tecla == ord(" "):
                    coletando, amostras = True, []
                elif tecla == ord("n"):
                    i += 1
    except (ErroCamera, ErroCalibracao) as e:
        print(f"Erro: {e}")
        return 2

    _relatar(poses, borda, args.robo)
    return 0


def _resumir(nome: str, alvo: Ponto, graus: float, amostras: list[list], robo: int) -> dict:
    certos = [d for quadro in amostras for d in quadro if d.id == robo]
    trocados = sum(any(d.id != robo for d in quadro) for quadro in amostras)
    detectados = sum(any(d.id == robo for d in quadro) for quadro in amostras)
    linha = {"pose": nome, "x": alvo[0], "y": alvo[1], "angulo_esperado": graus,
             "deteccao_pct": round(100 * detectados / len(amostras), 1), "quadros_com_id_trocado": trocados}
    if certos:
        media, desvio = media_circular([d.theta for d in certos])
        linha |= {
            "angulo_medido": round(math.degrees(media), 2),
            "erro_graus": round(math.degrees(diferenca_angular(media, math.radians(graus))), 2),
            "desvio_graus": round(math.degrees(desvio), 2),
            "erro_posicao_cm": round(distancia((float(np.mean([d.x for d in certos])), float(np.mean([d.y for d in certos]))), alvo), 2),
        }
    else:
        linha |= {"angulo_medido": None, "erro_graus": float("nan"), "desvio_graus": None, "erro_posicao_cm": None}
    return linha


def _relatar(poses: list[dict], borda: dict, robo: int) -> None:
    if poses:
        saida = RAIZ / "medicoes" / f"robo{robo}_{datetime.now():%Y%m%d_%H%M%S}.csv"
        saida.parent.mkdir(exist_ok=True)
        with open(saida, "w", newline="", encoding="utf-8") as arq:
            w = csv.DictWriter(arq, fieldnames=list(poses[0]))
            w.writeheader()
            w.writerows(poses)
        erros = [p["erro_graus"] for p in poses if not math.isnan(p["erro_graus"])]
        if not erros:
            print(f"O robô {robo} não foi detectado em nenhuma pose. CSV: {saida}")
            return
        trocas = sum(p["quadros_com_id_trocado"] for p in poses)
        deteccao = float(np.mean([p["deteccao_pct"] for p in poses]))
        print(f"\nPoses: {len(poses)} | erro de ângulo médio {np.mean(np.abs(erros)):.2f}, máximo "
              f"{max(map(abs, erros)):.2f} graus | detecção {deteccao:.1f}% | quadros com ID trocado {trocas}")
        print(f"Aceite ângulo (< {LIMITE_ANGULO_GRAUS} graus): {'OK' if max(map(abs, erros)) < LIMITE_ANGULO_GRAUS else 'NAO'}"
              f" | IDs estáveis: {'OK' if trocas == 0 else 'NAO'}")
        print(f"Sugestão para robos.yaml (robô {robo}): some {-float(np.mean(erros)):+.1f} ao offset_angulo_graus atual")
        print(f"CSV: {saida}")
    if borda["quadros"]:
        print(f"Borda: {borda['quadros']} quadros, bola falsa em {borda['bola_falsa']}, robô visto em "
              f"{100 * borda['robo_visto'] / borda['quadros']:.1f}% | aceite: {'OK' if borda['bola_falsa'] == 0 else 'NAO'}")


if __name__ == "__main__":
    raise SystemExit(main())
