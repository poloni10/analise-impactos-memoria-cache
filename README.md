# Análise dos Impactos na Memória Cache

Trabalho de Arquitetura e Organização de Computadores – Engenharia de Computação, UCS.

Autores: Guilherme Luchesi Poloni e Arthur Cantele Palmira.

Simulador de memória cache totalmente configurável (política de escrita, tamanho do bloco, número de linhas, associatividade, política de substituição e tempos de acesso) e análise do efeito desses parâmetros sobre a taxa de acerto, o tempo médio de acesso e o tráfego com a memória principal.

## Relatório

`Relatorio_Analise_dos_Impactos_na_Memoria_Cache.pdf` (também em `.docx`).

## Arquivos

| Arquivo | Descrição |
|---|---|
| `simula_cache.c` | Simulador de cache (linguagem C) |
| `rodar_experimentos.py` | Executa as análises do enunciado e gera `resultados/` e `graficos/` |
| `gerar_relatorio.py` | Monta o relatório a partir dos resultados |
| `gerar_trace_programa.c` | Programa real instrumentado que registra os endereços acessados (`traces/`) |
| `resultados/` | Resultados em JSON e saída completa do simulador em cada execução |
| `graficos/` | Gráficos usados no relatório |

## Compilar e executar

```
gcc -O2 -std=c99 -o simula_cache simula_cache.c

simula_cache <arquivo> <pol_escrita> <tam_linha> <num_linhas> <assoc> <hit_time_ns> <LRU|ALEATORIA> <tempo_mp_ns>
```

- `pol_escrita`: 0 = write-through, 1 = write-back
- `tam_linha`, `num_linhas`, `assoc`: potências de 2 (`assoc` entre 1 e `num_linhas`)

Exemplo (write-through, linha de 128 bytes, 64 linhas, 4 vias, acerto de 4 ns, LRU, memória principal de 60 ns):

```
simula_cache traces/trace_programa_51200.txt 0 128 64 4 4 LRU 60
```

## Reproduzir os experimentos

```
pip install matplotlib python-docx
python rodar_experimentos.py <arquivo_de_enderecos> [arquivo_de_teste]
python gerar_relatorio.py
```

## Sobre os endereços

Os endereços em `traces/` foram obtidos pela execução instrumentada de um programa real em C (`gerar_trace_programa.c`): histograma, multiplicação de matrizes, quicksort com buscas binárias, árvore binária de busca, lista encadeada e tabela hash. Cada leitura e escrita nos dados do programa é registrada, e os endereços são realocados para 32 bits preservando regiões (dados, heap e pilha), deslocamentos e tamanhos. O relatório descreve isso na Seção 1.

Para regenerar os arquivos:

```
gcc -O0 -o gerar_trace_programa gerar_trace_programa.c
gerar_trace_programa traces/trace_programa_51200.txt traces/trace_programa_100.txt
```
