import { api } from "../api.js";
import { viewHead } from "../components.js";
import { h } from "../dom.js";
import { formatDate, formatMetric } from "../format.js";
import { icons } from "../icons.js";
import type { AppContext, Measurement } from "../types.js";

const MAX_MB = 15;

export function renderImport(ctx: AppContext): HTMLElement {
  const result = h("div", { class: "import-result" });
  const fileInput = h("input", {
    type: "file",
    accept: ".pdf,application/pdf",
    class: "sr-only",
    "aria-label": "Выбрать PDF-отчёт",
  });
  const zone = h("div", {
    class: "dropzone",
    tabindex: "0",
    role: "button",
    "aria-label": "Загрузить PDF-отчёт InBody",
  });

  let busy = false;

  const idleContent = (): Node[] => [
    h("div", { class: "drop-icon", html: icons.file }),
    h("h2", null, "Перетащите PDF сюда"),
    h("p", { class: "muted" }, "или выберите файл с отчётом InBody"),
    h(
      "button",
      {
        class: "btn btn-primary",
        type: "button",
        onclick: (event: Event) => {
          event.stopPropagation();
          fileInput.click();
        },
      },
      "Выбрать файл",
    ),
    h(
      "p",
      { class: "hint" },
      `PDF · до ${MAX_MB} МБ · повторная загрузка за ту же дату обновит запись`,
    ),
  ];

  const handleFile = async (file: File): Promise<void> => {
    if (busy) return;
    const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) {
      ctx.toast("Нужен файл в формате PDF", "error");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      ctx.toast(`Файл больше ${MAX_MB} МБ`, "error");
      return;
    }

    busy = true;
    const knownDates = new Set(ctx.measurements.map((item) => item.measured_at));
    zone.classList.add("uploading");
    zone.replaceChildren(
      h("div", { class: "spinner" }),
      h("h2", null, "Распознаём отчёт…"),
      h("p", { class: "muted" }, file.name),
    );

    try {
      const measurement = await api.upload(file);
      await ctx.reload();
      const existed = knownDates.has(measurement.measured_at);
      result.replaceChildren(renderResult(measurement, existed));
      ctx.toast(
        existed ? "Измерение за эту дату обновлено" : "Отчёт добавлен в дневник",
        "success",
      );
      result.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (error) {
      result.replaceChildren(renderError(error));
      ctx.toast(
        error instanceof Error ? error.message : "Не удалось распознать отчёт",
        "error",
      );
    } finally {
      busy = false;
      zone.classList.remove("uploading");
      zone.replaceChildren(...idleContent());
    }
  };

  zone.append(...idleContent());
  zone.addEventListener("click", () => fileInput.click());
  zone.addEventListener("keydown", (event) => {
    if (event.target !== zone) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      fileInput.click();
    }
  });
  zone.addEventListener("dragover", (event) => {
    event.preventDefault();
    zone.classList.add("dragover");
  });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
  zone.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("dragover");
    const file = event.dataTransfer?.files[0];
    if (file) void handleFile(file);
  });
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    fileInput.value = "";
    if (file) void handleFile(file);
  });

  const aside = h(
    "aside",
    { class: "import-aside" },
    h(
      "article",
      { class: "card info-card" },
      h("h2", null, "Что распознаётся"),
      h(
        "ul",
        { class: "check-list" },
        ...[
          "Вес, мышцы, жир и оценка InBody",
          "Вода, белок, кости, висцеральный жир",
          "ИМТ, обмен веществ и норма калорий",
          "Сегменты рук, ног и туловища",
        ].map((text) =>
          h(
            "li",
            null,
            h("span", { class: "check", html: icons.check }),
            text,
          ),
        ),
      ),
    ),
    h(
      "article",
      { class: "card info-card" },
      h("h2", null, "Приватность"),
      h(
        "p",
        { class: "muted" },
        "PDF обрабатывается на вашем сервере, данные хранятся в SQLite и никуда не отправляются.",
      ),
    ),
  );

  return h(
    "section",
    { class: "view" },
    viewHead("Новое измерение", "Импорт"),
    h(
      "div",
      { class: "import-layout" },
      h("div", { class: "import-main" }, zone, fileInput, result),
      aside,
    ),
  );
}

function renderResult(measurement: Measurement, existed: boolean): HTMLElement {
  const fields: [string, string][] = [
    ["Вес", formatMetric(measurement.weight_kg, "кг")],
    ["Мышцы", formatMetric(measurement.muscle_mass_kg, "кг")],
    ["Жир", formatMetric(measurement.body_fat_pct, "%")],
    ["Висцеральный жир", formatMetric(measurement.visceral_fat, "", 1)],
    ["Вода", formatMetric(measurement.water_kg, "кг")],
    [
      "Оценка InBody",
      measurement.inbody_score !== null ? `${measurement.inbody_score}/100` : "—",
    ],
  ];

  return h(
    "article",
    { class: "card result-card" },
    h(
      "div",
      { class: "result-head" },
      h("span", { class: "result-icon", html: icons.check }),
      h(
        "div",
        null,
        h("h2", null, existed ? "Измерение обновлено" : "Отчёт распознан"),
        h(
          "p",
          { class: "muted" },
          `${formatDate(measurement.measured_at)} · ${measurement.source_filename ?? "PDF"}`,
        ),
      ),
    ),
    h(
      "div",
      { class: "result-grid" },
      ...fields.map(([label, value]) =>
        h(
          "div",
          { class: "result-item" },
          h("span", { class: "muted" }, label),
          h("strong", null, value),
        ),
      ),
    ),
    h(
      "div",
      { class: "result-actions" },
      h("a", { class: "btn", href: "#/overview" }, "К обзору"),
      h(
        "a",
        { class: "btn btn-primary", href: "#/body" },
        "Посмотреть тело",
        h("span", { class: "btn-icon", html: icons.arrow }),
      ),
    ),
  );
}

function renderError(error: unknown): HTMLElement {
  return h(
    "article",
    { class: "card result-card result-error" },
    h(
      "div",
      { class: "result-head" },
      h("span", { class: "result-icon error", html: icons.alert }),
      h(
        "div",
        null,
        h("h2", null, "Не удалось распознать"),
        h(
          "p",
          { class: "muted" },
          error instanceof Error ? error.message : "Попробуйте другой PDF-файл.",
        ),
      ),
    ),
    h(
      "p",
      { class: "muted" },
      "Поддерживаются отчёты InBody. Проверьте, что файл не повреждён и содержит результаты измерения.",
    ),
  );
}
