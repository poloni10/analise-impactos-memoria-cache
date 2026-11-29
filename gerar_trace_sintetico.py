import bisect
import random
import sys
from itertools import accumulate
from pathlib import Path

TOTAL, TESTE = 51200, 100

VET_A = 0x0020A000
VET_B = 0x001947A0 & ~0x7F
MATRIZ = 0x00300000
HEAP = 0x05FEA000
PILHA = 0x7FFFF000
TABELA = 0x00800000
LISTA = 0x06400000

N_OBJ = 700
OBJ_END = [HEAP + 96 * k + (k * 37 % 5) * 4096 for k in range(N_OBJ)]
LISTA_END = [LISTA + 160 * k + (k * 53 % 7) * 2048 for k in range(400)]
PESOS = list(accumulate(1.0 / (k + 1) ** 1.05 for k in range(N_OBJ)))


def zipf(rnd):
    return bisect.bisect(PESOS, rnd.random() * PESOS[-1])


def gerar(n, semente=2025):
    rnd = random.Random(semente)
    out = []
    cur = {"vA": 0, "vB": 0, "mat": 0, "lista": 0, "sp": 12}
    fluxos = ["vA", "vB", "mat", "mat_col", "pilha", "heap", "lista", "tabela"]
    pesos = [14, 10, 8, 5, 20, 24, 7, 12]

    def acc(e, w):
        out.append((e & 0xFFFFFFFF, "W" if w else "R"))

    while len(out) < n:
        f = rnd.choices(fluxos, weights=pesos)[0]
        if f == "vA":
            cur["vA"] = (cur["vA"] + 1) % 5120
            acc(VET_A + cur["vA"] * 4, False)
        elif f == "vB":
            cur["vB"] = (cur["vB"] + 1) % 3072
            acc(VET_B + cur["vB"] * 4, rnd.random() < 0.35)
        elif f == "mat":
            cur["mat"] = (cur["mat"] + 1) % 4096
            acc(MATRIZ + cur["mat"] * 4, rnd.random() < 0.05)
        elif f == "mat_col":
            cur["col"] = (cur.get("col", 0) + 64) % 4096 + (rnd.random() < 0.02)
            acc(MATRIZ + (cur["col"] % 4096) * 4, False)
        elif f == "pilha":
            if rnd.random() < 0.06:
                cur["sp"] = max(0, min(40, cur["sp"] + rnd.choice([-1, 1])))
            acc(PILHA - cur["sp"] * 64 - rnd.randrange(0, 96, 4), rnd.random() < 0.30)
        elif f == "heap":
            acc(OBJ_END[zipf(rnd)] + rnd.randrange(0, 96, 4), rnd.random() < 0.12)
        elif f == "lista":
            cur["lista"] = (cur["lista"] * 5 + 3) % 400 if rnd.random() < 0.85 \
                else rnd.randrange(400)
            acc(LISTA_END[cur["lista"]] + rnd.choice([0, 8]), rnd.random() < 0.05)
        else:
            acc(TABELA + rnd.randrange(0, 32768, 4), False)
    return out[:n]


def escrever(caminho, linhas):
    with open(caminho, "w", newline="\n") as f:
        for end, op in linhas:
            f.write(f"{end:08x} {op}\n")


if __name__ == "__main__":
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else "traces")
    destino.mkdir(parents=True, exist_ok=True)
    escrever(destino / "trace_sintetico_51200.txt", gerar(TOTAL))
    escrever(destino / "trace_sintetico_100.txt", gerar(TESTE, semente=7))
    print(f"Traces sinteticos gerados em {destino.resolve()}")
