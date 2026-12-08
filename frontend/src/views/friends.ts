import { api } from "../api.js";
import { renderLineChart, type ChartPoint } from "../chart.js";
import { avatarEl as avatar, confirmAction, viewHead } from "../components.js";
import { h } from "../dom.js";
import { formatDate, formatDateShort, formatMetric } from "../format.js";
import { icons } from "../icons.js";
import type {
  AppContext,
  Friend,
  FriendMainMetrics,
  FriendProgress,
  FriendRequests,
} from "../types.js";

type FriendMetric = "weight_kg" | "muscle_mass_kg" | "body_fat_pct";

const FRIEND_METRICS: { key: FriendMetric; label: string; unit: string }[] = [
  { key: "weight_kg", label: "Вес", unit: "кг" },
  { key: "muscle_mass_kg", label: "Мышцы", unit: "кг" },
  { key: "body_fat_pct", label: "Жир", unit: "%" },
];

let selectedFriendId: number | null = null;
let selectedMetric: FriendMetric = "weight_kg";

export function renderFriends(ctx: AppContext): HTMLElement {
  const friendsList = h("div", { class: "friend-list" });
  const requestsBox = h("div", { class: "friend-requests" });
  const detail = h("div", { class: "friend-detail" });
  const feedback = h("p", { class: "friend-feedback", role: "status" });

  const addInput = h("input", {
    type: "text",
    placeholder: "Почта или код друга",
    "aria-label": "Почта или код друга",
    autocomplete: "off",
  });
  const addButton = h(
    "button",
    { class: "btn btn-primary", type: "submit" },
    "Добавить",
  );
  const addForm = h(
    "form",
    {
      class: "friend-add",
      onsubmit: async (event: Event) => {
        event.preventDefault();
        const query = addInput.value.trim();
        if (!query) return;
        addButton.disabled = true;
        feedback.textContent = "";
        try {
          const result = await api.friends.send(query);
          addInput.value = "";
          ctx.toast(
            result.status === "accepted" ? "Вы теперь друзья" : "Заявка отправлена",
            "success",
          );
          await loadAll();
        } catch (error) {
          feedback.textContent =
            error instanceof Error ? error.message : "Не удалось добавить друга";
        } finally {
          addButton.disabled = false;
        }
      },
    },
    addInput,
    addButton,
  );

  const copyButton = h(
    "button",
    {
      class: "icon-btn",
      type: "button",
      "aria-label": "Скопировать код друга",
      html: icons.copy,
      onclick: async () => {
        const copied = await copyText(ctx.user.friend_code);
        ctx.toast(copied ? "Код скопирован" : "Не удалось скопировать", copied ? "success" : "error");
      },
    },
  );

  let detailToken = 0;

  const showDetail = async (friendId: number): Promise<void> => {
    selectedFriendId = friendId;
    friendsList.querySelectorAll<HTMLElement>(".friend-card").forEach((card) => {
      card.classList.toggle("active", Number(card.dataset.friendId) === friendId);
    });
    const token = ++detailToken;
    detail.replaceChildren(
      h("div", { class: "card friend-progress" }, h("p", { class: "muted" }, "Загружаем прогресс…")),
    );
    try {
      const progress = await api.friends.progress(friendId);
      if (token !== detailToken) return;
      detail.replaceChildren(renderProgress(progress, ctx, refresh));
    } catch (error) {
      if (token !== detailToken) return;
      detail.replaceChildren(
        h(
          "div",
          { class: "card friend-progress" },
          h("p", { class: "muted" }, error instanceof Error ? error.message : "Не удалось загрузить прогресс"),
        ),
      );
    }
  };

  const refresh = async (): Promise<void> => {
    await loadAll();
    if (selectedFriendId !== null) await showDetail(selectedFriendId);
  };

  const loadAll = async (): Promise<void> => {
    try {
      const [friends, requests] = await Promise.all([
        api.friends.list(),
        api.friends.requests(),
      ]);
      renderFriendList(friends, friendsList, showDetail);
      renderRequests(requests, requestsBox, refresh, ctx);
      if (selectedFriendId !== null && !friends.some((friend) => friend.id === selectedFriendId)) {
        selectedFriendId = null;
        detail.replaceChildren(emptyDetail());
      }
      if (selectedFriendId === null && friends.length > 0) {
        await showDetail(friends[0].id);
      }
      if (friends.length === 0) {
        detail.replaceChildren(emptyDetail());
      }
    } catch (error) {
      ctx.toast(error instanceof Error ? error.message : "Не удалось загрузить друзей", "error");
    }
  };

  void loadAll();

  return h(
    "section",
    { class: "view" },
    viewHead("Прогресс близких", "Друзья"),
    h(
      "div",
      { class: "friends-layout" },
      h(
        "aside",
        { class: "friends-side" },
        h(
          "article",
          { class: "card friend-code-card" },
          h("p", { class: "eyebrow" }, "Ваш код"),
          h(
            "div",
            { class: "friend-code-row" },
            h("strong", { class: "friend-code" }, ctx.user.friend_code),
            copyButton,
          ),
          h(
            "p",
            { class: "muted" },
            "Поделитесь кодом или добавьте друга по почте.",
          ),
        ),
        h(
          "article",
          { class: "card friend-add-card" },
          h("h2", null, "Добавить друга"),
          addForm,
          feedback,
        ),
        requestsBox,
        h(
          "article",
          { class: "card friends-list-card" },
          h("h2", null, "Мои друзья"),
          friendsList,
        ),
      ),
      detail,
    ),
  );
}

function emptyDetail(): HTMLElement {
  return h(
    "div",
    { class: "card friend-empty" },
    h("div", { class: "empty-icon", html: icons.friends }),
    h("h2", null, "Выберите друга"),
    h(
      "p",
      { class: "muted" },
      "Здесь появятся его вес, мышцы и процент жира — только основные показатели.",
    ),
  );
}

function renderFriendList(
  friends: Friend[],
  container: HTMLElement,
  onSelect: (id: number) => void,
): void {
  if (friends.length === 0) {
    container.replaceChildren(
      h(
        "p",
        { class: "muted friend-list-empty" },
        "Пока никого. Добавьте друга по почте или коду.",
      ),
    );
    return;
  }
  container.replaceChildren(
    ...friends.map((friend) => {
      const latest = friend.latest;
      return h(
        "button",
        {
          class: `friend-card${selectedFriendId === friend.id ? " active" : ""}`,
          type: "button",
          dataset: { friendId: String(friend.id) },
          onclick: () => onSelect(friend.id),
        },
        avatar(friend.avatar_url, friend.display_name),
        h(
          "span",
          { class: "friend-card-main" },
          h("strong", null, friend.display_name),
          h(
            "span",
            { class: "muted" },
            latest
              ? `Вес ${formatMetric(latest.weight_kg, "кг")} · Жир ${formatMetric(latest.body_fat_pct, "%")}`
              : "Нет измерений",
          ),
        ),
        latest
          ? h("span", { class: "friend-card-date" }, formatDateShort(latest.measured_at))
          : null,
      );
    }),
  );
}

function renderRequests(
  requests: FriendRequests,
  container: HTMLElement,
  refresh: () => Promise<void>,
  ctx: AppContext,
): void {
  const rows: HTMLElement[] = [];

  for (const item of requests.incoming) {
    rows.push(
      h(
        "div",
        { class: "request-row" },
        avatar(item.avatar_url, item.display_name, "sm"),
        h(
          "span",
          { class: "request-main" },
          h("strong", null, item.display_name),
          h("span", { class: "muted" }, "хочет добавить вас"),
        ),
        h(
          "span",
          { class: "request-actions" },
          h(
            "button",
            {
              class: "btn btn-small",
              type: "button",
              onclick: async () => {
                try {
                  await api.friends.accept(item.request_id);
                  ctx.toast("Заявка принята");
                  await refresh();
                } catch (error) {
                  ctx.toast(error instanceof Error ? error.message : "Ошибка", "error");
                }
              },
            },
            "Принять",
          ),
          h("button", {
            class: "icon-btn",
            type: "button",
            "aria-label": "Отклонить заявку",
            html: icons.close,
            onclick: async () => {
              try {
                await api.friends.decline(item.request_id);
                await refresh();
              } catch (error) {
                ctx.toast(error instanceof Error ? error.message : "Ошибка", "error");
              }
            },
          }),
        ),
      ),
    );
  }
  for (const item of requests.outgoing) {
    rows.push(
      h(
        "div",
        { class: "request-row" },
        avatar(item.avatar_url, item.display_name, "sm"),
        h(
          "span",
          { class: "request-main" },
          h("strong", null, item.display_name),
          h("span", { class: "muted" }, "заявка отправлена"),
        ),
        h("span", { class: "request-status muted" }, "Ожидает"),
      ),
    );
  }

  if (rows.length === 0) {
    container.replaceChildren();
    container.hidden = true;
    return;
  }
  container.hidden = false;
  container.replaceChildren(
    h("h2", null, "Заявки"),
    ...rows,
  );
  container.classList.add("card");
}

function miniMetric(label: string, value: number | null, unit: string, digits = 1): HTMLElement {
  return h(
    "div",
    { class: "friend-metric" },
    h("span", { class: "muted" }, label),
    h("strong", null, formatMetric(value, unit, digits)),
  );
}

function renderProgress(
  progress: FriendProgress,
  ctx: AppContext,
  refresh: () => Promise<void>,
): HTMLElement {
  const latest = progress.latest;
  const header = h(
    "div",
    { class: "friend-detail-head" },
    h(
      "div",
      { class: "friend-identity" },
      avatar(progress.friend.avatar_url, progress.friend.display_name, "lg"),
      h(
        "div",
        null,
        h("h2", null, progress.friend.display_name),
        h(
          "p",
          { class: "muted" },
          latest
            ? `Последнее измерение · ${formatDate(latest.measured_at)}`
            : "Пока нет измерений",
        ),
      ),
    ),
    h(
      "button",
      {
        class: "btn btn-ghost danger-text",
        type: "button",
        onclick: async () => {
          const confirmed = await confirmAction({
            title: "Удалить из друзей?",
            message: `Вы больше не будете видеть прогресс ${progress.friend.display_name}.`,
            confirmLabel: "Удалить",
          });
          if (!confirmed) return;
          try {
            await api.friends.remove(progress.friend.id);
            selectedFriendId = null;
            ctx.toast("Удалено из друзей");
            await refresh();
          } catch (error) {
            ctx.toast(error instanceof Error ? error.message : "Ошибка", "error");
          }
        },
      },
      "Удалить из друзей",
    ),
  );

  if (!latest) {
    return h(
      "article",
      { class: "card friend-progress" },
      header,
      h("p", { class: "muted friend-progress-empty" }, "Друг ещё не загрузил ни одного отчёта."),
    );
  }

  const metrics = h(
    "div",
    { class: "friend-metrics" },
    miniMetric("Вес", latest.weight_kg, "кг"),
    miniMetric("Мышцы", latest.muscle_mass_kg, "кг"),
    miniMetric("Жир", latest.body_fat_pct, "%"),
    miniMetric("Висцеральный жир", latest.visceral_fat, ""),
    miniMetric("ИМТ", latest.bmi, ""),
    miniMetric("InBody", latest.inbody_score, "/100", 0),
  );

  const chartBox = h("div", { class: "friend-chart" });
  const chips = h("div", { class: "chip-row friend-chart-chips" });

  const paintChart = (): void => {
    chips.replaceChildren(
      ...FRIEND_METRICS.map((metric) =>
        h(
          "button",
          {
            class: `chip${selectedMetric === metric.key ? " active" : ""}`,
            type: "button",
            onclick: () => {
              selectedMetric = metric.key;
              paintChart();
            },
          },
          metric.label,
        ),
      ),
    );
    const definition = FRIEND_METRICS.find((metric) => metric.key === selectedMetric) ?? FRIEND_METRICS[0];
    const points: ChartPoint[] = progress.series
      .map((item: FriendMainMetrics) => ({
        date: item.measured_at,
        value: item[selectedMetric],
      }))
      .filter((point) => typeof point.value === "number");
    renderLineChart(chartBox, points, {
      unit: definition.unit,
      digits: 1,
      height: 240,
    });
  };
  paintChart();

  const recent = [...progress.series].reverse().slice(0, 6);
  const history = h(
    "div",
    { class: "friend-history" },
    h(
      "div",
      { class: "friend-history-row friend-history-head" },
      h("span", null, "Дата"),
      h("span", null, "Вес"),
      h("span", null, "Мышцы"),
      h("span", null, "Жир"),
    ),
    ...recent.map((item) =>
      h(
        "div",
        { class: "friend-history-row" },
        h("span", null, formatDateShort(item.measured_at)),
        h("span", null, formatMetric(item.weight_kg, "кг")),
        h("span", null, formatMetric(item.muscle_mass_kg, "кг")),
        h("span", null, formatMetric(item.body_fat_pct, "%")),
      ),
    ),
  );

  return h(
    "article",
    { class: "card friend-progress" },
    header,
    metrics,
    h(
      "div",
      { class: "friend-chart-head" },
      h("h3", null, "Динамика"),
      chips,
    ),
    chartBox,
    h("h3", { class: "friend-history-title" }, "Последние измерения"),
    history,
  );
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.append(area);
    area.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    }
    area.remove();
    return copied;
  }
}
