import { api } from "../core/api.js";
import {
  avatarEl,
  deltaChip,
  emptyState,
  scoreRing,
  viewHead,
} from "../ui/components.js";
import { renderLineChart, type ChartPoint } from "../ui/chart.js";
import { openFriendProfile } from "../ui/friend-profile.js";
import { h } from "../core/dom.js";
import {
  formatDate,
  formatMetric,
  formatNumber,
} from "../core/format.js";
import { icons } from "../ui/icons.js";
import type {
  AppContext,
  FriendProgress,
  Measurement,
  ProgressInsight,
  User,
} from "../core/types.js";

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
      { class: "overview-row" },
      renderHero(latest, previous),
      renderStats(latest, previous),
      renderGoalsCard(ctx),
    ),
    renderAiInsight(),
  );
}

function renderAiInsight(): HTMLElement {
  const body = h(
    "div",
    { class: "ai-body" },
    h("p", { class: "muted" }, "Анализируем прогресс…"),
  );
  const refresh = h("button", {
    class: "icon-btn",
    type: "button",
    "aria-label": "Обновить AI-разбор",
    html: icons.spark,
  });
  const card = h(
    "article",
    { class: "card ai-card" },
    h(
      "header",
      { class: "card-head" },
      h("h2", null, "AI-разбор"),
      refresh,
    ),
    body,
  );

  const paint = (data: ProgressInsight): void => {
    if (!data.available && !data.summary) {
      refresh.hidden = true;
      body.replaceChildren(
        h(
          "p",
          { class: "muted" },
          "AI-разбор не настроен: добавьте DEEPSEEK_API_KEY на сервере.",
        ),
      );
      return;
    }
    refresh.hidden = false;
    const nodes: HTMLElement[] = [];
    if (data.summary) nodes.push(h("p", { class: "ai-summary" }, data.summary));
    if (data.highlights.length > 0) {
      nodes.push(
        h(
          "ul",
          { class: "ai-list" },
          ...data.highlights.map((item) => h("li", null, item)),
        ),
      );
    }
    if (data.next_steps.length > 0) {
      nodes.push(
        h(
          "div",
          { class: "ai-next" },
          h("strong", null, "Что можно сделать"),
          h(
            "ul",
            { class: "ai-list" },
            ...data.next_steps.map((item) => h("li", null, item)),
          ),
        ),
      );
    }
    if (data.error) nodes.push(h("p", { class: "ai-note muted" }, data.error));
    if (data.stale) {
      nodes.push(h("p", { class: "ai-note muted" }, "Показан прошлый разбор."));
    }
    body.replaceChildren(...nodes);
  };

  const load = async (force = false): Promise<void> => {
    refresh.disabled = true;
    try {
      paint(
        force
          ? await api.ai.refreshProgressInsight()
          : await api.ai.progressInsight(),
      );
    } catch (error) {
      body.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error ? error.message : "Не удалось получить AI-разбор",
        ),
      );
    } finally {
      refresh.disabled = false;
    }
  };

  refresh.addEventListener("click", () => void load(true));
  void load();
  return card;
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


/* ------------------------------------------------------------------ */
/* Pair dashboard and goals                                            */
/* ------------------------------------------------------------------ */

type PartnerMetric = "weight_kg" | "muscle_mass_kg" | "body_fat_pct";

const PARTNER_METRICS: { key: PartnerMetric; label: string; unit: string }[] = [
  { key: "weight_kg", label: "Вес", unit: "кг" },
  { key: "muscle_mass_kg", label: "Мышцы", unit: "кг" },
  { key: "body_fat_pct", label: "Жир", unit: "%" },
];

export function renderPartnerCard(ctx: AppContext): HTMLElement {
  const body = h(
    "div",
    { class: "partner-body" },
    h("p", { class: "muted" }, "Загружаем…"),
  );
  const card = h(
    "article",
    { class: "card partner-card" },
    h(
      "header",
      { class: "card-head" },
      h("h2", null, "Пара"),
      h("span", { class: "muted" }, "общий прогресс"),
    ),
    body,
  );

  const clearPartner = async (): Promise<void> => {
    try {
      const updated = await api.friends.setPartner(null);
      ctx.updateUser(updated);
      ctx.rerender();
    } catch (error) {
      ctx.toast(
        error instanceof Error ? error.message : "Не удалось сменить пару",
        "error",
      );
    }
  };

  const loadPartner = async (): Promise<void> => {
    const partnerId = ctx.user.partner_id;
    if (partnerId === null) {
      await renderPicker();
      return;
    }
    body.replaceChildren(h("p", { class: "muted" }, "Загружаем прогресс пары…"));
    try {
      const progress = await api.friends.progress(partnerId);
      body.replaceChildren(
        renderPartnerDashboard(ctx, progress, clearPartner),
      );
    } catch (error) {
      body.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error
            ? error.message
            : "Не удалось загрузить прогресс пары",
        ),
        h(
          "button",
          { class: "btn", type: "button", onclick: () => void clearPartner() },
          "Выбрать другую пару",
        ),
      );
    }
  };

  const renderPicker = async (): Promise<void> => {
    try {
      const friends = await api.friends.list();
      if (friends.length === 0) {
        body.replaceChildren(
          h(
            "p",
            { class: "muted" },
            "Сначала добавьте друга в разделе «Друзья», затем выберите его своей парой.",
          ),
          h("a", { class: "btn", href: "#/friends" }, "Перейти к друзьям"),
        );
        return;
      }
      const select = h(
        "select",
        { class: "partner-select", "aria-label": "Выбрать пару" },
        ...friends.map((friend) =>
          h("option", { value: String(friend.id) }, friend.display_name),
        ),
      );
      const choose = h(
        "button",
        { class: "btn btn-primary", type: "button" },
        "Выбрать парой",
      );
      choose.addEventListener("click", async () => {
        choose.disabled = true;
        try {
          const updated = await api.friends.setPartner(Number(select.value));
          ctx.updateUser(updated);
          ctx.rerender();
        } catch (error) {
          ctx.toast(
            error instanceof Error ? error.message : "Не удалось выбрать пару",
            "error",
          );
          choose.disabled = false;
        }
      });
      body.replaceChildren(
        h(
          "p",
          { class: "muted" },
          "Выберите друга, чтобы видеть общий график и делиться прогрессом.",
        ),
        h("div", { class: "partner-pick-row" }, select, choose),
      );
    } catch (error) {
      body.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error ? error.message : "Не удалось загрузить друзей",
        ),
      );
    }
  };

  void loadPartner();
  return card;
}

function renderPartnerDashboard(
  ctx: AppContext,
  progress: FriendProgress,
  onChangePartner: () => Promise<void>,
): HTMLElement {
  const partner = progress.friend;
  const latest = progress.latest;
  let metric: PartnerMetric = "weight_kg";

  const chips = h("div", { class: "chip-row" });
  const chartBox = h("div", { class: "partner-chart" });
  const legend = h(
    "div",
    { class: "partner-legend" },
    h("span", null, h("i", { class: "legend-dot partner-me" }), "Вы"),
    h(
      "span",
      null,
      h("i", { class: "legend-dot partner-them" }),
      partner.display_name,
    ),
  );

  const paint = (): void => {
    chips.replaceChildren(
      ...PARTNER_METRICS.map((definition) =>
        h(
          "button",
          {
            class: `chip${metric === definition.key ? " active" : ""}`,
            type: "button",
            onclick: () => {
              metric = definition.key;
              paint();
            },
          },
          definition.label,
        ),
      ),
    );
    const definition =
      PARTNER_METRICS.find((item) => item.key === metric) ?? PARTNER_METRICS[0];
    const mine: ChartPoint[] = ctx.measurements
      .map((item) => ({ date: item.measured_at, value: item[metric] }))
      .filter((point) => Number.isFinite(point.value));
    const theirs: ChartPoint[] = progress.series
      .map((item) => ({ date: item.measured_at, value: item[metric] }))
      .filter((point) => Number.isFinite(point.value));

    if (mine.length === 0 && theirs.length === 0) {
      renderLineChart(chartBox, [], { unit: definition.unit, height: 260 });
      return;
    }
    const primary = mine.length > 0 ? mine : theirs;
    const extras =
      mine.length > 0 && theirs.length > 0
        ? [{ points: theirs, unit: definition.unit, digits: 1 }]
        : [];
    renderLineChart(chartBox, primary, {
      unit: definition.unit,
      digits: 1,
      height: 260,
      extras,
    });
  };
  paint();

  const musclePercent =
    latest && latest.weight_kg > 0
      ? (latest.muscle_mass_kg / latest.weight_kg) * 100
      : null;

  return h(
    "div",
    { class: "partner-dashboard" },
    h(
      "div",
      { class: "partner-head" },
      h(
        "button",
        {
          class: "partner-person",
          type: "button",
          onclick: () => openFriendProfile(partner.id),
        },
        avatarEl(partner.avatar_url, partner.display_name, "md"),
        h(
          "span",
          { class: "partner-person-copy" },
          h("strong", null, partner.display_name),
          h("small", { class: "muted" }, "открыть профиль"),
        ),
      ),
      h(
        "button",
        {
          class: "text-button",
          type: "button",
          onclick: () => void onChangePartner(),
        },
        "Сменить",
      ),
    ),
    latest
      ? h(
          "div",
          { class: "partner-latest" },
          partnerStat("Вес", formatMetric(latest.weight_kg, "кг")),
          partnerStat("Мышцы", formatMetric(musclePercent, "%")),
          partnerStat("Жир", formatMetric(latest.body_fat_pct, "%")),
          h(
            "span",
            { class: "partner-latest-date muted" },
            formatDate(latest.measured_at),
          ),
        )
      : h("p", { class: "muted" }, "У пары пока нет измерений."),
    h(
      "div",
      { class: "partner-chart-head" },
      chips,
      legend,
    ),
    chartBox,
  );
}

function partnerStat(label: string, value: string): HTMLElement {
  return h(
    "span",
    { class: "partner-stat" },
    h("small", null, label),
    h("strong", null, value),
  );
}

function renderGoalsCard(ctx: AppContext): HTMLElement {
  const numberInput = (value: number | null, placeholder: string): HTMLInputElement =>
    h("input", {
      type: "number",
      step: "0.1",
      min: "0",
      placeholder,
      value: value === null ? "" : String(value),
    });
  const weightInput = numberInput(ctx.user.goal_weight_kg, "например 70");
  const fatInput = numberInput(ctx.user.goal_body_fat_pct, "например 18");
  const muscleInput = numberInput(ctx.user.goal_muscle_mass_kg, "например 36");
  const summary = h("div", { class: "goal-summary" });
  const error = h("p", { class: "profile-error", role: "alert" });

  const readGoal = (input: HTMLInputElement): number | null => {
    const raw = input.value.trim();
    return raw === "" ? null : Number(raw);
  };

  const paintSummary = (user: User): void => {
    const latest = ctx.measurements[0];
    if (!latest) {
      summary.replaceChildren(
        h("p", { class: "muted" }, "Загрузите измерение, чтобы видеть прогресс к цели."),
      );
      return;
    }
    const rows = [
      goalRow("Вес", latest.weight_kg, user.goal_weight_kg, "кг"),
      goalRow("Жир", latest.body_fat_pct, user.goal_body_fat_pct, "%"),
      goalRow("Мышцы", latest.muscle_mass_kg, user.goal_muscle_mass_kg, "кг"),
    ].filter((row): row is HTMLElement => row !== null);
    summary.replaceChildren(
      ...(rows.length > 0
        ? rows
        : [h("p", { class: "muted" }, "Целей пока нет. Задайте ориентир выше.")]),
    );
  };

  const save = h(
    "button",
    { class: "btn btn-primary", type: "submit" },
    "Сохранить цели",
  );
  const form = h(
    "form",
    {
      class: "goal-form",
      onsubmit: async (event: Event) => {
        event.preventDefault();
        error.textContent = "";
        save.disabled = true;
        try {
          const updated = await api.profile.setGoals({
            weight_kg: readGoal(weightInput),
            body_fat_pct: readGoal(fatInput),
            muscle_mass_kg: readGoal(muscleInput),
          });
          ctx.updateUser(updated);
          paintSummary(updated);
          ctx.toast("Цели сохранены");
        } catch (saveError) {
          error.textContent =
            saveError instanceof Error
              ? saveError.message
              : "Не удалось сохранить цели";
        } finally {
          save.disabled = false;
        }
      },
    },
    h(
      "div",
      { class: "goal-grid" },
      goalField("Вес, кг", weightInput),
      goalField("Жир, %", fatInput),
      goalField("Мышцы, кг", muscleInput),
    ),
    error,
    save,
  );

  paintSummary(ctx.user);
  return h(
    "article",
    { class: "card goals-card" },
    h(
      "header",
      { class: "card-head" },
      h("h2", null, "Цель"),
      h("span", { class: "muted" }, "ваши ориентиры"),
    ),
    form,
    summary,
  );
}

function goalField(label: string, input: HTMLInputElement): HTMLElement {
  return h("label", { class: "field" }, h("span", null, label), input);
}

function goalRow(
  label: string,
  current: number | null,
  target: number | null,
  unit: string,
): HTMLElement | null {
  if (current === null || target === null) return null;
  const diff = target - current;
  const done = Math.abs(diff) < 0.05;
  return h(
    "div",
    { class: "goal-row" },
    h("span", { class: "goal-label" }, label),
    h(
      "span",
      { class: "goal-values" },
      `${formatMetric(current, unit)} → ${formatMetric(target, unit)}`,
    ),
    h(
      "strong",
      { class: done ? "goal-done" : "goal-left" },
      done
        ? "цель достигнута"
        : `${diff > 0 ? "набрать" : "снизить"} ${formatNumber(Math.abs(diff), 1)} ${unit}`,
    ),
  );
}
