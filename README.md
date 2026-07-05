# Avaliacao Experimental do Hash Linear

Trabalho pratico de Estruturas de Dados e Algoritmos II.

Aluno: Guilherme Neves Rosa Ribeiro  
Matricula: 224116475

## Organizacao

- `app.py`: interface web em Streamlit para visualizar a execucao e os resultados.
- `src/linear_hash.py`: implementacao do Hash Linear em memoria.
- `scripts/run_experiments.py`: executa a bateria experimental pedida.
- `scripts/make_figures.py`: gera os graficos em PDF.
- `tests/`: testes automatizados da implementacao principal.
- `data/results.csv`: resultados consolidados com medias, desvios padrao e IC95.
- `data/results_by_seed.csv`: resultados brutos de cada semente.
- `figures/`: graficos usados no artigo.
- `article/`: fonte LaTeX no padrao SBC e PDF compilado.
- `requirements.txt`: dependencia da interface web.
- `mata54-2026-1-trabalho.pdf`: especificacao original do trabalho.

## Interface Web

A interface foi feita em Streamlit e permite acompanhar o comportamento do
Hash Linear sem precisar executar a bateria completa de 100.000 insercoes.

Para iniciar:

```bash
python -m streamlit run app.py
```

Se o Streamlit nao estiver instalado no ambiente usado:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Abas disponiveis:

- `Execucao interativa`: simula insercoes com `P`, `alpha_max`, semente e
  quantidade de registros configuraveis. Mostra ponteiro de split, base `N`,
  carga alocada, paginas primarias, paginas de overflow, timeline de operacoes e
  visualizacao dos buckets.
- `Busca e buckets`: executa uma busca sobre o estado escolhido, mostra o
  bucket consultado, quantidade de paginas acessadas e caminho percorrido na
  cadeia primaria/overflow.
- `Resultados oficiais`: carrega `data/results.csv`, mostra a tabela final dos
  9 experimentos da especificacao com variabilidade entre sementes e graficos
  SVG comparando custos de busca, utilizacao de espaco e overflow.
- `Artefatos`: lista os principais arquivos do projeto e permite baixar o PDF
  final do artigo.

## Dependencias

Os testes e experimentos usam apenas a biblioteca padrao do Python. A interface
web e a geracao de figuras usam as dependencias em `requirements.txt`:

```bash
python -m pip install -r requirements.txt
```

## Testes

Os testes usam apenas a biblioteca padrao do Python:

```bash
python -m unittest discover -s tests
```

## Reproducao

Use Python 3:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python scripts/run_experiments.py
python scripts/make_figures.py
cd article
pdflatex -interaction=nonstopmode -jobname=trabalho_hash_linear_guilherme_ribeiro main.tex
pdflatex -interaction=nonstopmode -jobname=trabalho_hash_linear_guilherme_ribeiro main.tex
```

Por padrao, `scripts/run_experiments.py` executa a bateria exigida pelo
enunciado:

- `P = 10, 50, 100`;
- `alpha_max = 0.60, 0.75, 0.90`;
- 100.000 insercoes por configuracao e semente;
- 5.000 buscas por chaves existentes;
- 5.000 buscas por chaves inexistentes;
- 5 sementes: `224116475` a `224116479`.

O script grava `data/results_by_seed.csv` com as 45 execucoes individuais e
`data/results.csv` com as 9 configuracoes consolidadas. Para cada metrica
numerica consolidada, a coluna principal contem a media; as colunas `_std` e
`_ci95` contem, respectivamente, o desvio padrao amostral e a semi-amplitude do
intervalo de confianca de 95%.

Para uma execucao menor de teste:

```bash
python scripts/run_experiments.py --records 1000 --searches 100 --seed-count 2 --output tmp/eval_smoke_results.csv --raw-output tmp/eval_smoke_by_seed.csv
python scripts/make_figures.py --input tmp/eval_smoke_results.csv --output-dir tmp/figures_smoke
```

O fator de carga usado para disparar splits segue a formula do enunciado:
`registros / (paginas alocadas * P)`, contando paginas primarias e de overflow.
Essa escolha difere da definicao classica baseada apenas nos buckets primarios.
