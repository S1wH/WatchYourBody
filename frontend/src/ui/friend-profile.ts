import { api } from "../core/api.js";
import { h } from "../core/dom.js";
import { formatDate, formatMetric, sexLabel } from "../core/format.js";
import type { FriendProgress } from "../core/types.js";
import { avatarEl } from "./components.js";
import { icons } from "./icons.js";

function metricTile(label: string, value: string, hint?: string): HTMLElement {
  return h(
    "div",
    { class: "friend-metric" },
    h("span", { class: "muted" }, label),
    h("strong", null, value),
    hint ? h("span", { class: "muted" }, hint) : null,
  );
}

function profileContent(
  progress: FriendProgress,
  close: () => void,
): HTMLElement {
  const latest = progress.latest;
  const musclePercent =
    latest && latest.weight_kg > 0
      ? (latest.muscle_mass_kg / latest.weight_kg) * 100
      : null;
  const sex = progress.friend.sex ?? null;
  return h(
    "div",
    { class: "peer-profile" },
    h(
      "div",
      { class: "chat-dialog-head" },
      h("h2", null, "Профиль"),
      h("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Закрыть",
        html: icons.close,
        onclick: close,
      }),
    ),
    h(
      "div",
      { class: "profile-identity peer-profile-identity" },
      avatarEl(progress.friend.avatar_url, progress.friend.display_name, "xl"),
      h(
        "div",
        { class: "profile-identity-copy" },
        h("h2", null, progress.friend.display_name),
        h("p", { class: "muted" }, "Друг"),
        h("span", { class: `sex-badge ${sex ?? "unknown"}` }, sexLabel(sex)),
      ),
    ),
    latest
      ? h(
          "div",
          { class: "friend-metrics peer-profile-metrics" },
          metricTile("Вес", formatMetric(latest.weight_kg, "кг")),
          metricTile(
            "Мышцы",
            formatMetric(musclePercent, "%"),
            formatMetric(latest.muscle_mass_kg, "кг"),
          ),
          metricTile("Жир", formatMetric(latest.body_fat_pct, "%")),
          metricTile("ИМТ", formatMetric(latest.bmi, "")),
          metricTile(
            "Висцеральный жир",
            latest.visceral_fat === null ? "—" : String(latest.visceral_fat),
          ),
          metricTile(
            "InBody",
            latest.inbody_score === null ? "—" : `${latest.inbody_score}/100`,
          ),
        )
      : h("p", { class: "muted" }, "Друг ещё не загрузил ни одного отчёта."),
    latest
      ? h(
          "p",
          { class: "muted peer-profile-date" },
          `Последнее измерение · ${formatDate(latest.measured_at)}`,
        )
      : null,
  );
}

export function openFriendProfile(friendId: number): void {
  const dialog = h("dialog", { class: "chat-dialog peer-profile-dialog" });
  const content = h(
    "div",
    { class: "chat-dialog-body" },
    h("p", { class: "muted" }, "Загружаем профиль…"),
  );
  const close = (): void => dialog.close();
  dialog.append(content);
  document.body.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.showModal();

  void (async () => {
    try {
      const progress = await api.friends.progress(friendId);
      content.replaceChildren(profileContent(progress, close));
    } catch (error) {
      content.replaceChildren(
        h(
          "div",
          { class: "chat-dialog-head" },
          h("h2", null, "Профиль"),
          h("button", {
            class: "icon-btn",
            type: "button",
            "aria-label": "Закрыть",
            html: icons.close,
            onclick: close,
          }),
        ),
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error ? error.message : "Не удалось загрузить профиль",
        ),
      );
    }
  })();
}
