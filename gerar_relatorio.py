import json
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RAIZ = Path(__file__).resolve().parent
RES = json.loads((RAIZ / "resultados" / "resultados.json").read_text(encoding="utf-8"))
GRAF = RAIZ / "graficos"
SAIDA_DOCX = RAIZ / "Relatorio_Analise_dos_Impactos_na_Memoria_Cache.docx"

AUTORES = "Guilherme Luchesi Poloni¹, Arthur Cantele Palmira¹"
AFILIACAO = "¹ Engenharia de Computação, Universidade de Caxias do Sul (UCS) – Arquitetura e Organização de Computadores"
LINK_CODIGO = "https://github.com/poloni10/analise-impactos-memoria-cache"

REFS = {
    "stallings": ("STALLINGS, W. ", "Arquitetura e organização de computadores",
                  ". 10. ed. São Paulo: Pearson Education do Brasil, 2017."),
    "patterson": ("PATTERSON, D. A.; HENNESSY, J. L. ",
                  "Organização e projeto de computadores: a interface hardware/software",
                  ". 5. ed. Rio de Janeiro: Elsevier, 2017."),
    "hennessy": ("HENNESSY, J. L.; PATTERSON, D. A. ",
                 "Arquitetura de computadores: uma abordagem quantitativa",
                 ". 6. ed. Rio de Janeiro: GEN LTC, 2019."),
}
ORDEM_CIT = []


def num_ref(chave):
    if chave not in ORDEM_CIT:
        ORDEM_CIT.append(chave)
    return ORDEM_CIT.index(chave) + 1


def br(v, casas=2):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v, casas=2):
    return br(v, casas) + "%"


def inteiro(v):
    return f"{v:,}".replace(",", ".")


def tam(b):
    if b >= 1024 * 1024:
        return f"{b // (1024 * 1024)} MB"
    if b >= 1024:
        return f"{b // 1024} KB"
    return f"{b} bytes"


def pol_nome(p):
    return "write-through" if p == 0 else "write-back"


def subst_nome(s):
    return "LRU" if s == "LRU" else "aleatória"


doc = Document()
CONT = {"fig": 0, "tab": 0}

st = doc.styles["Normal"]
st.font.name = "Times New Roman"
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
st.font.size = Pt(10)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.0

sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for m in ("left_margin", "right_margin"):
    setattr(sec, m, Cm(2.0))
sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.0)


def colunas(secao, n, espaco_cm=0.8):
    sp = secao._sectPr
    for c in sp.findall(qn("w:cols")):
        sp.remove(c)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(n))
    cols.set(qn("w:space"), str(int(espaco_cm * 567)))
    sp.append(cols)


CIT = re.compile(r"\{c:([a-z,]+)(?::([^}]*))?\}")


def paragrafo(texto, alinhamento=WD_ALIGN_PARAGRAPH.JUSTIFY, recuo=True,
              tamanho=None, negrito=False, italico=False):
    p = doc.add_paragraph()
    p.alignment = alinhamento
    if recuo:
        p.paragraph_format.first_line_indent = Cm(0.6)
    pos = 0
    for m in CIT.finditer(texto):
        _run(p, texto[pos:m.start()], tamanho, negrito, italico)
        nums = sorted(num_ref(k) for k in m.group(1).split(","))
        _run(p, "[" + ",".join(str(n) for n in nums) + "]", tamanho, negrito, italico)
        if m.group(2):
            r = _run(p, m.group(2), tamanho, negrito, italico)
            r.font.superscript = True
        pos = m.end()
    _run(p, texto[pos:], tamanho, negrito, italico)
    return p


def _run(p, texto, tamanho, negrito, italico):
    r = p.add_run(texto)
    if tamanho:
        r.font.size = Pt(tamanho)
    r.bold, r.italic = negrito, italico
    return r


def titulo_secao(texto):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(texto)
    r.bold = True
    r.font.size = Pt(11)


def figura(arquivo, legenda, largura_cm=8.2):
    CONT["fig"] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(GRAF / arquivo), width=Cm(largura_cm))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = c.add_run(f"Figura {CONT['fig']} – {legenda}")
    r.font.size = Pt(9)
    return CONT["fig"]


def tabela(legenda, cabecalho, linhas, tamanho=8, ultima_negrito=False, rotulo="Tabela"):
    chave = "tab" if rotulo == "Tabela" else "quad"
    CONT[chave] = CONT.get(chave, 0) + 1
    numero = CONT[chave]
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.keep_with_next = True
    c.paragraph_format.space_before = Pt(6)
    r = c.add_run(f"{rotulo} {numero} – {legenda}")
    r.font.size = Pt(9)
    t = doc.add_table(rows=1 + len(linhas), cols=len(cabecalho))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(cabecalho):
        _cel(t.cell(0, i), h, tamanho, True)
    for li, linha in enumerate(linhas, start=1):
        for ci, v in enumerate(linha):
            _cel(t.cell(li, ci), v, tamanho,
                 ultima_negrito and li == len(linhas))
    for li, row in enumerate(t.rows):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if li < len(t.rows) - 1:
            for cel in row.cells:
                for par in cel.paragraphs:
                    par.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return numero


def _cel(cel, texto, tamanho, negrito):
    cel.text = ""
    p = cel.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run(str(texto))
    r.font.size = Pt(tamanho)
    r.bold = negrito


E1 = RES["tam_cache"]
E2 = RES["tam_bloco"]
E3 = RES["assoc"]
E4L, E4A = RES["subst"]["LRU"], RES["subst"]["ALEATORIA"]
WT, WB = RES["banda"]["WT"], RES["banda"]["WB"]
TR = RES["resumo_trace"]


def inicio_plato(serie):
    final = serie[-1]["acertos"]
    for r in serie:
        if r["acertos"] == final:
            return r
    return serie[-1]


def faltas(r):
    return r["total"] - r["acertos"]


p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(10)
r = p.add_run("Análise dos Impactos na Memória Cache")
r.bold = True
r.font.size = Pt(16)

paragrafo(AUTORES, WD_ALIGN_PARAGRAPH.CENTER, False, 11)
paragrafo(AFILIACAO, WD_ALIGN_PARAGRAPH.CENTER, False, 9, italico=True)

melhor_bloco = max(E2, key=lambda r: (r["hit"], -r["tam_linha"]))
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_before = Pt(8)
r = p.add_run("Resumo: ")
r.bold = True
p.add_run(
    "Este trabalho apresenta um simulador de memória cache configurável, desenvolvido em "
    "linguagem C, e utiliza-o para analisar o efeito do tamanho da cache, do tamanho do "
    "bloco, da associatividade, da política de substituição e da política de escrita sobre "
    "a taxa de acerto, o tempo médio de acesso e o tráfego com a memória principal. As "
    f"simulações processaram {inteiro(TR['total'])} referências à memória e mostraram que a "
    "taxa de acerto cresce com a capacidade até estabilizar quando o conjunto de trabalho "
    f"cabe na cache, que o bloco de {tam(melhor_bloco['tam_linha'])} maximiza a taxa de acerto "
    "em uma cache de 8 KB, que o ganho com a associatividade diminui rapidamente e que a "
    "política write-back reduz o número de escritas na memória principal.")
p = doc.add_paragraph()
r = p.add_run("Palavras-chave: ")
r.bold = True
p.add_run("Memória cache. Hierarquia de memória. Simulação. Taxa de acerto.")

nova = doc.add_section(WD_SECTION.CONTINUOUS)
colunas(nova, 2)

titulo_secao("1. Programa de Simulação")
paragrafo(
    "O simulador (simula_cache.c) foi escrito em linguagem C e recebe pela linha de comando o "
    "arquivo de endereços, a política de escrita (0 – write-through, 1 – write-back), o tamanho "
    "da linha em bytes, o número de linhas, a associatividade, o tempo de acerto, a política de "
    "substituição (LRU ou aleatória) e o tempo de leitura/escrita da memória principal (MP). "
    "Todos os valores de tamanho são validados como potências de 2 e a associatividade deve "
    f"estar entre 1 e o número de linhas. O código-fonte está disponível em: {LINK_CODIGO}.")
paragrafo(
    "Cada linha da cache é representada pela estrutura Linha, que contém o bit de validade, o "
    "bit de sujeira (dirty), a tag e o instante do último uso. A cache (estrutura Cache) é um "
    "vetor contíguo de linhas organizado em conjuntos: o conjunto s ocupa as posições s·A a "
    "s·A + A − 1, onde A é a associatividade. Uma terceira estrutura, Estatisticas, acumula as "
    "leituras e escritas do arquivo, os acertos de cada tipo e o número de leituras e escritas "
    "na MP.")
paragrafo(
    "O mapeamento do endereço segue a divisão em tag, índice e deslocamento descrita na "
    "literatura {c:stallings:seç. 4.3}: o número do bloco é obtido deslocando o endereço "
    "log₂(tamanho da linha) bits para a direita; o índice do conjunto corresponde aos "
    "log₂(número de conjuntos) bits menos significativos do número do bloco e a tag aos bits "
    "restantes. A função cache_acessa calcula esses campos, procura a tag nas A linhas do "
    "conjunto e contabiliza o acerto ou a falta.")
paragrafo(
    "Na falta, a função escolhe_vitima seleciona a linha que receberá o bloco: uma linha "
    "inválida tem prioridade; caso o conjunto esteja cheio, a política LRU escolhe a linha com "
    "o menor instante de último uso (um contador global incrementado a cada acesso) e a "
    "política aleatória sorteia uma das A linhas com um gerador xorshift de semente fixa, o que "
    "torna os resultados reprodutíveis. As duas políticas de escrita usam alocação na escrita "
    "(write-allocate): toda falta gera uma leitura do bloco na MP {c:patterson:seç. 5.3}. No "
    "write-through, toda escrita é repassada à MP; no write-back, a escrita apenas marca a "
    "linha como suja, e a MP é atualizada quando uma linha suja é substituída e, ao término da "
    "simulação, pela função cache_descarrega, que grava as linhas sujas restantes.")
paragrafo(
    "Ao final, o programa imprime os parâmetros, o total de leituras e escritas do arquivo, os "
    "acessos à MP, a taxa de acerto de leitura, de escrita e global e o tempo médio de acesso, "
    "calculado como Tmédio = Tacerto + (1 − h)·TMP, onde h é a taxa de acerto global "
    "{c:patterson:seç. 5.4}. Os números reais são impressos com 4 casas decimais. Em todos os "
    f"experimentos, Tacerto = {RES['hit_time']} ns e TMP = {RES['tempo_mp']} ns. O arquivo de "
    f"entrada contém {inteiro(TR['total'])} endereços, sendo {inteiro(TR['leituras'])} "
    f"leituras e {inteiro(TR['escritas'])} escritas. As execuções foram automatizadas por um "
    "script em Python (rodar_experimentos.py), que também gera os gráficos."
    + (" Os endereços foram obtidos pela execução instrumentada de um programa real em C "
       "(gerar_trace_programa.c), que registra o endereço de cada leitura e escrita nos seus "
       "dados. O programa executa, em sequência, um histograma de um texto de 1.024 bytes, a "
       "multiplicação de duas matrizes 16×16, a ordenação de 256 inteiros por quicksort "
       "recursivo seguida de buscas binárias, a inserção e a busca de 150 chaves em uma árvore "
       "binária de busca, o percorrimento de uma lista encadeada de 600 nós alocados em ordem "
       "embaralhada e a inserção e a busca de chaves aleatórias em uma tabela hash de 8.192 "
       "posições. Os acessos ocorrem em três regiões – dados globais, heap e pilha – e foram "
       "realocados para endereços de 32 bits preservando as regiões, os deslocamentos e os "
       "tamanhos reais. Foram usados os primeiros 51.200 dos 51.439 acessos do programa, dos "
       "quais "
       f"{br(100 * TR['escritas'] / TR['total'], 1)}% são escritas. Assim, os valores absolutos "
       "refletem o padrão de acesso desse programa, e a análise qualitativa vale para programas "
       "com localidade espacial e temporal."
       if RES.get("origem") == "programa" else
       " Os endereços utilizados foram gerados sinteticamente (gerar_trace_sintetico.py)."))

TAB_ANEXO = {}

titulo_secao("2. Impacto do Tamanho da Cache")
plato = inicio_plato(E1)
f_comp = faltas(plato)
n_fig = CONT["fig"] + 1
paragrafo(
    "Neste experimento foram mantidos fixos o bloco de 128 bytes, a política write-through, a "
    "substituição LRU e a associatividade de 4 blocos. O número de blocos variou de "
    f"{E1[0]['num_linhas']} até {E1[-1]['num_linhas']}, em potências de 2, até que a taxa de "
    f"acerto deixasse de variar. A Figura {n_fig} apresenta a taxa de acerto em função do "
    "tamanho da cache, e os valores completos estão no Anexo A (Tabelas {T1a} e {T1b}).")
figura("figura1_tamanho_cache.png", "Taxa de acerto em função do tamanho da cache.")

blocos_distintos = RES.get("blocos_distintos_128")
frase_comp = (f" Esse valor coincide com o número de blocos distintos de 128 bytes "
              f"referenciados pelo arquivo ({inteiro(blocos_distintos)}), o que confirma que "
              "todas as faltas restantes são compulsórias."
              if blocos_distintos == f_comp else "")
paragrafo(
    f"Com {E1[0]['num_linhas']} blocos ({tam(E1[0]['tam_cache'])}), a taxa de acerto foi de "
    f"{pct(E1[0]['hit'])}; ela cresce rapidamente nas primeiras duplicações e, a partir de "
    f"{plato['num_linhas']} blocos ({tam(plato['tam_cache'])}), permanece em {pct(plato['hit'])}. "
    "Essa forma de joelho é explicada pela classificação das faltas em compulsórias, de "
    "capacidade e de conflito {c:patterson:seç. 5.8}. Quando a cache é menor que o conjunto de "
    "trabalho do programa, os blocos são substituídos antes de serem reutilizados (faltas de "
    "capacidade) e a localidade temporal não é aproveitada {c:stallings:seç. 4.1}; por isso cada "
    "duplicação da capacidade produz um ganho expressivo. À medida que a cache passa a comportar "
    "todo o conjunto de trabalho, as faltas de capacidade desaparecem e só restam as faltas "
    "compulsórias, que ocorrem no primeiro acesso a cada bloco e não dependem do tamanho da "
    f"cache {{c:hennessy:seç. B.1}}. No platô restaram {inteiro(f_comp)} faltas.{frase_comp}")
paragrafo(
    "Assim, a partir desse ponto, aumentar a capacidade só eleva o custo, a área e o tempo de "
    "acerto da cache, sem reduzir a taxa de faltas {c:hennessy:seç. B.3}.")

titulo_secao("3. Impacto do Tamanho do Bloco")
n_fig = CONT["fig"] + 1
paragrafo(
    "Neste experimento foram mantidos fixos a capacidade de 8 KB, a política write-through, a "
    "substituição LRU e a associatividade de 2 blocos. O tamanho do bloco variou de 8 bytes a "
    "4 KB, em potências de 2; como a capacidade é fixa, o número de blocos caiu de "
    f"{E2[0]['num_linhas']} para {E2[-1]['num_linhas']}. A Figura {n_fig} mostra a taxa de "
    "acerto em função do tamanho do bloco (Tabelas {T2a} e {T2b} do Anexo A).")
figura("figura2_tamanho_bloco.png", "Taxa de acerto em função do tamanho do bloco (cache de 8 KB).")

menor, maior = E2[0], E2[-1]
cai_no_fim = maior["hit"] < melhor_bloco["hit"]
trecho_queda = (f" e, a partir daí, cai até {pct(maior['hit'])} com blocos de {tam(maior['tam_linha'])}"
                if cai_no_fim else "")
paragrafo(
    f"A taxa de acerto sobe de {pct(menor['hit'])} (blocos de {tam(menor['tam_linha'])}) até "
    f"{pct(melhor_bloco['hit'])} (blocos de {tam(melhor_bloco['tam_linha'])}){trecho_queda}. "
    "O trecho crescente é consequência da localidade espacial: quando uma posição é "
    "referenciada, as posições vizinhas tendem a ser referenciadas em seguida, e um bloco maior "
    "as traz para a cache em uma única falta, convertendo acessos futuros em acertos "
    "{c:patterson:seç. 5.3}. Entretanto, com a capacidade fixa, blocos maiores significam menos "
    "blocos na cache: cada bloco passa a disputar o mesmo espaço com mais dados, é substituído "
    "antes que suas palavras sejam todas usadas e boa parte dos bytes transferidos nunca chega a "
    "ser referenciada. Quando o benefício da localidade espacial se esgota, esse efeito "
    "predomina e a taxa de faltas volta a crescer {c:patterson,hennessy:seç. 5.3; B.3}. Por "
    "isso a curva tem formato de U invertido.")
paragrafo(
    f"Considerando a taxa de acerto, o tamanho de bloco ótimo é {tam(melhor_bloco['tam_linha'])}, "
    f"com tempo médio de acesso de {br(melhor_bloco['tma'], 4)} ns. Ressalta-se que o simulador "
    "usa um tempo de MP constante; em um sistema real, a penalidade de falta cresce com o "
    "tamanho do bloco, pois mais bytes precisam ser transferidos, o que desloca o ótimo para "
    "blocos um pouco menores {c:hennessy:seç. B.3}.")

titulo_secao("4. Impacto da Associatividade")
n_fig = CONT["fig"] + 1
paragrafo(
    "Neste experimento foram mantidos fixos o bloco de 128 bytes, a política write-back, a "
    "substituição LRU e a capacidade de 8 KB (64 blocos). A associatividade variou de 1 "
    "(mapeamento direto) a 64 (totalmente associativa), em potências de 2. A Figura "
    f"{n_fig} apresenta o resultado (Tabelas {{T3a}} e {{T3b}} do Anexo A).")
figura("figura3_associatividade.png", "Taxa de acerto em função da associatividade (cache de 8 KB).")

a1, a2 = E3[0], E3[1]
melhor_a = max(E3, key=lambda r: (r["hit"], -r["assoc"]))
a8 = next(r for r in E3 if r["assoc"] == 8)
ganho_total = melhor_a["hit"] - a1["hit"]
ganho_12 = a2["hit"] - a1["hit"]
frac = (100 * ganho_12 / ganho_total) if ganho_total > 0 else 0
nao_monot = any(E3[i + 1]["hit"] < E3[i]["hit"] for i in range(len(E3) - 1))
paragrafo(
    f"Com mapeamento direto, a taxa de acerto foi de {pct(a1['hit'])}; com 2 blocos por "
    f"conjunto passou para {pct(a2['hit'])}, o que representa {br(frac, 0)}% de todo o ganho "
    f"observado, e com 8 blocos atingiu {pct(a8['hit'])}, próxima do máximo de "
    f"{pct(melhor_a['hit'])}. No mapeamento direto cada bloco só pode ocupar uma linha, de modo "
    "que blocos cujos endereços mapeiam para a mesma linha expulsam-se mutuamente mesmo havendo "
    "linhas livres na cache {c:stallings:seç. 4.3}. Essas faltas de conflito diminuem à medida "
    "que cada conjunto passa a acomodar mais blocos {c:patterson:seç. 5.4}. O ganho, porém, é "
    "decrescente: depois de eliminadas as faltas de conflito, restam as faltas compulsórias e de "
    "capacidade, que não dependem da associatividade, e uma cache associativa por conjunto de 8 "
    "vias já tem, na prática, taxa de faltas semelhante à de uma totalmente associativa "
    "{c:hennessy:seç. B.3}. Como cada via adicional exige mais comparadores e pode aumentar o "
    "tempo de acerto, associatividades muito altas não compensam."
    + (" As pequenas oscilações entre as configurações mais associativas decorrem da política "
       "LRU, que nem sempre descarta o bloco que demorará mais a ser reutilizado."
       if nao_monot else ""))

titulo_secao("5. Impacto da Política de Substituição")
n_fig = CONT["fig"] + 1
paragrafo(
    "Neste experimento foram mantidos fixos o bloco de 128 bytes, a política write-through e a "
    "associatividade de 4 blocos. O número de blocos variou de "
    f"{E4L[0]['num_linhas']} a {E4L[-1]['num_linhas']}, em potências de 2, para as políticas "
    f"LRU e aleatória. A Figura {n_fig} compara as duas curvas (Tabelas {{T4a}} e {{T4b}} do "
    "Anexo A).")
figura("figura4_politica_substituicao.png",
       "Taxa de acerto em função do tamanho da cache para as políticas LRU e aleatória.")

difs = [(l["tam_cache"], l["hit"] - a["hit"]) for l, a in zip(E4L, E4A)]
max_dif = max(difs, key=lambda d: abs(d[1]))
lru_vence = sum(1 for _, d in difs if d > 1e-9)
ale_vence = sum(1 for _, d in difs if d < -1e-9)
conv = next((c for c, d in difs if abs(d) < 1e-9 and
             all(abs(dd) < 1e-9 for cc, dd in difs if cc >= c)), None)
quem = "LRU" if lru_vence >= ale_vence else "aleatória"
empates = len(difs) - lru_vence - ale_vence
outra_vence = min(lru_vence, ale_vence)
if outra_vence == 0:
    placar = (f"em todos os tamanhos em que houve diferença ({max(lru_vence, ale_vence)} de "
              f"{len(difs)}; nos {empates} restantes as taxas foram iguais)")
else:
    placar = (f"em {max(lru_vence, ale_vence)} dos {len(difs)} tamanhos (a outra política foi "
              f"melhor em {outra_vence} e houve empate em {empates})")
paragrafo(
    "As duas curvas têm a mesma forma de joelho da Seção 2, pois ambas são limitadas pelas "
    f"mesmas faltas compulsórias e de capacidade. A política {quem} obteve taxa de acerto maior "
    f"{placar}, e a maior "
    f"diferença, de {br(abs(max_dif[1]), 2)} pontos percentuais, ocorreu com "
    f"{tam(max_dif[0])}. A LRU usa o passado recente para prever o futuro: explorando a "
    "localidade temporal, ela mantém os blocos usados recentemente e descarta o que está há mais "
    "tempo sem uso, enquanto a política aleatória pode remover um bloco que será referenciado em "
    "seguida {c:patterson:seç. 5.8}. A diferença é maior em caches pequenas, nas quais há muitas "
    "substituições, e diminui com o aumento da capacidade {c:hennessy:seç. B.1}"
    + (f"; a partir de {tam(conv)}, as curvas coincidem porque o conjunto de trabalho cabe na "
       "cache e praticamente não há substituições, de modo que a escolha da vítima deixa de "
       "importar." if conv else ".")
    + (" Nos tamanhos em que a política aleatória superou a LRU, o padrão de acesso é cíclico e "
       "maior que a capacidade do conjunto, situação em que a LRU sempre descarta justamente o "
       "bloco que será usado a seguir."
       if ale_vence and quem == "LRU" else ""))

titulo_secao("6. Largura de Banda da Memória")
t_wt, t_wb = 1, 2
paragrafo(
    "Neste experimento foram simuladas caches de 8 KB e 16 KB, com blocos de 64 e 128 bytes, "
    "associatividades de 2 e 4 blocos e substituição LRU, com as políticas write-through e "
    f"write-back. Os Quadros {t_wt} e {t_wb} apresentam as leituras e escritas na MP de cada "
    "configuração; a última linha contém a média de cada coluna. Os parâmetros fixos e os "
    "resultados completos, com taxa de acerto e tempo médio de acesso, estão no Anexo A "
    "(Tabelas {T5a} e {T5b}).")


def linhas_banda(serie):
    ls = [[tam(r["tam_cache"]), r["tam_linha"], r["assoc"], inteiro(r["leit_mp"]),
           inteiro(r["escr_mp"]), inteiro(r["leit_mp"] + r["escr_mp"])] for r in serie]
    n = len(serie)
    ml = sum(r["leit_mp"] for r in serie) / n
    me = sum(r["escr_mp"] for r in serie) / n
    ls.append(["Média", "", "", br(ml, 2), br(me, 2), br(ml + me, 2)])
    return ls, ml, me


CAB_BANDA = ["Cache", "Bloco (B)", "Assoc.", "Leituras MP", "Escritas MP", "Total"]
lwt, ml_wt, me_wt = linhas_banda(WT)
lwb, ml_wb, me_wb = linhas_banda(WB)
tabela("Tráfego com a memória principal – write-through", CAB_BANDA, lwt, 7.5, True, "Quadro")
tabela("Tráfego com a memória principal – write-back", CAB_BANDA, lwb, 7.5, True, "Quadro")

menor_trafego = "write-back" if (ml_wb + me_wb) < (ml_wt + me_wt) else "write-through"
reducao = 100 * (1 - (ml_wb + me_wb) / (ml_wt + me_wt)) if ml_wt + me_wt else 0
leituras_iguais = all(a["leit_mp"] == b["leit_mp"] for a, b in zip(WT, WB))
paragrafo(
    f"A política {menor_trafego} apresentou o menor tráfego: em média, "
    f"{br(ml_wb + me_wb, 2)} acessos à MP no write-back contra {br(ml_wt + me_wt, 2)} no "
    f"write-through ({br(abs(reducao), 1)}% {'a menos' if reducao >= 0 else 'a mais'}). "
    + ("O número de leituras é o mesmo nas duas políticas, pois ambas trazem o bloco na falta e "
       "usam a mesma substituição; a diferença está toda nas escritas. "
       if leituras_iguais else "")
    + f"No write-through, cada uma das {inteiro(TR['escritas'])} escritas do programa é "
    "repassada à MP, mesmo quando o mesmo bloco é escrito várias vezes; no write-back, as "
    "escritas ficam na cache e o bloco só é gravado na MP uma vez, quando uma linha suja é "
    "substituída {c:stallings,patterson:seç. 4.3; seç. 5.3}. Assim, várias escritas no mesmo "
    "bloco são agrupadas em uma única transferência. Cabe observar que cada escrita do "
    "write-back transfere um bloco inteiro, enquanto a do write-through transfere apenas a "
    "palavra escrita; por isso, o write-through costuma ser combinado com um buffer de escrita "
    "{c:patterson:seç. 5.3}.")

titulo_secao("7. Avaliação Global")
todas = {}
for serie in (E1, E2, E3, E4L, E4A, WT, WB):
    for r in serie:
        k = (r["pol"], r["tam_linha"], r["num_linhas"], r["assoc"], r["subst"])
        todas[k] = r
todas = list(todas.values())
min_tma = min(r["tma"] for r in todas)
absoluto = min(todas, key=lambda r: (r["tma"], r["tam_cache"], r["leit_mp"] + r["escr_mp"]))
limite = min_tma * 1.05
custo_benef = min((r for r in todas if r["tma"] <= limite),
                  key=lambda r: (r["tam_cache"], r["leit_mp"] + r["escr_mp"], -r["hit"]))
max_cache = max(r["tam_cache"] for r in todas)


def descreve(r):
    return (f"cache de {tam(r['tam_cache'])}, blocos de {r['tam_linha']} bytes, "
            f"associatividade {r['assoc']}, {subst_nome(r['subst'])} e {pol_nome(r['pol'])}")


if custo_benef is absoluto:
    escolha = (
        f"O menor tempo, {br(absoluto['tma'], 4)} ns, foi obtido com {descreve(absoluto)}, "
        f"com taxa de acerto de {pct(absoluto['hit'])} e "
        f"{inteiro(absoluto['leit_mp'] + absoluto['escr_mp'])} acessos à MP. Além do tempo, "
        "considerou-se o custo: caches maiores e mais associativas ocupam mais área e tendem a "
        "ter maior tempo de acerto {c:hennessy:seç. B.3}. Essa configuração é também a menor "
        "que atinge o tempo mínimo – as caches maiores simuladas apresentaram exatamente o "
        "mesmo resultado, pois, como mostrado na Seção 2, a partir desse ponto só restam faltas "
        "compulsórias. Por isso, ela foi considerada o melhor projeto.")
else:
    escolha = (
        f"O menor tempo, {br(absoluto['tma'], 4)} ns, foi obtido com {descreve(absoluto)}. "
        "Entretanto, caches maiores e mais associativas custam mais área e tendem a ter maior "
        "tempo de acerto {c:hennessy:seç. B.3}, e as Seções 2 e 4 mostraram que, a partir de "
        "certo ponto, a capacidade e a associatividade adicionais pouco reduzem as faltas. Por "
        "isso, considerou-se como melhor projeto a menor configuração com tempo médio no máximo "
        f"5% acima do mínimo: {descreve(custo_benef)}, com taxa de acerto de "
        f"{pct(custo_benef['hit'])}, tempo médio de {br(custo_benef['tma'], 4)} ns e "
        f"{inteiro(custo_benef['leit_mp'] + custo_benef['escr_mp'])} acessos à MP.")
paragrafo(
    f"Entre as {len(todas)} configurações distintas simuladas, o critério adotado foi o tempo "
    "médio de acesso, que combina taxa de acerto, tempo de acerto e penalidade de falta e é a "
    "métrica que representa o desempenho percebido pelo processador {c:hennessy:seç. B.2}. "
    + escolha
    + (" Recomenda-se ainda adotar o write-back, que, como visto na Seção 6, reduz o tráfego "
       "com a MP sem alterar a taxa de acerto." if custo_benef["pol"] == 0 and
       menor_trafego == "write-back" else ""))
paragrafo(
    "Sim, o simulador permite representar todas as formas de mapeamento, pois a associatividade "
    "é um parâmetro. O mapeamento direto corresponde à associatividade 1 (um bloco por "
    "conjunto, e o índice seleciona uma única linha); o mapeamento totalmente associativo "
    "corresponde à associatividade igual ao número de linhas (um único conjunto, sem bits de "
    "índice, e a tag é comparada com todas as linhas); os valores intermediários representam o "
    "mapeamento associativo por conjunto {c:stallings:seç. 4.3}. Foi exatamente o que se fez na "
    "Seção 4, cujos extremos (1 e 64 blocos por conjunto) são as caches de mapeamento direto e "
    "totalmente associativa.")
paragrafo(
    "A parte mais difícil do desenvolvimento foi garantir a contabilização correta do tráfego "
    "com a memória principal. Foi preciso definir com precisão o comportamento de cada caso – "
    "falta de escrita com alocação, substituição de linha suja e gravação das linhas sujas no "
    "fim da simulação – e verificar, com arquivos pequenos cujo resultado pode ser calculado à "
    "mão, que as leituras na MP coincidem com o número de faltas e que as escritas no "
    "write-through coincidem com o número de escritas do arquivo. Também exigiu cuidado tornar "
    "a política aleatória reprodutível, o que foi resolvido com um gerador pseudoaleatório "
    "próprio de semente fixa.")

titulo_secao("8. Referências")
for i, k in enumerate(ORDEM_CIT, start=1):
    pre, tit, pos = REFS[k]
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.first_line_indent = Cm(-0.6)
    p.add_run(f"[{i}] {pre}")
    p.add_run(tit).bold = True
    p.add_run(pos)

anexo = doc.add_section(WD_SECTION.NEW_PAGE)
colunas(anexo, 1)
titulo_secao("Anexo A – Tabelas das Simulações")
paragrafo("As tabelas a seguir apresentam, para cada análise, os parâmetros fixos e os "
          "resultados produzidos pelo simulador. A taxa de acerto é a global.", recuo=False)

CAB_RES = ["Taxa de acerto", "Tempo médio de acesso (ns)", "Leituras na MP", "Escritas na MP"]


def res_cols(r):
    return [pct(r["hit"], 4), br(r["tma"], 4), inteiro(r["leit_mp"]), inteiro(r["escr_mp"])]


def tab_fixos(nome, pares):
    return tabela(f"Parâmetros da simulação – {nome}", ["Parâmetro", "Valor"],
                  pares + [["Tempo de acerto", f"{RES['hit_time']} ns"],
                           ["Tempo de leitura/escrita da MP", f"{RES['tempo_mp']} ns"]], 9)


TAB_ANEXO["T1a"] = tab_fixos("impacto do tamanho da cache", [
    ["Tamanho do bloco", "128 bytes"], ["Política de escrita", "write-through"],
    ["Algoritmo de substituição", "LRU"], ["Associatividade", "4 blocos"]])
TAB_ANEXO["T1b"] = tabela("Resultados da simulação – impacto do tamanho da cache",
                          ["Número de blocos", "Tamanho da cache"] + CAB_RES,
                          [[r["num_linhas"], tam(r["tam_cache"])] + res_cols(r) for r in E1], 9)

TAB_ANEXO["T2a"] = tab_fixos("impacto do tamanho do bloco", [
    ["Tamanho da cache", "8 KB"], ["Política de escrita", "write-through"],
    ["Algoritmo de substituição", "LRU"], ["Associatividade", "2 blocos"]])
TAB_ANEXO["T2b"] = tabela("Resultados da simulação – impacto do tamanho do bloco",
                          ["Tamanho do bloco", "Número de blocos"] + CAB_RES,
                          [[tam(r["tam_linha"]), r["num_linhas"]] + res_cols(r) for r in E2], 9)

TAB_ANEXO["T3a"] = tab_fixos("impacto da associatividade", [
    ["Tamanho do bloco", "128 bytes"], ["Tamanho da cache", "8 KB (64 blocos)"],
    ["Política de escrita", "write-back"], ["Algoritmo de substituição", "LRU"]])
TAB_ANEXO["T3b"] = tabela("Resultados da simulação – impacto da associatividade",
                          ["Associatividade", "Número de conjuntos"] + CAB_RES,
                          [[r["assoc"], r["num_linhas"] // r["assoc"]] + res_cols(r) for r in E3], 9)

TAB_ANEXO["T4a"] = tab_fixos("impacto da política de substituição", [
    ["Tamanho do bloco", "128 bytes"], ["Política de escrita", "write-through"],
    ["Associatividade", "4 blocos"]])
linhas4 = []
for l, a in zip(E4L, E4A):
    linhas4.append([l["num_linhas"], tam(l["tam_cache"]), "LRU"] + res_cols(l))
    linhas4.append([a["num_linhas"], tam(a["tam_cache"]), "Aleatória"] + res_cols(a))
TAB_ANEXO["T4b"] = tabela("Resultados da simulação – impacto da política de substituição",
                          ["Número de blocos", "Tamanho da cache", "Política"] + CAB_RES,
                          linhas4, 8.5)

TAB_ANEXO["T5a"] = tab_fixos("largura de banda da memória", [["Algoritmo de substituição", "LRU"]])
linhas5 = []
for pol_rot, serie in (("write-through", WT), ("write-back", WB)):
    for r in serie:
        linhas5.append([pol_rot, tam(r["tam_cache"]), r["tam_linha"], r["assoc"]] + res_cols(r))
TAB_ANEXO["T5b"] = tabela("Resultados da simulação – largura de banda da memória",
       ["Política", "Cache", "Bloco (B)", "Assoc."] + CAB_RES, linhas5, 8.5)

for p in doc.paragraphs:
    for r in p.runs:
        if "{T" in r.text:
            for k, v in TAB_ANEXO.items():
                r.text = r.text.replace("{" + k + "}", str(v))

ultimo = doc.paragraphs[-1]
if not ultimo.text.strip():
    ultimo._element.getparent().remove(ultimo._element)

doc.save(SAIDA_DOCX)
print(f"Relatório salvo em {SAIDA_DOCX}")

if sys.platform == "win32" and "--sem-pdf" not in sys.argv:
    pdf = SAIDA_DOCX.with_suffix(".pdf")
    ps = (f"$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
          f"$d = $w.Documents.Open('{SAIDA_DOCX}'); $d.SaveAs([ref]'{pdf}', [ref]17); "
          f"$d.Close(); $w.Quit()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True,
                       capture_output=True, timeout=180)
        print(f"PDF salvo em {pdf}")
    except Exception as e:
        print(f"Não foi possível gerar o PDF automaticamente ({e}); exporte pelo Word.")
