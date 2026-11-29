#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ctype.h>

#define WRITE_THROUGH 0
#define WRITE_BACK    1

#define SUBST_LRU       0
#define SUBST_ALEATORIA 1


typedef struct {
    int      valida;
    int      suja;
    uint32_t tag;
    uint64_t ultimo_uso;
} Linha;


typedef struct {
    int      pol_escrita;
    int      subst;
    uint32_t tam_linha;
    uint32_t num_linhas;
    uint32_t assoc;
    uint32_t num_conjuntos;
    int      bits_deslocamento;
    int      bits_indice;
    Linha   *linhas;
} Cache;


typedef struct {
    uint64_t leituras, escritas;
    uint64_t acertos_leitura, acertos_escrita;
    uint64_t leituras_mp, escritas_mp;
} Estatisticas;

static uint64_t relogio = 0;
static uint64_t estado_rng = 1;


static uint32_t aleatorio(void) {
    estado_rng ^= estado_rng << 13;
    estado_rng ^= estado_rng >> 7;
    estado_rng ^= estado_rng << 17;
    return (uint32_t)(estado_rng >> 32);
}

static int eh_potencia_de_2(long v) { return v > 0 && (v & (v - 1)) == 0; }

static int log2_inteiro(uint32_t v) {
    int n = 0;
    while (v > 1) { v >>= 1; n++; }
    return n;
}

static void erro(const char *msg) {
    fprintf(stderr, "Erro: %s\n", msg);
    exit(1);
}

static void uso(const char *prog) {
    fprintf(stderr,
        "Uso: %s <arquivo> <pol_escrita 0|1> <tam_linha> <num_linhas> <assoc>\n"
        "          <hit_time_ns> <LRU|ALEATORIA> <tempo_mp_ns> [semente]\n"
        "Ex.: %s enderecos.txt 0 64 4096 2 10 LRU 80\n", prog, prog);
    exit(1);
}

static long ler_inteiro(const char *s, const char *nome) {
    char *fim;
    long v = strtol(s, &fim, 10);
    if (*s == '\0' || *fim != '\0' || v < 0) {
        fprintf(stderr, "Erro: valor invalido para %s: '%s'\n", nome, s);
        exit(1);
    }
    return v;
}

static int ler_subst(const char *s) {
    char tmp[32];
    size_t i;
    for (i = 0; s[i] && i < sizeof(tmp) - 1; i++) tmp[i] = (char)toupper((unsigned char)s[i]);
    tmp[i] = '\0';
    if (strcmp(tmp, "LRU") == 0) return SUBST_LRU;
    if (strcmp(tmp, "ALEATORIA") == 0 || strcmp(tmp, "RANDOM") == 0 ||
        strcmp(tmp, "ALEATORIO") == 0 || strcmp(tmp, "RAND") == 0) return SUBST_ALEATORIA;
    erro("politica de substituicao deve ser LRU ou ALEATORIA");
    return -1;
}

static void cache_inicializa(Cache *c, int pol, uint32_t tam_linha,
                             uint32_t num_linhas, uint32_t assoc, int subst) {
    c->pol_escrita       = pol;
    c->subst             = subst;
    c->tam_linha         = tam_linha;
    c->num_linhas        = num_linhas;
    c->assoc             = assoc;
    c->num_conjuntos     = num_linhas / assoc;
    c->bits_deslocamento = log2_inteiro(tam_linha);
    c->bits_indice       = log2_inteiro(c->num_conjuntos);
    c->linhas            = calloc(num_linhas, sizeof(Linha));
    if (!c->linhas) erro("memoria insuficiente para alocar a cache");
}


static Linha *escolhe_vitima(Cache *c, Linha *conj) {
    uint32_t i;
    for (i = 0; i < c->assoc; i++)
        if (!conj[i].valida) return &conj[i];

    if (c->subst == SUBST_ALEATORIA)
        return &conj[aleatorio() % c->assoc];


    {
        Linha *v = &conj[0];
        for (i = 1; i < c->assoc; i++)
            if (conj[i].ultimo_uso < v->ultimo_uso) v = &conj[i];
        return v;
    }
}


static void cache_acessa(Cache *c, Estatisticas *e, uint32_t end, int escrita) {
    uint32_t bloco  = end >> c->bits_deslocamento;
    uint32_t indice = bloco & (c->num_conjuntos - 1);
    uint32_t tag    = (c->bits_indice >= 32) ? 0 : (bloco >> c->bits_indice);
    Linha   *conj   = &c->linhas[(size_t)indice * c->assoc];
    Linha   *alvo   = NULL;
    uint32_t i;

    relogio++;
    if (escrita) e->escritas++; else e->leituras++;

    for (i = 0; i < c->assoc; i++) {
        if (conj[i].valida && conj[i].tag == tag) { alvo = &conj[i]; break; }
    }

    if (alvo) {
        if (escrita) e->acertos_escrita++; else e->acertos_leitura++;
    } else {
        alvo = escolhe_vitima(c, conj);
        if (alvo->valida && alvo->suja)
            e->escritas_mp++;
        e->leituras_mp++;
        alvo->valida = 1;
        alvo->suja   = 0;
        alvo->tag    = tag;
    }

    alvo->ultimo_uso = relogio;

    if (escrita) {
        if (c->pol_escrita == WRITE_THROUGH) e->escritas_mp++;
        else                                 alvo->suja = 1;
    }
}


static void cache_descarrega(Cache *c, Estatisticas *e) {
    uint32_t i;
    for (i = 0; i < c->num_linhas; i++) {
        if (c->linhas[i].valida && c->linhas[i].suja) {
            e->escritas_mp++;
            c->linhas[i].suja = 0;
        }
    }
}

static double taxa(uint64_t parte, uint64_t total) {
    return total ? (double)parte / (double)total : 0.0;
}

int main(int argc, char **argv) {
    const char *arquivo;
    long pol, tam_linha, num_linhas, assoc, hit_time, tempo_mp;
    int subst;
    unsigned long semente = 1;
    Cache c;
    Estatisticas e;
    FILE *f;
    char buf[256];
    unsigned long num_linha = 0;
    double h_leit, h_escr, h_glob, tma;
    uint64_t total;

    if (argc != 9 && argc != 10) uso(argv[0]);

    arquivo    = argv[1];
    pol        = ler_inteiro(argv[2], "politica de escrita");
    tam_linha  = ler_inteiro(argv[3], "tamanho da linha");
    num_linhas = ler_inteiro(argv[4], "numero de linhas");
    assoc      = ler_inteiro(argv[5], "associatividade");
    hit_time   = ler_inteiro(argv[6], "hit time");
    subst      = ler_subst(argv[7]);
    tempo_mp   = ler_inteiro(argv[8], "tempo da memoria principal");
    if (argc == 10) semente = (unsigned long)ler_inteiro(argv[9], "semente");

    if (pol != WRITE_THROUGH && pol != WRITE_BACK)
        erro("politica de escrita deve ser 0 (write-through) ou 1 (write-back)");
    if (!eh_potencia_de_2(tam_linha))  erro("tamanho da linha deve ser potencia de 2");
    if (!eh_potencia_de_2(num_linhas)) erro("numero de linhas deve ser potencia de 2");
    if (!eh_potencia_de_2(assoc) || assoc > num_linhas)
        erro("associatividade deve ser potencia de 2 entre 1 e o numero de linhas");

    estado_rng = (uint64_t)semente * 0x9E3779B97F4A7C15ULL + 1;
    cache_inicializa(&c, (int)pol, (uint32_t)tam_linha, (uint32_t)num_linhas,
                     (uint32_t)assoc, subst);
    memset(&e, 0, sizeof(e));

    f = fopen(arquivo, "r");
    if (!f) { fprintf(stderr, "Erro: nao foi possivel abrir '%s'\n", arquivo); return 1; }

    while (fgets(buf, sizeof(buf), f)) {
        char op = 0, *p = buf, *fim;
        unsigned long end;
        num_linha++;
        while (isspace((unsigned char)*p)) p++;
        if (*p == '\0') continue;
        end = strtoul(p, &fim, 16);
        if (fim == p) {
            fprintf(stderr, "Erro: endereco invalido na linha %lu\n", num_linha);
            return 1;
        }
        while (isspace((unsigned char)*fim)) fim++;
        op = (char)toupper((unsigned char)*fim);
        if (op != 'R' && op != 'W') {
            fprintf(stderr, "Erro: operacao invalida na linha %lu\n", num_linha);
            return 1;
        }
        cache_acessa(&c, &e, (uint32_t)end, op == 'W');
    }
    fclose(f);

    if (c.pol_escrita == WRITE_BACK) cache_descarrega(&c, &e);

    total  = e.leituras + e.escritas;
    h_leit = taxa(e.acertos_leitura, e.leituras);
    h_escr = taxa(e.acertos_escrita, e.escritas);
    h_glob = taxa(e.acertos_leitura + e.acertos_escrita, total);
    tma    = (double)hit_time + (1.0 - h_glob) * (double)tempo_mp;

    printf("===== Parametros de entrada =====\n");
    printf("Arquivo de entrada:              %s\n", arquivo);
    printf("Politica de escrita:             %ld (%s)\n", pol,
           pol == WRITE_THROUGH ? "write-through" : "write-back");
    printf("Tamanho da linha:                %ld bytes\n", tam_linha);
    printf("Numero de linhas:                %ld\n", num_linhas);
    printf("Associatividade:                 %ld linhas por conjunto\n", assoc);
    printf("Numero de conjuntos:             %u\n", c.num_conjuntos);
    printf("Tamanho da cache:                %ld bytes\n", tam_linha * num_linhas);
    printf("Tempo de acerto (hit time):      %ld ns\n", hit_time);
    printf("Politica de substituicao:        %s\n",
           subst == SUBST_LRU ? "LRU" : "ALEATORIA");
    printf("Tempo de leitura/escrita da MP:  %ld ns\n", tempo_mp);
    printf("\n===== Enderecos no arquivo =====\n");
    printf("Leituras:                        %llu\n", (unsigned long long)e.leituras);
    printf("Escritas:                        %llu\n", (unsigned long long)e.escritas);
    printf("Total:                           %llu\n", (unsigned long long)total);
    printf("\n===== Memoria principal =====\n");
    printf("Leituras na MP:                  %llu\n", (unsigned long long)e.leituras_mp);
    printf("Escritas na MP:                  %llu\n", (unsigned long long)e.escritas_mp);
    printf("Total de acessos a MP:           %llu\n",
           (unsigned long long)(e.leituras_mp + e.escritas_mp));
    printf("\n===== Taxa de acerto =====\n");
    printf("Leitura:                         %.4f%% (%llu de %llu)\n", 100.0 * h_leit,
           (unsigned long long)e.acertos_leitura, (unsigned long long)e.leituras);
    printf("Escrita:                         %.4f%% (%llu de %llu)\n", 100.0 * h_escr,
           (unsigned long long)e.acertos_escrita, (unsigned long long)e.escritas);
    printf("Global:                          %.4f%% (%llu de %llu)\n", 100.0 * h_glob,
           (unsigned long long)(e.acertos_leitura + e.acertos_escrita),
           (unsigned long long)total);
    printf("\n===== Desempenho =====\n");
    printf("Tempo medio de acesso:           %.4f ns\n", tma);

    free(c.linhas);
    return 0;
}
