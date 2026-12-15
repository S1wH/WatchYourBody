import { h } from "../core/dom.js";
import { formatDate, formatDelta, formatMetric } from "../core/format.js";
import { icons } from "./icons.js";
export function viewHead(eyebrow, title, ...actions) {
    return h("header", { class: "view-head" }, h("div", { class: "view-heading" }, eyebrow ? h("p", { class: "eyebrow" }, eyebrow) : null, h("h1", null, title)), actions.length > 0 ? h("div", { class: "view-actions" }, ...actions) : null);
}
export function deltaChip(current, previous, better, unit, digits = 1, fallback = "нет динамики") {
    if (current === null || current === undefined) {
        return h("span", { class: "delta neutral" }, "—");
    }
    if (previous === null || previous === undefined) {
        return h("span", { class: "delta neutral" }, fallback);
    }
    const diff = current - previous;
    const good = better === "up" ? diff > 0 : diff < 0;
    const kind = Math.abs(diff) < 0.05 ? "neutral" : good ? "good" : "bad";
    return h("span", { class: `delta ${kind}` }, formatDelta(diff, unit, digits));
}
export function avatarEl(url, name, size = "md") {
    const initials = name
        .trim()
        .split(/\s+/)
        .map((part) => part[0])
        .slice(0, 2)
        .join("")
        .toUpperCase() || "?";
    return h("span", { class: `avatar ${size}` }, url
        ? h("img", { src: url, alt: "", loading: "lazy", referrerPolicy: "no-referrer" })
        : h("span", { class: "avatar-initials" }, initials));
}
export function scoreRing(score) {
    const value = Math.max(0, Math.min(100, score ?? 0));
    const radius = 30;
    const circumference = 2 * Math.PI * radius;
    const ring = h("div", { class: "score-ring" });
    ring.innerHTML = `
    <svg viewBox="0 0 76 76" width="76" height="76" aria-hidden="true">
      <circle cx="38" cy="38" r="${radius}" class="score-track" />
      <circle cx="38" cy="38" r="${radius}" class="score-value"
        stroke-dasharray="${circumference.toFixed(2)}"
        stroke-dashoffset="${(circumference * (1 - value / 100)).toFixed(2)}" />
    </svg>
    <div class="score-text">
      <strong>${score ?? "—"}</strong>
      <span>/100</span>
    </div>`;
    return ring;
}
export function emptyState(icon, title, text, action) {
    return h("div", { class: "empty card" }, h("div", { class: "empty-icon", html: icon }), h("h2", null, title), h("p", { class: "muted" }, text), action ?? null);
}
const SEX_LABELS = {
    male: "Мужской",
    female: "Женский",
};
function sexLabel(sex) {
    return sex ? (SEX_LABELS[sex] ?? sex) : "Не указан";
}
export function confirmDocument(options) {
    return new Promise((resolve) => {
        const dialog = document.createElement("dialog");
        dialog.className = "confirm-dialog document-confirm";
        const rows = [
            ["Имя", options.document.name ?? "—"],
            ["Пол", sexLabel(options.document.sex)],
            ["Возраст", options.document.age !== null ? `${options.document.age} лет` : "—"],
            ["Вес", formatMetric(options.document.weight_kg, "кг", 1)],
            [
                "Дата",
                options.document.measured_at ? formatDate(options.document.measured_at) : "—",
            ],
        ];
        dialog.innerHTML = `
      <form method="dialog" class="confirm-form">
        <div class="confirm-icon">${icons.alert}</div>
        <h2></h2>
        <p class="muted"></p>
        <div class="document-summary"></div>
        <p class="document-current muted"></p>
        <div class="confirm-actions">
          <button class="btn" value="cancel">Это другой отчёт</button>
          <button class="btn btn-primary" value="confirm"></button>
        </div>
      </form>`;
        dialog.querySelector("h2").textContent = options.title;
        dialog.querySelector("p.muted").textContent = options.message;
        dialog.querySelector('button[value="confirm"]').textContent =
            options.confirmLabel ?? "Да, всё верно";
        dialog.querySelector(".document-current").textContent =
            `Сейчас в профиле: ${sexLabel(options.currentSex)}`;
        const summary = dialog.querySelector(".document-summary");
        for (const [label, value] of rows) {
            summary.append(h("div", { class: "document-row" }, h("span", { class: "muted" }, label), h("strong", null, value)));
        }
        document.body.append(dialog);
        dialog.addEventListener("close", () => {
            const confirmed = dialog.returnValue === "confirm";
            dialog.remove();
            resolve(confirmed);
        }, { once: true });
        dialog.showModal();
    });
}
export function confirmAction(options) {
    return new Promise((resolve) => {
        const dialog = document.createElement("dialog");
        dialog.className = "confirm-dialog";
        dialog.innerHTML = `
      <form method="dialog" class="confirm-form">
        <div class="confirm-icon">${icons.alert}</div>
        <h2></h2>
        <p class="muted"></p>
        <div class="confirm-actions">
          <button class="btn" value="cancel">Отмена</button>
          <button class="btn ${options.danger === false ? "btn-primary" : "btn-danger"}" value="confirm"></button>
        </div>
      </form>`;
        dialog.querySelector("h2").textContent = options.title;
        dialog.querySelector("p").textContent = options.message;
        dialog.querySelector('button[value="confirm"]').textContent =
            options.confirmLabel ?? "Удалить";
        document.body.append(dialog);
        dialog.addEventListener("close", () => {
            const confirmed = dialog.returnValue === "confirm";
            dialog.remove();
            resolve(confirmed);
        }, { once: true });
        dialog.showModal();
    });
}
//# sourceMappingURL=components.js.map