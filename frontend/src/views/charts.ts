import { renderLineChart, sparklineMarkup, type ChartPoint } from "../ui/chart.js";
import { deltaChip, emptyState, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import { formatMetric } from "../core/format.js";
import { icons } from "../ui/icons.js";
import { METRICS, metricByKey, metricValue, type MetricDefinition } from "../ui/metrics.js";
import type { AppContext, Measurement, MetricKey, RangeKey } from "../core/types.js";

let selectedMetric: MetricKey = "weight_kg";
let activeRange: RangeKey = "all";

const RANGES: { key: RangeKey; label: string }[] = [
  { key: "all", label: "Всё время" },
  { key: "6m", label: "6 месяцев" },
  { key: "1y", label: "1 год" },
];

function seriesFor(measurements: Measurement[], key: MetricKey): ChartPoint[] {
  return measurements
    .map((measurement) => {
      const value = metricValue(measurement, key);
      return value === null ? null : { date: measurement.measured_at, value };
    })
    .filter((point): point is ChartPoint => point !== null)
    .sort((a, b) => a.date.localeCompare(b.date));
}

function inRange(iso: string, range: RangeKey): boolean {
  if (range === "all") return true;
  const date = new Date(`${iso}T12:00:00`);
  const now = new Date();
  const months = range === "6m" ? 6 : 12;
  const cutoff = new Date(now.getFullYear(), now.getMonth() - months, now.getDate());
  return date >= cutoff;
}

export function renderCharts(ctx: AppContext): HTMLElement {
  const head = viewHead("Динамика показателей", "Графики");

  if (ctx.measurements.length === 0) {
    return h(
      "section",
      { class: "view" },
      head,
      emptyState(
        icons.charts,
        "Пока нет данных",
        "Загрузите первый отчёт InBody, и здесь появятся графики веса, мышц, жира и других показателей.",
        h("a", { class: "btn btn-primary", href: "#/import" }, "Загрузить PDF"),
      ),
    );
  }

  const available = METRICS.filter((metric) => seriesFor(ctx.measurements, metric.key).length > 0);
  if (!available.some((metric) => metric.key === selectedMetric)) {
    selectedMetric = available[0]?.key ?? "weight_kg";
  }

  const rangeRow = h("div", { class: "chip-row" });
  const metricList = h("aside", { class: "card metric-list", "aria-label": "Показатели" });
  const chartTitle = h("h2", null, "");
  const chartValue = h("strong", { class: "chart-value" }, "");
  const chartMeta = h("div", { class: "chart-meta" });
  const chartLegend = h("div", { class: "chart-legend" });
  const chartBox = h("div", { class: "chart-box" });
  const chartNote = h("p", { class: "chart-note muted" });
  const statsRow = h("div", { class: "chart-stats" });

  const chartCard = h(
    "article",
    { class: "card chart-card" },
    h(
      "header",
      { class: "chart-head" },
      h("div", { class: "chart-head-main" }, chartTitle, chartValue, chartMeta, chartLegend),
      rangeRow,
    ),
    chartBox,
    chartNote,
    statsRow,
  );

  const metricButton = (definition: MetricDefinition): HTMLElement => {
    const points = seriesFor(ctx.measurements, definition.key);
    const latest = points[points.length - 1];
    const extras = (definition.extras ?? []).flatMap((extra) => {
      const extraPoints = seriesFor(ctx.measurements, extra.key);
      const extraLatest = extraPoints[extraPoints.length - 1];
      return extraLatest ? [{ extra, latest: extraLatest }] : [];
    });
    const valueText = latest
      ? [
          formatMetric(latest.value, definition.unit, definition.digits),
          ...extras
            .slice(0, 1)
            .map(({ extra, latest: extraLatest }) =>
              formatMetric(extraLatest.value, extra.unit, extra.digits),
            ),
        ].join(" · ")
      : "—";
    return h(
      "button",
      {
        class: `metric-item${definition.key === selectedMetric ? " active" : ""}`,
        type: "button",
        onclick: () => {
          selectedMetric = definition.key;
          paint();
        },
      },
      h("span", { class: "m-label" }, definition.label),
      h("span", { class: "m-value" }, valueText),
      h("span", { class: "spark", html: sparklineMarkup(points) }),
    );
  };

  const statItem = (label: string, value: string): HTMLElement =>
    h(
      "div",
      { class: "chart-stat" },
      h("span", { class: "muted" }, label),
      h("strong", null, value),
    );

  const legendItem = (color: string, label: string): HTMLElement =>
    h(
      "span",
      { class: "chart-legend-item" },
      h("i", { style: `background:${color}` }),
      label,
    );

  function paint(): void {
    rangeRow.replaceChildren(
      ...RANGES.map((range) =>
        h(
          "button",
          {
            class: `chip${activeRange === range.key ? " active" : ""}`,
            type: "button",
            onclick: () => {
              activeRange = range.key;
              paint();
            },
          },
          range.label,
        ),
      ),
    );

    metricList.replaceChildren(...available.map((definition) => metricButton(definition)));

    const definition = metricByKey(selectedMetric);
    const allPoints = seriesFor(ctx.measurements, selectedMetric);
    const points = allPoints.filter((point) => inRange(point.date, activeRange));
    const latest = points[points.length - 1] ?? allPoints[allPoints.length - 1];

    const extrasData = (definition.extras ?? []).map((extra) => {
      const all = seriesFor(ctx.measurements, extra.key);
      const filtered = all.filter((point) => inRange(point.date, activeRange));
      return {
        extra,
        filtered,
        latest: filtered[filtered.length - 1] ?? all[all.length - 1],
      };
    });
    const extrasValue = extrasData
      .flatMap(({ extra, latest: extraLatest }) =>
        extraLatest
          ? [
              `${extra.short ? `${extra.short} ` : ""}${formatMetric(
                extraLatest.value,
                extra.unit,
                extra.digits,
              )}`,
            ]
          : [],
      )
      .join(" · ");

    chartTitle.textContent = definition.label;
    chartValue.textContent = latest
      ? `${formatMetric(latest.value, definition.unit, definition.digits)}${
          extrasValue ? ` · ${extrasValue}` : ""
        }`
      : "—";
    chartMeta.replaceChildren(
      latest
        ? deltaChip(
            latest.value,
            points[points.length - 2]?.value,
            definition.better,
            definition.unit,
            definition.digits,
            "первое измерение",
          )
        : h("span", { class: "muted" }, "нет данных"),
    );
    chartLegend.hidden = !definition.extras?.length;
    chartLegend.replaceChildren(
      legendItem("var(--accent)", `Жир, ${definition.unit}`),
      ...extrasData.map(({ extra }, index) =>
        legendItem(`var(--chart-extra-${index + 1})`, extra.label),
      ),
    );

    if (points.length === 0) {
      chartBox.replaceChildren(
        h("p", { class: "chart-empty" }, "В выбранном периоде нет измерений."),
      );
      chartNote.hidden = true;
      statsRow.replaceChildren();
      return;
    }

    renderLineChart(chartBox, points, {
      unit: definition.unit,
      digits: definition.digits,
      height: 300,
      extras: extrasData
        .filter(({ filtered }) => filtered.length > 0)
        .map(({ extra, filtered }) => ({
          points: filtered,
          unit: extra.unit,
          digits: extra.digits,
        })),
    });

    chartNote.hidden = points.length !== 1;
    chartNote.textContent =
      "Пока одно измерение в выбранном периоде. Динамика появится после следующего импорта.";

    const values = points.map((point) => point.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const average = values.reduce((sum, value) => sum + value, 0) / values.length;
    statsRow.replaceChildren(
      statItem("Минимум", formatMetric(min, definition.unit, definition.digits)),
      statItem("Среднее", formatMetric(average, definition.unit, definition.digits)),
      statItem("Максимум", formatMetric(max, definition.unit, definition.digits)),
      statItem("Измерений", String(points.length)),
    );
  }

  paint();

  return h(
    "section",
    { class: "view" },
    head,
    h("div", { class: "charts-layout" }, metricList, chartCard),
  );
}
