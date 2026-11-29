#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#define MAXN 400000
#define TEXTO 1024
#define DIM 16
#define NV 256
#define NNOS 150
#define NLISTA 600
#define BASE_LISTA 400
#define TAB 8192
#define NHASH_INS 2000
#define NHASH_BUSCA 1000
#define POOL_BYTES 131072
#define TOTAL 51200
#define AMOSTRA 100
#define DESLOCAMENTO_AMOSTRA 20000
#define BASE_DADOS 0x0020a000u
#define BASE_HEAP 0x05fea000u
#define BASE_PILHA 0x7fffeff0u

typedef struct { int key; int val; int esq; int dir; } No;

typedef struct {
    unsigned char texto[TEXTO];
    int hist[256];
    int A[DIM][DIM];
    int B[DIM][DIM];
    int C[DIM][DIM];
    int v[NV];
    int perm[NLISTA];
    int tab[TAB];
    int raiz;
    int proximo;
    int soma;
} Dados;

static Dados g;
static unsigned char *heap;
static uintptr_t topo_pilha;
static uint32_t ends[MAXN];
static char ops[MAXN];
static long n;
static unsigned semente = 12345u;

static uint32_t rebase(const void *p) {
    uintptr_t a = (uintptr_t)p;
    if (a >= (uintptr_t)&g && a < (uintptr_t)&g + sizeof g)
        return BASE_DADOS + (uint32_t)(a - (uintptr_t)&g);
    if (a >= (uintptr_t)heap && a < (uintptr_t)heap + POOL_BYTES)
        return BASE_HEAP + (uint32_t)(a - (uintptr_t)heap);
    return BASE_PILHA - (uint32_t)(topo_pilha - a);
}

static void reg(const void *p, char op) {
    if (n < MAXN) { ends[n] = rebase(p); ops[n] = op; }
    n++;
}

#define LD(x) (reg(&(x), 'R'), (x))
#define ST(x, val) do { __typeof__(x) t_ = (val); reg(&(x), 'W'); (x) = t_; } while (0)

static unsigned rnd(void) {
    semente = semente * 1103515245u + 12345u;
    return (semente >> 16) & 0x7fff;
}

static No *nos(void) { return (No *)heap; }

static int aloca(int key, int val) {
    int idx = LD(g.proximo);
    ST(g.proximo, idx + 1);
    ST(nos()[idx].key, key);
    ST(nos()[idx].val, val);
    ST(nos()[idx].esq, -1);
    ST(nos()[idx].dir, -1);
    return idx;
}

static void insere(int key, int val) {
    int cur = LD(g.raiz);
    if (cur < 0) { int novo = aloca(key, val); ST(g.raiz, novo); return; }
    for (;;) {
        int k = LD(nos()[cur].key);
        int *prox = key < k ? &nos()[cur].esq : &nos()[cur].dir;
        int nx = LD(*prox);
        if (nx < 0) { int novo = aloca(key, val); ST(*prox, novo); return; }
        cur = nx;
    }
}

static int busca(int key) {
    int cur = LD(g.raiz);
    while (cur >= 0) {
        int k = LD(nos()[cur].key);
        if (k == key) return LD(nos()[cur].val);
        cur = key < k ? LD(nos()[cur].esq) : LD(nos()[cur].dir);
    }
    return -1;
}

static void qs(int lo, int hi) {
    int pivot, i, j;
    if (lo >= hi) return;
    ST(pivot, LD(g.v[hi]));
    ST(i, lo - 1);
    for (j = lo; j < hi; j++) {
        if (LD(g.v[j]) < LD(pivot)) {
            int ii = LD(i) + 1;
            int t, u;
            ST(i, ii);
            t = LD(g.v[ii]);
            u = LD(g.v[j]);
            ST(g.v[ii], u);
            ST(g.v[j], t);
        }
    }
    {
        int ip = LD(i) + 1;
        int t = LD(g.v[ip]);
        int u = LD(g.v[hi]);
        ST(g.v[ip], u);
        ST(g.v[hi], t);
        qs(lo, ip - 1);
        qs(ip + 1, hi);
    }
}

static int busca_binaria(int key) {
    int lo = 0, hi = NV - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        int x = LD(g.v[mid]);
        if (x == key) return mid;
        if (x < key) lo = mid + 1; else hi = mid - 1;
    }
    return -1;
}

static int pos_hash(int key) {
    return (int)(((unsigned)key * 2654435761u) >> 19);
}

static void hash_insere(int key) {
    int h = pos_hash(key);
    for (;;) {
        int x = LD(g.tab[h]);
        if (x == 0 || x == key) { ST(g.tab[h], key); return; }
        h = (h + 1) % TAB;
    }
}

static int hash_busca(int key) {
    int h = pos_hash(key);
    for (;;) {
        int x = LD(g.tab[h]);
        if (x == key) return 1;
        if (x == 0) return 0;
        h = (h + 1) % TAB;
    }
}

static void salva(const char *nome, long ini, long qtd) {
    FILE *f = fopen(nome, "w");
    long i;
    if (!f) { fprintf(stderr, "nao foi possivel criar %s\n", nome); exit(1); }
    for (i = ini; i < ini + qtd; i++) fprintf(f, "%08x %c\n", ends[i], ops[i]);
    fclose(f);
}

int main(int argc, char **argv) {
    volatile int marca = 0;
    int i, j, k;
    topo_pilha = (uintptr_t)&marca;
    heap = malloc(POOL_BYTES);
    if (!heap) return 1;
    memset(heap, 0, POOL_BYTES);

    for (i = 0; i < TEXTO; i++) ST(g.texto[i], (unsigned char)(rnd() % 26 + 'a'));
    for (i = 0; i < TEXTO; i++) {
        int c = LD(g.texto[i]);
        int h = LD(g.hist[c]);
        ST(g.hist[c], h + 1);
    }

    for (i = 0; i < DIM; i++)
        for (j = 0; j < DIM; j++) {
            ST(g.A[i][j], (int)(rnd() % 10));
            ST(g.B[i][j], (int)(rnd() % 10));
        }
    for (i = 0; i < DIM; i++)
        for (j = 0; j < DIM; j++) {
            int s = 0;
            for (k = 0; k < DIM; k++) s += LD(g.A[i][k]) * LD(g.B[k][j]);
            ST(g.C[i][j], s);
        }

    for (i = 0; i < NV; i++) ST(g.v[i], (int)(rnd() % 1000));
    qs(0, NV - 1);
    for (i = 0; i < NV; i++) {
        int alvo = LD(g.v[(i * 7) % NV]);
        int pos = busca_binaria(alvo);
        ST(g.soma, LD(g.soma) + pos);
    }

    ST(g.raiz, -1);
    ST(g.proximo, 0);
    for (i = 0; i < NNOS; i++) insere((int)(rnd() % 5000), i);
    for (i = 0; i < NNOS; i++) {
        int r = busca((int)(rnd() % 5000));
        ST(g.soma, LD(g.soma) + r);
    }

    for (i = 0; i < NLISTA; i++) ST(g.perm[i], i);
    for (i = NLISTA - 1; i > 0; i--) {
        int a = (int)(rnd() % (i + 1));
        int pi = LD(g.perm[i]);
        int pa = LD(g.perm[a]);
        ST(g.perm[i], pa);
        ST(g.perm[a], pi);
    }
    for (i = 0; i < NLISTA; i++) {
        int idx = BASE_LISTA + LD(g.perm[i]);
        int prox = i + 1 < NLISTA ? BASE_LISTA + LD(g.perm[i + 1]) : -1;
        ST(nos()[idx].key, i);
        ST(nos()[idx].val, (int)(rnd() % 100));
        ST(nos()[idx].esq, prox);
    }
    for (k = 0; k < 3; k++) {
        int cur = BASE_LISTA + LD(g.perm[0]);
        int s = 0;
        while (cur >= 0) {
            s += LD(nos()[cur].val);
            cur = LD(nos()[cur].esq);
        }
        ST(g.soma, LD(g.soma) + s);
    }

    for (i = 0; i < NHASH_INS; i++) hash_insere((int)(rnd() * 32768u + rnd() + 1));
    for (i = 0; i < NHASH_BUSCA; i++) {
        int achou = hash_busca((int)(rnd() * 32768u + rnd() + 1));
        ST(g.soma, LD(g.soma) + achou);
    }

    printf("acessos registrados: %ld\n", n);
    if (n < TOTAL || n > MAXN) { fprintf(stderr, "ajuste os parametros: %ld acessos\n", n); return 1; }
    if (argc != 3) { fprintf(stderr, "uso: %s <saida_51200> <saida_100>\n", argv[0]); return 1; }
    salva(argv[1], 0, TOTAL);
    salva(argv[2], DESLOCAMENTO_AMOSTRA, AMOSTRA);
    printf("soma de verificacao do programa: %d\n", g.soma);
    return 0;
}
