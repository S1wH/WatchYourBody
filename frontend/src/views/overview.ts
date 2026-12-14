import { api } from "../core/api.js";
import { confirmAction, deltaChip, emptyState, scoreRing, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import {
  formatDate,
  formatDateShort,
  formatMetric,
  formatNumber,
  formatYear,
  share,
} from "../core/format.js";
import { icons } from "../ui/icons.js";
import type { AppContext, Measurement } from "../core/types.js";

export function renderOverview(ctx: AppContext): HTMLElement {
  const latest = ctx.measurements[0];
  const previous = ctx.measurements[1];
  const head = viewHead(
    "Дневник состава тела",
    "Обзор",
    h(
      "a",
      { class: "btn btn-primary", href: "#/import" },
      h("span", { class: "btn-icon", html: icons.plus }),
      "Загрузить PDF",
    ),
  );

  if (!latest) {
    return h(
      "section",
      { class: "view" },
      head,
      emptyState(
        icons.body,
        "Начните вести дневник тела",
        "Загрузите PDF-отчёт InBody — приложение распознает состав тела и сегменты, а графики и карта тела обновятся автоматически.",
        h(
          "a",
          { class: "btn btn-primary", href: "#/import" },
          "Загрузить первый отчёт",
          h("span", { class: "btn-icon", html: icons.arrow }),
        ),
      ),
    );
  }

  return h(
    "section",
    { class: "view" },
    head,
    h(
      "div",
      { class: "overview-grid" },
      renderHero(latest, previous),
      renderStats(latest, previous),
      renderComposition(latest),
      renderHistory(ctx),
    ),
  );
}

function renderHero(latest: Measurement, previous?: Measurement): HTMLElement {
  const goal = latest.ideal_weight_kg;
  const toGoal = goal === null ? null : latest.weight_kg - goal;
  return h(
    "article",
    { class: "card hero" },
    h(
      "div",
      { class: "hero-top" },
      h("span", { class: "badge" }, "Последнее измерение"),
      h("span", { class: "muted" }, formatDate(latest.measured_at)),
    ),
    h(
      "div",
      { class: "hero-weight" },
      h("span", { class: "hero-value" }, formatNumber(latest.weight_kg, 1)),
      h("span", { class: "hero-unit" }, "кг"),
      deltaChip(latest.weight_kg, previous?.weight_kg, "down", "кг", 1, "первое измерение"),
    ),
    h(
      "div",
      { class: "hero-bottom" },
      h(
        "div",
        { class: "score" },
        scoreRing(latest.inbody_score),
        h(
          "div",
          { class: "score-copy" },
          h("strong", null, "Оценка InBody"),
          h("span", { class: "muted" }, "состав тела и телосложение"),
        ),
      ),
      toGoal !== null
        ? h(
            "div",
            { class: "hero-goal" },
            h("span", { class: "eyebrow" }, "До идеального веса"),
            h("strong", null, formatMetric(Math.abs(toGoal), "кг", 1)),
            h("span", { class: "muted" }, toGoal > 0 ? "снизить" : "набрать"),
          )
        : null,
    ),
  );
}

function renderStats(latest: Measurement, previous?: Measurement): HTMLElement {
  const items = [
    {
      label: "Мышцы",
      value: latest.muscle_mass_kg,
      previous: previous?.muscle_mass_kg,
      unit: "кг",
      better: "up" as const,
      icon: icons.body,
    },
    {
      label: "Жир",
      value: latest.body_fat_pct,
      previous: previous?.body_fat_pct,
      unit: "%",
      better: "down" as const,
      icon: icons.scale,
    },
    {
      label: "Висцеральный жир",
      value: latest.visceral_fat,
      previous: previous?.visceral_fat,
      unit: "",
      better: "down" as const,
      icon: icons.alert,
    },
    {
      label: "Вода",
      value: latest.water_kg,
      previous: previous?.water_kg,
      unit: "кг",
      better: "up" as const,
      icon: icons.spark,
    },
  ];

  return h(
    "div",
    { class: "stat-grid" },
    ...items.map((item) =>
      h(
        "article",
        { class: "card stat" },
        h(
          "div",
          { class: "stat-label" },
          h("span", { class: "stat-icon", html: item.icon }),
          item.label,
        ),
        h(
          "div",
          { class: "stat-value" },
          formatNumber(item.value, 1),
          item.unit ? h("small", null, item.unit) : null,
        ),
        h("div", { class: "stat-foot" }, deltaChip(item.value, item.previous, item.better, item.unit)),
      ),
    ),
  );
}

function renderComposition(latest: Measurement): HTMLElement {
  const fatKg = latest.body_fat_kg ?? (latest.weight_kg * latest.body_fat_pct) / 100;
  const otherKg = Math.max(latest.weight_kg - latest.muscle_mass_kg - fatKg, 0);
  const total = latest.weight_kg;
  const parts = [
    { label: "Мышцы", value: latest.muscle_mass_kg, color: "var(--muscle)" },
    { label: "Жир", value: fatKg, color: "var(--fat)" },
    { label: "Остальное", value: otherKg, color: "var(--surface-3)" },
  ];

  return h(
    "article",
    { class: "card composition" },
    h(
      "header",
      { class: "card-head" },
      h("h2", null, "Состав тела"),
      h("span", { class: "muted" }, formatMetric(total, "кг", 1)),
    ),
    h(
      "div",
      { class: "composition-bar", role: "img", "aria-label": "Распределение веса: мышцы, жир и остальное" },
      ...parts.map((part) =>
        h("span", {
          style: `width:${Math.max((part.value / total) * 100, 0)}%;background:${part.color}`,
        }),
      ),
    ),
    h(
      "ul",
      { class: "legend" },
      ...parts.map((part) =>
        h(
          "li",
          null,
          h("span", { class: "legend-dot", style: `background:${part.color}` }),
          h("span", { class: "legend-label" }, part.label),
          h("strong", null, formatMetric(part.value, "кг", 1)),
          h("span", { class: "muted" }, `${formatNumber(share(part.value, total), 1)} %`),
        ),
      ),
    ),
    h(
      "div",
      { class: "mini-grid" },
      mini("Вода", latest.water_kg, "кг"),
      mini("Белок", latest.protein_kg, "кг"),
      mini("Кости", latest.bone_kg, "кг"),
    ),
  );
}

function mini(label: string, value: number | null, unit: string): HTMLElement {
  return h(
    "div",
    { class: "mini" },
    h("span", { class: "muted" }, label),
    h("strong", null, formatMetric(value, unit, 2)),
  );
}

function renderHistory(ctx: AppContext): HTMLElement {
  return h(
    "article",
    { class: "card history" },
    h(
      "header",
      { class: "card-head" },
      h(
        "h2",
        null,
        "История",
        h("span", { class: "count" }, String(ctx.measurements.length)),
      ),
      h(
        "a",
        {
          class: "text-link",
          href: "/api/export/measurements.csv",
          download: "watchyourbody-measurements.csv",
        },
        h("span", { class: "text-link-icon", html: icons.download }),
        "CSV",
      ),
    ),
    h("div", { class: "history-list" }, ...ctx.measurements.map((item) => historyRow(item, ctx))),
  );
}

function historyRow(measurement: Measurement, ctx: AppContext): HTMLElement {
  const fatKg = measurement.body_fat_kg ?? (measurement.weight_kg * measurement.body_fat_pct) / 100;
  const rest = Math.max(measurement.weight_kg - measurement.muscle_mass_kg - fatKg, 0);
  const part = (value: number): number => (value / measurement.weight_kg) * 100;
  return h(
    "div",
    { class: "history-row" },
    h(
      "div",
      { class: "history-date" },
      h("strong", null, formatDateShort(measurement.measured_at)),
      h("span", null, formatYear(measurement.measured_at)),
    ),
    h(
      "div",
      { class: "history-main" },
      h(
        "div",
        { class: "history-metrics" },
        historyMetric("Вес", formatMetric(measurement.weight_kg, "кг", 1)),
        historyMetric("Мышцы", formatMetric(measurement.muscle_mass_kg, "кг", 1)),
        historyMetric("Жир", formatMetric(measurement.body_fat_pct, "%", 1)),
      ),
      h(
        "div",
        { class: "history-composition", "aria-hidden": "true" },
        h("span", { class: "muscle", style: `width:${part(measurement.muscle_mass_kg)}%` }),
        h("span", { class: "fat", style: `width:${part(fatKg)}%` }),
        h("span", { class: "rest", style: `width:${part(rest)}%` }),
      ),
    ),
    h(
      "div",
      { class: "history-side" },
      h(
        "span",
        { class: "history-score" },
        h("small", null, "InBody"),
        measurement.inbody_score ?? "—",
      ),
      h("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": `Удалить измерение от ${formatDate(measurement.measured_at)}`,
        html: icons.trash,
        onclick: () => {
          void removeMeasurement(measurement, ctx);
        },
      }),
    ),
  );
}

function historyMetric(label: string, value: string): HTMLElement {
  return h(
    "span",
    { class: "history-metric" },
    h("small", null, label),
    h("strong", null, value),
  );
}

async function removeMeasurement(measurement: Measurement, ctx: AppContext): Promise<void> {
  const confirmed = await confirmAction({
    title: "Удалить измерение?",
    message: `Запись от ${formatDate(measurement.measured_at)} исчезнет из истории, графиков и карты тела.`,
    confirmLabel: "Удалить",
  });
  if (!confirmed) return;
  try {
    await api.remove(measurement.id);
    await ctx.reload();
    ctx.rerender();
    ctx.toast("Измерение удалено");
  } catch (error) {
    ctx.toast(error instanceof Error ? error.message : "Не удалось удалить измерение", "error");
  }
}
