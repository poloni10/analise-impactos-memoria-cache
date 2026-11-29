import json
import re
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

RAIZ = Path(__file__).resolve().parent
EXE = RAIZ / ("simula_cache.exe" if sys.platform == "win32" else "simula_cache")
FONTE = RAIZ / "simula_cache.c"
RES = RAIZ / "resultados"
GRAF = RAIZ / "graficos"

HIT_TIME = 4
TEMPO_MP = 60
MAX_LINHAS = 1 << 20

AZUL, LARANJA = "#257de0", "#f47230"
TINTA, TINTA2, GRADE, EIXO = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def compilar():
    if EXE.exists() and EXE.stat().st_mtime >= FONTE.stat().st_mtime:
        return
    for cmd in (["gcc"], ["clang"], [sys.executable, "-m", "ziglang", "cc"]):
        try:
            subprocess.run(cmd + ["-O2", "-std=c99", "-o", str(EXE), str(FONTE)],
                           check=True, capture_output=True)
            return
        except (OSError, subprocess.CalledProcessError):
            continue
    sys.exit("Nao foi possivel compilar simula_cache.c (instale gcc ou 'pip install ziglang').")


def _num(padrao, texto, tipo=float):
    m = re.search(padrao, texto)
    if not m:
        raise ValueError(f"campo nao encontrado: {padrao}")
    return tipo(m.group(1))


_memo = {}
_brutas = []


def simular(trace, pol, tam_linha, num_linhas, assoc, subst="LRU"):
    chave = (str(trace), pol, tam_linha, num_linhas, assoc, subst)
    if chave in _memo:
        return _memo[chave]
    args = [str(EXE), str(trace), str(pol), str(tam_linha), str(num_linhas),
            str(assoc), str(HIT_TIME), subst, str(TEMPO_MP)]
    saida = subprocess.run(args, check=True, capture_output=True, text=True).stdout
    _brutas.append("$ simula_cache " + " ".join(args[1:]) + "\n" + saida)
    r = {
        "pol": pol, "tam_linha": tam_linha, "num_linhas": num_linhas,
        "assoc": assoc, "subst": subst, "tam_cache": tam_linha * num_linhas,
        "leituras": _num(r"Leituras:\s+(\d+)", saida, int),
        "escritas": _num(r"Escritas:\s+(\d+)", saida, int),
        "total": _num(r"Total:\s+(\d+)", saida, int),
        "leit_mp": _num(r"Leituras na MP:\s+(\d+)", saida, int),
        "escr_mp": _num(r"Escritas na MP:\s+(\d+)", saida, int),
        "hit_leit": _num(r"Leitura:\s+([\d.]+)%", saida),
        "hit_escr": _num(r"Escrita:\s+([\d.]+)%", saida),
        "hit": _num(r"Global:\s+([\d.]+)%", saida),
        "acertos": _num(r"Global:\s+[\d.]+% \((\d+) de", saida, int),
        "tma": _num(r"Tempo medio de acesso:\s+([\d.]+)", saida),
    }
    _memo[chave] = r
    return r


def varrer_ate_estabilizar(trace, inicio, **kw):
    res, n, iguais = [], inicio, 0
    while n <= MAX_LINHAS:
        r = simular(trace, num_linhas=n, **kw)
        if res and r["acertos"] == res[-1]["acertos"]:
            iguais += 1
        else:
            iguais = 0
        res.append(r)
        if iguais >= 2:
            break
        n *= 2
    return res


def executar(trace):
    exp = {}
    exp["tam_cache"] = varrer_ate_estabilizar(
        trace, 8, pol=0, tam_linha=128, assoc=4, subst="LRU")

    exp["tam_bloco"] = [simular(trace, 0, b, 8192 // b, 2, "LRU")
                        for b in [2 ** k for k in range(3, 13)]]

    exp["assoc"] = [simular(trace, 1, 128, 64, a, "LRU")
                    for a in [2 ** k for k in range(0, 7)]]

    lru = varrer_ate_estabilizar(trace, 16, pol=0, tam_linha=128, assoc=4, subst="LRU")
    ale = varrer_ate_estabilizar(trace, 16, pol=0, tam_linha=128, assoc=4, subst="ALEATORIA")
    fim = max(lru[-1]["num_linhas"], ale[-1]["num_linhas"])
    ns = [16 * 2 ** k for k in range(0, 40) if 16 * 2 ** k <= fim]
    exp["subst"] = {
        "LRU": [simular(trace, 0, 128, n, 4, "LRU") for n in ns],
        "ALEATORIA": [simular(trace, 0, 128, n, 4, "ALEATORIA") for n in ns],
    }

    banda = {"WT": [], "WB": []}
    for tam in (8192, 16384):
        for b in (64, 128):
            for a in (2, 4):
                banda["WT"].append(simular(trace, 0, b, tam // b, a, "LRU"))
                banda["WB"].append(simular(trace, 1, b, tam // b, a, "LRU"))
    exp["banda"] = banda
    return exp


def _estilo(ax, titulo_x, titulo_y="Taxa de acerto (%)"):
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        ax.spines[lado].set_color(EIXO)
    ax.tick_params(colors=TINTA2, labelsize=8)
    ax.grid(axis="y", color=GRADE, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlabel(titulo_x, color=TINTA2, fontsize=9)
    ax.set_ylabel(titulo_y, color=TINTA2, fontsize=9)
    def fmt(v, _):
        inf, sup = ax.get_ylim()
        casas = 0 if sup - inf >= 5 else 1 if sup - inf >= 0.5 else 2
        return f"{v:.{casas}f}".replace(".", ",")
    ax.yaxis.set_major_formatter(FuncFormatter(fmt))


def _rotulo_bytes(v):
    if v >= 1024 * 1024:
        return f"{v // (1024 * 1024)} MB"
    if v >= 1024:
        return f"{v // 1024} KB"
    return f"{v} B"


def _linha(ax, xs, ys, cor, marcador, rotulo=None):
    ax.plot(xs, ys, color=cor, linewidth=2, marker=marcador, markersize=6,
            markeredgecolor="white", markeredgewidth=1.2, label=rotulo, zorder=3)


def _destaca(ax, x, y, texto, dy=8):
    ax.annotate(texto, (x, y), textcoords="offset points", xytext=(0, dy),
                ha="center", fontsize=7.5, color=TINTA)


def _salvar(fig, nome):
    fig.tight_layout()
    fig.savefig(GRAF / nome, dpi=300, facecolor="white")
    plt.close(fig)


def graficos(exp):
    GRAF.mkdir(exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"

    d = exp["tam_cache"]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    xs = [r["tam_cache"] for r in d]
    _linha(ax, xs, [r["hit"] for r in d], AZUL, "o")
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [_rotulo_bytes(x) for x in xs], rotation=0)
    ax.annotate(f"{d[0]['hit']:.1f}%".replace(".", ","), (xs[0], d[0]["hit"]),
                textcoords="offset points", xytext=(8, -3), ha="left", fontsize=7.5, color=TINTA)
    _destaca(ax, xs[-1], d[-1]["hit"], f"{d[-1]['hit']:.1f}%".replace(".", ","), dy=-14)
    _estilo(ax, "Tamanho da cache (bytes, escala log2)")
    _salvar(fig, "figura1_tamanho_cache.png")

    d = exp["tam_bloco"]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    xs = [r["tam_linha"] for r in d]
    _linha(ax, xs, [r["hit"] for r in d], AZUL, "o")
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [_rotulo_bytes(x) for x in xs])
    melhor = max(d, key=lambda r: r["hit"])
    _destaca(ax, melhor["tam_linha"], melhor["hit"],
             "máx. " + f"{melhor['hit']:.1f}%".replace(".", ","))
    _estilo(ax, "Tamanho do bloco (bytes, escala log2)")
    _salvar(fig, "figura2_tamanho_bloco.png")

    d = exp["assoc"]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    xs = [r["assoc"] for r in d]
    _linha(ax, xs, [r["hit"] for r in d], AZUL, "o")
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [str(x) for x in xs])
    _estilo(ax, "Associatividade (blocos por conjunto, escala log2)")
    _salvar(fig, "figura3_associatividade.png")

    lru, ale = exp["subst"]["LRU"], exp["subst"]["ALEATORIA"]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    xs = [r["tam_cache"] for r in lru]
    _linha(ax, xs, [r["hit"] for r in lru], AZUL, "o", "LRU")
    _linha(ax, xs, [r["hit"] for r in ale], LARANJA, "s", "Aleatória")
    ax.set_xscale("log", base=2)
    ax.set_xticks(xs, [_rotulo_bytes(x) for x in xs])
    ax.legend(frameon=False, fontsize=8, labelcolor=TINTA, loc="lower right")
    _estilo(ax, "Tamanho da cache (bytes, escala log2)")
    _salvar(fig, "figura4_politica_substituicao.png")


def main():
    trace = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "traces" / "trace_programa_51200.txt"
    teste = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "traces" / "trace_programa_100.txt"
    if not trace.exists():
        sys.exit(f"Arquivo de enderecos nao encontrado: {trace}")
    compilar()
    RES.mkdir(exist_ok=True)

    if teste.exists():
        simular(teste, 0, 64, 4096, 2, "LRU")

    exp = executar(trace)
    exp["trace"] = trace.name
    exp["origem"] = "programa" if "programa" in trace.name.lower() else "sintetico"
    exp["hit_time"], exp["tempo_mp"] = HIT_TIME, TEMPO_MP
    exp["resumo_trace"] = {k: exp["tam_cache"][0][k] for k in ("leituras", "escritas", "total")}
    with open(trace) as f:
        exp["blocos_distintos_128"] = len({int(l.split()[0], 16) >> 7 for l in f if l.strip()})

    (RES / "resultados.json").write_text(json.dumps(exp, indent=1), encoding="utf-8")
    (RES / "saidas_brutas.txt").write_text("\n".join(_brutas), encoding="utf-8")
    graficos(exp)
    print(f"Trace: {trace.name} - {len(_brutas)} simulacoes executadas.")
    print(f"Resultados em {RES} e graficos em {GRAF}")


if __name__ == "__main__":
    main()
