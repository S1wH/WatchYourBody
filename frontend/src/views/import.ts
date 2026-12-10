import { api } from "../api.js";
import { confirmDocument, viewHead } from "../components.js";
import { h } from "../dom.js";
import { formatDate, formatMetric } from "../format.js";
import { icons } from "../icons.js";
import type { AppContext, Measurement, PdfJob } from "../types.js";

const MAX_MB = 15;

interface DocumentInfo {
  name: string | null;
  sex: string | null;
  age: number | null;
  weight_kg: number | null;
  measured_at: string | null;
}

interface SexConflictDetails {
  code: "sex_mismatch";
  message: string;
  current_sex: string | null;
  document: DocumentInfo;
}

const TERMINAL_JOB_STATUSES = new Set(["done", "error", "confirmation"]);

async function waitForJob(initial: PdfJob): Promise<PdfJob> {
  let job = initial;
  for (
    let attempt = 0;
    attempt < 120 && !TERMINAL_JOB_STATUSES.has(job.status);
    attempt += 1
  ) {
    await new Promise((resolve) => window.setTimeout(resolve, 1200));
    job = await api.job(job.id);
  }
  return job;
}

function asSexConflict(details: unknown): SexConflictDetails | null {
  if (!details || typeof details !== "object") return null;
  const data = details as { code?: unknown; document?: unknown };
  if (data.code !== "sex_mismatch" || !data.document || typeof data.document !== "object") {
    return null;
  }
  const document = data.document as Partial<DocumentInfo>;
  return {
    code: "sex_mismatch",
    message:
      typeof (details as { message?: unknown }).message === "string"
        ? String((details as { message: string }).message)
        : "В документе указан другой пол.",
    current_sex:
      typeof (details as { current_sex?: unknown }).current_sex === "string"
        ? String((details as { current_sex: string }).current_sex)
        : null,
    document: {
      name: typeof document.name === "string" ? document.name : null,
      sex: typeof document.sex === "string" ? document.sex : null,
      age: typeof document.age === "number" ? document.age : null,
      weight_kg: typeof document.weight_kg === "number" ? document.weight_kg : null,
      measured_at: typeof document.measured_at === "string" ? document.measured_at : null,
    },
  };
}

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

  const handleFile = async (
    file: File,
    confirmSexChange = false,
  ): Promise<void> => {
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
    const previousSex = ctx.user.sex;
    zone.classList.add("uploading");
    zone.replaceChildren(
      h("div", { class: "spinner" }),
      h("h2", null, "Распознаём отчёт…"),
      h("p", { class: "muted" }, file.name),
    );

    let retry = false;
    try {
      const queued = await api.upload(file, confirmSexChange);
      const job = await waitForJob(queued);

      if (job.status === "done" && job.measurement) {
        const measurement = job.measurement;
        await ctx.reload();
        const updatedUser = await ctx.reloadUser();
        const existed = knownDates.has(measurement.measured_at);
        const sexNote =
          updatedUser && updatedUser.sex !== previousSex
            ? "Пол в профиле обновлён по документу."
            : "";
        result.replaceChildren(renderResult(measurement, existed, sexNote));
        ctx.toast(
          existed ? "Измерение за эту дату обновлено" : "Отчёт добавлен в дневник",
          "success",
        );
        result.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } else if (job.status === "confirmation") {
        const conflict = asSexConflict(job.error_details);
        if (conflict && !confirmSexChange) {
          retry = await confirmDocument({
            title: "Проверьте отчёт",
            message: conflict.message,
            currentSex: conflict.current_sex,
            document: conflict.document,
            confirmLabel: "Да, это мой отчёт",
          });
          if (!retry) {
            result.replaceChildren(
              h(
                "p",
                { class: "muted" },
                "Загрузка отменена: пол в документе не совпал с профилем.",
              ),
            );
          }
        } else {
          result.replaceChildren(
            renderError(new Error(job.error ?? "Нужно подтверждение отчёта")),
          );
        }
      } else if (job.status === "error") {
        result.replaceChildren(
          renderError(new Error(job.error ?? "Не удалось обработать отчёт")),
        );
        ctx.toast(job.error ?? "Не удалось обработать отчёт", "error");
      } else {
        result.replaceChildren(
          renderError(
            new Error("Обработка заняла слишком много времени. Попробуйте ещё раз."),
          ),
        );
      }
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

    if (retry) await handleFile(file, true);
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

function renderResult(
  measurement: Measurement,
  existed: boolean,
  sexNote = "",
): HTMLElement {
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
    sexNote ? h("p", { class: "result-note" }, sexNote) : null,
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
