"""Streamlit interface for the Linear Hashing project."""

from __future__ import annotations

import csv
import html
import random
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from linear_hash import LinearHash


RESULTS_PATH = ROOT / "data" / "results.csv"
ARTICLE_PATH = ROOT / "article" / "trabalho_hash_linear_guilherme_ribeiro.pdf"


def format_float(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def metric_card(label: str, value: str) -> str:
    return (
        "<div class='lh-card'>"
        f"<span>{html.escape(label)}</span>"
        f"<strong>{html.escape(value)}</strong>"
        "</div>"
    )


def read_results() -> list[dict[str, float | str]]:
    rows: list[dict[str, float | str]] = []
    if not RESULTS_PATH.exists():
        return rows
    with RESULTS_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            converted = {}
            for key, value in row.items():
                try:
                    converted[key] = float(value)
                except ValueError:
                    converted[key] = value
            rows.append(converted)
    return rows


@st.cache_data(show_spinner=False)
def build_demo(page_capacity: int, alpha_max: float, records: int, seed: int) -> tuple[list[int], list[dict[str, float]]]:
    rng = random.Random(seed)
    keys = rng.sample(range(1, max(1_000_000, records * 20)), records)
    table = LinearHash(page_capacity=page_capacity, alpha_max=alpha_max)
    timeline: list[dict[str, float]] = []

    for step, key in enumerate(keys, 1):
        before_accesses = table.page_accesses
        before_splits = table.split_count
        target_bucket = table._bucket_index(key)
        table.insert(key)
        timeline.append(
            {
                "passo": step,
                "chave": key,
                "bucket_inicial": target_bucket,
                "acessos_operacao": table.page_accesses - before_accesses,
                "splits_operacao": table.split_count - before_splits,
                "registros": table.total_records,
                "primarias": table.primary_pages,
                "overflow": table.overflow_pages,
                "paginas": table.total_pages,
                "base": table.base,
                "ponteiro": table.split_pointer,
                "carga": table.load_factor,
                "overflow_percent": table.overflow_percentage,
            }
        )

    return keys, timeline


@st.cache_data(show_spinner=False)
def build_table_at_step(page_capacity: int, alpha_max: float, keys: tuple[int, ...], step: int) -> LinearHash:
    table = LinearHash(page_capacity=page_capacity, alpha_max=alpha_max)
    for key in keys[:step]:
        table.insert(key)
    return table


def bucket_rows(table: LinearHash, limit: int = 80) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for bucket_id, chain in enumerate(table.buckets[:limit]):
        page_loads = [len(page.records) for page in chain]
        rows.append(
            {
                "Bucket": str(bucket_id),
                "Paginas": str(len(chain)),
                "Overflow": str(max(0, len(chain) - 1)),
                "Registros": str(sum(page_loads)),
                "Carga por pagina": " | ".join(str(load) for load in page_loads),
            }
        )
    return rows


def bucket_svg(table: LinearHash, limit: int = 90) -> str:
    bucket_count = min(limit, table.primary_pages)
    if bucket_count == 0:
        return ""

    records = [sum(len(page.records) for page in chain) for chain in table.buckets[:bucket_count]]
    chains = [len(chain) for chain in table.buckets[:bucket_count]]
    max_records = max(max(records), table.page_capacity)
    width = 940
    height = 260
    left = 42
    top = 24
    chart_height = 176
    gap = 2
    bar_width = max(3, (width - left - 28 - gap * bucket_count) / bucket_count)

    parts = [
        f"<svg viewBox='0 0 {width} {height}' class='lh-svg' role='img'>",
        "<rect x='0' y='0' width='940' height='260' rx='8' fill='#ffffff'/>",
        "<line x1='42' y1='200' x2='912' y2='200' stroke='#d0d7de'/>",
        "<text x='42' y='18' font-size='13' fill='#24292f'>Ocupacao dos buckets no passo selecionado</text>",
    ]

    for index, value in enumerate(records):
        x = left + index * (bar_width + gap)
        bar_height = (value / max_records) * chart_height
        y = top + chart_height - bar_height
        color = "#0969da" if chains[index] == 1 else "#cf222e"
        parts.append(
            f"<rect x='{x:.2f}' y='{y:.2f}' width='{bar_width:.2f}' height='{bar_height:.2f}' fill='{color}'/>"
        )

    pointer = table.split_pointer
    if pointer < bucket_count:
        x = left + pointer * (bar_width + gap) + bar_width / 2
        parts.append(f"<line x1='{x:.2f}' y1='22' x2='{x:.2f}' y2='204' stroke='#6f42c1' stroke-width='2'/>")
        parts.append(f"<text x='{x + 4:.2f}' y='38' font-size='12' fill='#6f42c1'>p={pointer}</text>")

    parts.extend(
        [
            "<rect x='650' y='216' width='12' height='12' fill='#0969da'/>",
            "<text x='668' y='226' font-size='12' fill='#24292f'>bucket sem overflow</text>",
            "<rect x='798' y='216' width='12' height='12' fill='#cf222e'/>",
            "<text x='816' y='226' font-size='12' fill='#24292f'>bucket com overflow</text>",
            "</svg>",
        ]
    )
    return "".join(parts)


def line_chart_svg(rows: list[dict[str, float]], metric: str, title: str, y_label: str) -> str:
    if not rows:
        return ""

    colors = {10: "#0969da", 50: "#1a7f37", 100: "#cf222e"}
    width = 920
    height = 330
    left = 70
    right = 870
    top = 44
    bottom = 272
    alphas = sorted({row["alpha_max"] for row in rows})
    page_sizes = sorted({int(row["page_size"]) for row in rows})
    values = [row[metric] for row in rows]
    y_max = max(values) * 1.12 if values else 1.0
    y_min = 0.0

    def point(alpha: float, value: float) -> tuple[float, float]:
        x = left + (right - left) * alphas.index(alpha) / max(1, len(alphas) - 1)
        y = bottom - (bottom - top) * (value - y_min) / max(0.0001, y_max - y_min)
        return x, y

    parts = [
        f"<svg viewBox='0 0 {width} {height}' class='lh-svg' role='img'>",
        "<rect x='0' y='0' width='920' height='330' rx='8' fill='#ffffff'/>",
        f"<text x='{width / 2}' y='25' text-anchor='middle' font-size='17' font-weight='700' fill='#24292f'>{html.escape(title)}</text>",
        f"<text x='20' y='{height / 2}' transform='rotate(-90 20 {height / 2})' text-anchor='middle' font-size='12' fill='#57606a'>{html.escape(y_label)}</text>",
        "<line x1='70' y1='272' x2='870' y2='272' stroke='#8c959f'/>",
        "<line x1='70' y1='44' x2='70' y2='272' stroke='#8c959f'/>",
    ]

    for tick in range(5):
        value = y_min + (y_max - y_min) * tick / 4
        y = bottom - (bottom - top) * tick / 4
        parts.append(f"<line x1='70' y1='{y:.2f}' x2='870' y2='{y:.2f}' stroke='#d8dee4'/>")
        parts.append(f"<text x='62' y='{y + 4:.2f}' text-anchor='end' font-size='11' fill='#57606a'>{value:.2f}</text>")

    for alpha in alphas:
        x, _ = point(alpha, y_min)
        parts.append(f"<text x='{x:.2f}' y='294' text-anchor='middle' font-size='12' fill='#57606a'>{alpha:.2f}</text>")

    for page_size in page_sizes:
        series = sorted(
            [row for row in rows if int(row["page_size"]) == page_size],
            key=lambda row: row["alpha_max"],
        )
        points = [point(row["alpha_max"], row[metric]) for row in series]
        path = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        color = colors.get(page_size, "#57606a")
        parts.append(f"<polyline points='{path}' fill='none' stroke='{color}' stroke-width='3'/>")
        for x, y in points:
            parts.append(f"<circle cx='{x:.2f}' cy='{y:.2f}' r='5' fill='{color}'/>")

    legend_x = 715
    for index, page_size in enumerate(page_sizes):
        y = 58 + index * 20
        color = colors.get(page_size, "#57606a")
        parts.append(f"<line x1='{legend_x}' y1='{y}' x2='{legend_x + 24}' y2='{y}' stroke='{color}' stroke-width='3'/>")
        parts.append(f"<circle cx='{legend_x + 12}' cy='{y}' r='4' fill='{color}'/>")
        parts.append(f"<text x='{legend_x + 32}' y='{y + 4}' font-size='12' fill='#24292f'>P = {page_size}</text>")

    parts.append("<text x='470' y='318' text-anchor='middle' font-size='12' fill='#57606a'>alpha_max</text>")
    parts.append("</svg>")
    return "".join(parts)


def trace_search(table: LinearHash, key: int) -> tuple[bool, int, int, list[dict[str, str]]]:
    bucket = table._bucket_index(key)
    rows: list[dict[str, str]] = []
    for page_index, page in enumerate(table.buckets[bucket]):
        found = key in page.records
        rows.append(
            {
                "Pagina": "primaria" if page_index == 0 else f"overflow {page_index}",
                "Registros": str(len(page.records)),
                "Amostra": ", ".join(str(value) for value in page.records[:8]),
                "Resultado": "encontrou" if found else "continua",
            }
        )
        if found:
            return True, bucket, page_index + 1, rows
    return False, bucket, len(rows), rows


def render_css() -> None:
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.4rem; max-width: 1180px; }
        .lh-card-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.65rem;
            margin: 0.75rem 0 1rem 0;
        }
        .lh-card {
            border: 1px solid #d0d7de;
            border-radius: 8px;
            padding: 0.75rem 0.85rem;
            background: #ffffff;
        }
        .lh-card span {
            display: block;
            color: #57606a;
            font-size: 0.78rem;
            line-height: 1.2;
        }
        .lh-card strong {
            color: #24292f;
            display: block;
            font-size: 1.35rem;
            margin-top: 0.2rem;
        }
        .lh-svg {
            width: 100%;
            height: auto;
            border: 1px solid #d0d7de;
            border-radius: 8px;
            margin: 0.25rem 0 0.75rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(page_title="Hash Linear", page_icon="LH", layout="wide")
    render_css()

    st.title("Hash Linear - execucao e resultados")

    with st.sidebar:
        st.header("Parametros")
        page_capacity = st.selectbox("Tamanho da pagina (P)", [10, 50, 100], index=1)
        alpha_max = st.selectbox("Limite do fator de carga", [0.60, 0.75, 0.90], index=1, format_func=lambda x: f"{x:.2f}")
        records = st.slider("Insercoes no modo visual", 20, 1000, 160, step=20)
        seed = st.number_input("Semente", min_value=1, max_value=999_999_999, value=224116475, step=1)

    keys, timeline = build_demo(page_capacity, alpha_max, records, int(seed))
    step = st.slider("Passo visualizado", 1, records, records)
    table = build_table_at_step(page_capacity, alpha_max, tuple(keys), step)
    current = timeline[step - 1]

    cards = [
        metric_card("Registros inseridos", str(table.total_records)),
        metric_card("Paginas primarias", str(table.primary_pages)),
        metric_card("Paginas de overflow", str(table.overflow_pages)),
        metric_card("Carga alocada", format_float(table.load_factor, 3)),
        metric_card("Ponteiro p", str(table.split_pointer)),
        metric_card("Base N", str(table.base)),
        metric_card("Splits acumulados", str(table.split_count)),
        metric_card("Overflow", f"{format_float(table.overflow_percentage, 2)}%"),
    ]
    st.markdown("<div class='lh-card-grid'>" + "".join(cards) + "</div>", unsafe_allow_html=True)

    tab_execution, tab_search, tab_results, tab_artifacts = st.tabs(
        ["Execucao interativa", "Busca e buckets", "Resultados oficiais", "Artefatos"]
    )

    with tab_execution:
        left, right = st.columns([1.25, 1])
        with left:
            st.markdown(bucket_svg(table), unsafe_allow_html=True)
            if table.primary_pages > 90:
                st.caption("A visualizacao mostra os primeiros 90 buckets para manter o painel legivel.")
        with right:
            st.subheader("Ultima operacao")
            st.table(
                [
                    {"Metrica": "Chave inserida", "Valor": str(int(current["chave"]))},
                    {"Metrica": "Bucket calculado antes do insert", "Valor": str(int(current["bucket_inicial"]))},
                    {"Metrica": "Acessos de pagina na operacao", "Valor": str(int(current["acessos_operacao"]))},
                    {"Metrica": "Splits disparados", "Valor": str(int(current["splits_operacao"]))},
                ]
            )

        st.subheader("Linha do tempo")
        last_rows = timeline[max(0, step - 25):step]
        st.table(
            [
                {
                    "Passo": int(row["passo"]),
                    "Chave": int(row["chave"]),
                    "Bucket": int(row["bucket_inicial"]),
                    "Acessos": int(row["acessos_operacao"]),
                    "Splits": int(row["splits_operacao"]),
                    "Primarias": int(row["primarias"]),
                    "Overflow": int(row["overflow"]),
                    "Carga": format_float(row["carga"], 3),
                }
                for row in last_rows
            ]
        )

    with tab_search:
        existing_key = keys[min(step - 1, len(keys) - 1)]
        search_mode = st.radio("Chave para buscar", ["chave existente do passo", "chave informada"], horizontal=True)
        if search_mode == "chave existente do passo":
            key_to_search = existing_key
            st.caption(f"Usando a chave {key_to_search}, que ja foi inserida ate o passo selecionado.")
        else:
            key_to_search = st.number_input("Chave", value=existing_key, step=1)

        found, bucket, accesses, path_rows = trace_search(table, int(key_to_search))
        result_cards = [
            metric_card("Resultado", "encontrada" if found else "nao encontrada"),
            metric_card("Bucket consultado", str(bucket)),
            metric_card("Paginas acessadas", str(accesses)),
            metric_card("Tamanho da cadeia", str(len(table.buckets[bucket]))),
        ]
        st.markdown("<div class='lh-card-grid'>" + "".join(result_cards) + "</div>", unsafe_allow_html=True)

        left, right = st.columns([1, 1])
        with left:
            st.subheader("Caminho da busca")
            st.table(path_rows)
        with right:
            st.subheader("Bucket selecionado")
            chain = table.buckets[bucket]
            st.table(
                [
                    {
                        "Pagina": "primaria" if index == 0 else f"overflow {index}",
                        "Ocupacao": f"{len(page.records)}/{table.page_capacity}",
                        "Registros": ", ".join(str(value) for value in page.records[:12]),
                    }
                    for index, page in enumerate(chain)
                ]
            )

        st.subheader("Resumo dos buckets")
        st.table(bucket_rows(table))

    with tab_results:
        rows = read_results()
        if not rows:
            st.warning("Arquivo data/results.csv nao encontrado. Execute scripts/run_experiments.py.")
        else:
            st.subheader("Bateria oficial da especificacao")
            st.table(
                [
                    {
                        "P": int(row["page_size"]),
                        "alpha_max": format_float(row["alpha_max"], 2),
                        "Sementes": int(row.get("seed_count", 1)),
                        "Busca+": format_float(row["avg_success_accesses"], 2),
                        "IC95 Busca+": f"+/- {format_float(row.get('avg_success_accesses_ci95', 0.0), 2)}",
                        "Busca-": format_float(row["avg_failure_accesses"], 2),
                        "IC95 Busca-": f"+/- {format_float(row.get('avg_failure_accesses_ci95', 0.0), 2)}",
                        "Primarias": format_float(row["primary_pages"], 1),
                        "Overflow": format_float(row["overflow_pages"], 1),
                        "Utilizacao": f"{format_float(100 * row['space_utilization'], 2)}%",
                        "Overflow %": f"{format_float(row['overflow_percentage'], 2)}%",
                        "Insercao": format_float(row["avg_insert_accesses"], 2),
                    }
                    for row in rows
                ]
            )
            st.markdown(
                line_chart_svg(rows, "avg_success_accesses", "Custo medio de buscas com sucesso", "Paginas por busca"),
                unsafe_allow_html=True,
            )
            st.markdown(
                line_chart_svg(rows, "avg_failure_accesses", "Custo medio de buscas sem sucesso", "Paginas por busca"),
                unsafe_allow_html=True,
            )
            st.markdown(
                line_chart_svg(rows, "overflow_percentage", "Percentual de paginas de overflow", "Overflow (%)"),
                unsafe_allow_html=True,
            )

    with tab_artifacts:
        st.subheader("Arquivos do projeto")
        st.write("O app usa a mesma implementacao e os mesmos resultados usados no artigo.")
        st.table(
            [
                {"Arquivo": "src/linear_hash.py", "Conteudo": "Implementacao do Hash Linear"},
                {"Arquivo": "scripts/run_experiments.py", "Conteudo": "Bateria experimental oficial"},
                {"Arquivo": "data/results.csv", "Conteudo": "Resultados consolidados"},
                {"Arquivo": "article/main.tex", "Conteudo": "Fonte LaTeX no padrao SBC"},
                {"Arquivo": "article/trabalho_hash_linear_guilherme_ribeiro.pdf", "Conteudo": "Artigo final"},
            ]
        )
        if ARTICLE_PATH.exists():
            st.download_button(
                "Baixar artigo PDF",
                data=ARTICLE_PATH.read_bytes(),
                file_name=ARTICLE_PATH.name,
                mime="application/pdf",
            )


if __name__ == "__main__":
    main()
