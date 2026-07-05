"""Generate vector PDF figures from consolidated experimental results."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from reportlab.lib import colors
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]


SERIES_COLORS = {
    10: colors.HexColor("#1f77b4"),
    50: colors.HexColor("#2ca02c"),
    100: colors.HexColor("#d62728"),
}

FIGURE_SIZE = (270, 195)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def metric_value(row: dict[str, str], metric: str) -> float:
    return float(row[metric])


def draw_line_chart(
    output: Path,
    rows: list[dict[str, str]],
    metric: str,
    title: str,
    y_label: str,
    y_min: float = 0.0,
    ci_metric: str | None = None,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    width, height = FIGURE_SIZE
    c = canvas.Canvas(str(output), pagesize=(width, height))

    left = 43
    right = width - 19
    bottom = 38
    top = height - 29
    plot_width = right - left
    plot_height = top - bottom

    if ci_metric is None:
        ci_metric = f"{metric}_ci95"

    values = [metric_value(row, metric) for row in rows]
    intervals = [
        float(row.get(ci_metric, "0") or 0)
        for row in rows
    ]
    y_max = max(value + interval for value, interval in zip(values, intervals))
    y_max = y_max * 1.12 if y_max > y_min else y_min + 1.0

    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(width / 2, height - 13, title)
    c.setFont("Helvetica", 7)
    c.drawCentredString(width / 2, 12, "alpha_max")
    c.saveState()
    c.translate(11, height / 2)
    c.rotate(90)
    c.drawCentredString(0, 0, y_label)
    c.restoreState()

    c.setStrokeColor(colors.black)
    c.setLineWidth(0.8)
    c.line(left, bottom, left, top)
    c.line(left, bottom, right, bottom)

    for i in range(5):
        y_value = y_min + (y_max - y_min) * i / 4
        y = bottom + plot_height * i / 4
        c.setStrokeColor(colors.HexColor("#d8dee4"))
        c.setLineWidth(0.4)
        c.line(left, y, right, y)
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 6.5)
        c.drawRightString(left - 4, y - 2, f"{y_value:.2f}")

    alphas = sorted({float(row["alpha_max"]) for row in rows})
    x_positions = {
        alpha: left + plot_width * index / max(1, len(alphas) - 1)
        for index, alpha in enumerate(alphas)
    }
    for alpha, x in x_positions.items():
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 7)
        c.drawCentredString(x, bottom - 12, f"{alpha:.2f}")

    page_sizes = sorted({int(float(row["page_size"])) for row in rows})
    for page_size in page_sizes:
        page_rows = sorted(
            (row for row in rows if int(float(row["page_size"])) == page_size),
            key=lambda row: float(row["alpha_max"]),
        )
        color = SERIES_COLORS[page_size]
        points: list[tuple[float, float, float]] = []
        for row in page_rows:
            value = metric_value(row, metric)
            interval = float(row.get(ci_metric, "0") or 0)
            x = x_positions[float(row["alpha_max"])]
            y = bottom + (value - y_min) / (y_max - y_min) * plot_height
            points.append((x, y, interval))

        c.setStrokeColor(color)
        c.setFillColor(color)
        c.setLineWidth(1.3)
        for start, end in zip(points, points[1:]):
            c.line(start[0], start[1], end[0], end[1])
        for x, y, interval in points:
            if interval > 0:
                low = bottom + (max(y_min, metric_value_from_y(y, y_min, y_max, bottom, plot_height) - interval) - y_min) / (y_max - y_min) * plot_height
                high = bottom + (metric_value_from_y(y, y_min, y_max, bottom, plot_height) + interval - y_min) / (y_max - y_min) * plot_height
                c.setStrokeColor(color)
                c.setLineWidth(0.8)
                c.line(x, low, x, high)
                c.line(x - 3, low, x + 3, low)
                c.line(x - 3, high, x + 3, high)
            c.setFillColor(color)
            c.circle(x, y, 2.6, fill=1, stroke=0)

    legend_x = left + 6
    legend_y = top - 8
    c.setFont("Helvetica", 6.8)
    for offset, page_size in enumerate(page_sizes):
        y = legend_y - 10 * offset
        color = SERIES_COLORS[page_size]
        c.setStrokeColor(color)
        c.setFillColor(color)
        c.line(legend_x, y, legend_x + 11, y)
        c.circle(legend_x + 5.5, y, 1.8, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.drawString(legend_x + 15, y - 2, f"P={page_size}")

    c.showPage()
    c.save()


def metric_value_from_y(y: float, y_min: float, y_max: float, bottom: float, plot_height: float) -> float:
    return y_min + (y - bottom) / plot_height * (y_max - y_min)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "results.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "figures")
    args = parser.parse_args()

    rows = read_rows(args.input)
    draw_line_chart(
        args.output_dir / "busca_sucesso.pdf",
        rows,
        "avg_success_accesses",
        "Buscas com sucesso",
        "Paginas por busca",
    )
    draw_line_chart(
        args.output_dir / "busca_sem_sucesso.pdf",
        rows,
        "avg_failure_accesses",
        "Buscas sem sucesso",
        "Paginas por busca",
    )
    draw_line_chart(
        args.output_dir / "utilizacao_espaco.pdf",
        rows,
        "space_utilization",
        "Utilizacao real de espaco",
        "Registros/capacidade",
    )
    draw_line_chart(
        args.output_dir / "percentual_overflow.pdf",
        rows,
        "overflow_percentage",
        "Paginas de overflow",
        "Overflow (%)",
    )
    draw_line_chart(
        args.output_dir / "custo_insercao.pdf",
        rows,
        "avg_insert_accesses",
        "Custo medio de insercao",
        "Paginas por insercao",
    )
    draw_line_chart(
        args.output_dir / "cadeias_overflow.pdf",
        rows,
        "p95_overflow_chain_length",
        "P95 das cadeias de overflow",
        "Paginas de overflow",
    )


if __name__ == "__main__":
    main()
