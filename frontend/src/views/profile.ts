import { api } from "../core/api.js";
import {
  disablePush,
  enablePush,
  getPushStatus,
} from "../core/push.js";
import { avatarEl, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import { sexLabel } from "../core/format.js";
import {
  FONT_SCALE_MAX,
  FONT_SCALE_MIN,
  FONT_SCALE_STEP,
  applyFontScale,
  currentFontScale,
} from "../core/settings.js";
import type { AppContext, NotificationSettings, Sex, User } from "../core/types.js";

const SEX_OPTIONS: { value: Sex; label: string; symbol: string }[] = [
  { value: "male", label: "Мужской", symbol: "♂" },
  { value: "female", label: "Женский", symbol: "♀" },
];

export function renderProfile(ctx: AppContext): HTMLElement {
  let currentUser: User = ctx.user;
  let selectedSex: Sex | null = currentUser.sex;

  const avatarBox = h("div", { class: "profile-avatar" });
  const identityName = h("h2", null, "");
  const identityEmail = h("p", { class: "muted" }, "");
  const sexBadge = h("span", { class: "sex-badge" }, "");
  const emailStatus = h("span", { class: "profile-email-status" });
  const resendButton = h(
    "button",
    { class: "text-button profile-resend", type: "button" },
    "Отправить письмо ещё раз",
  );
  const notice = h("p", { class: "profile-notice", role: "status" });
  const error = h("p", { class: "profile-error", role: "alert" });

  const fileInput = h("input", {
    type: "file",
    accept: "image/*",
    class: "sr-only",
  });
  const avatarButton = h(
    "button",
    { class: "btn", type: "button", onclick: () => fileInput.click() },
    "Изменить фото",
  );

  const emailInput = h("input", {
    type: "email",
    placeholder: "you@example.com",
    autocomplete: "email",
  });
  const currentPasswordInput = h("input", {
    type: "password",
    placeholder: "Текущий пароль",
    autocomplete: "current-password",
  });
  const birthDateInput = h("input", {
    type: "date",
    max: new Date().toISOString().slice(0, 10),
    autocomplete: "bday",
  });

  const sexButtons = SEX_OPTIONS.map((option) =>
    h(
      "button",
      {
        type: "button",
        class: `sex-option ${option.value}`,
        onclick: () => {
          selectedSex = option.value;
          syncSex();
        },
      },
      h("span", { class: "sex-symbol" }, option.symbol),
      h("span", null, option.label),
    ),
  );
  const sexChoice = h(
    "div",
    { class: "sex-choice", role: "group", "aria-label": "Пол" },
    ...sexButtons,
  );

  const syncSex = (): void => {
    sexButtons.forEach((button, index) => {
      button.classList.toggle("active", SEX_OPTIONS[index].value === selectedSex);
    });
  };

  const saveButton = h(
    "button",
    { class: "btn btn-primary", type: "submit" },
    "Сохранить",
  );

  const notifyBox = h(
    "div",
    { class: "notify-box" },
    h("p", { class: "muted" }, "Загружаем…"),
  );
  const notificationsCard = h(
    "section",
    { class: "settings-card card" },
    h("h2", null, "Уведомления"),
    notifyBox,
  );

  const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

  const loadNotifications = async (): Promise<void> => {
    try {
      renderNotifications(await api.profile.notifications());
    } catch (loadError) {
      notifyBox.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          loadError instanceof Error
            ? loadError.message
            : "Не удалось загрузить настройки",
        ),
      );
    }
  };

  const renderNotifications = (
    settings: NotificationSettings,
    flash = "",
  ): void => {
    const pushStatus = h("p", { class: "notify-status" }, "Проверяем…");
    const pushToggle = h(
      "button",
      { class: "btn", type: "button" },
      "Включить push",
    );
    const pushTest = h(
      "button",
      { class: "btn", type: "button", hidden: true },
      "Тест",
    );
    const pushBox = h(
      "div",
      { class: "notify-push" },
      h("strong", null, "Web Push"),
      pushStatus,
      h("div", { class: "notify-actions" }, pushToggle, pushTest),
    );

    const refreshPush = async (): Promise<void> => {
      const status = await getPushStatus(settings);
      if (!status.available) {
        pushStatus.textContent = "Push не настроен на сервере (VAPID-ключи).";
        pushToggle.hidden = true;
        pushTest.hidden = true;
        return;
      }
      if (!status.supported) {
        pushStatus.textContent = status.reason ?? "Не поддерживается браузером.";
        pushToggle.hidden = true;
        pushTest.hidden = true;
        return;
      }
      pushToggle.hidden = false;
      pushToggle.textContent = status.subscribed ? "Отключить" : "Включить push";
      pushTest.hidden = !status.subscribed;
      pushStatus.textContent = status.subscribed
        ? "Уведомления включены."
        : status.permission === "denied"
          ? "Уведомления запрещены в настройках браузера."
          : "Уведомления выключены.";
    };
    void refreshPush();

    pushToggle.addEventListener("click", async () => {
      pushToggle.disabled = true;
      try {
        if (pushToggle.textContent === "Отключить") {
          await disablePush();
        } else if (settings.vapid_public_key) {
          const errorText = await enablePush(settings.vapid_public_key);
          if (errorText) pushStatus.textContent = errorText;
        }
        await refreshPush();
      } finally {
        pushToggle.disabled = false;
      }
    });
    pushTest.addEventListener("click", async () => {
      pushTest.disabled = true;
      try {
        const result = await api.profile.testNotification();
        pushStatus.textContent = result.detail;
      } catch (testError) {
        pushStatus.textContent =
          testError instanceof Error ? testError.message : "Не отправлено";
      } finally {
        pushTest.disabled = false;
      }
    });

    const eventDefs = [
      ["new_report", "Новый отчёт друга"],
      ["inactivity", "Больше недели без отчётов"],
      ["goals", "Напоминание о целях"],
      ["training", "Тренировка по расписанию"],
      ["messages", "Новые сообщения в чате"],
    ] as const;
    const eventInputs = eventDefs.map(([key, label]) => {
      const input = h("input", { type: "checkbox", checked: settings[key] });
      return { key, input, label };
    });

    const selectedDays = new Set(settings.training_days);
    const trainingTimes = new Map<number, string>(
      Object.entries(settings.training_times ?? {}).map(([day, value]) => [
        Number(day),
        value,
      ]),
    );
    for (const day of selectedDays) {
      if (!trainingTimes.has(day)) trainingTimes.set(day, settings.training_time);
    }
    const timePopover = h("div", {
      class: "training-time-popover",
      hidden: true,
    });
    let pendingDay: number | null = null;
    const dayButtons: HTMLButtonElement[] = [];

    function openTimePopover(day: number): void {
      pendingDay = day;
      const input = h("input", {
        type: "time",
        value: trainingTimes.get(day) ?? settings.training_time,
      });
      const apply = (): void => {
        if (pendingDay === null) return;
        trainingTimes.set(pendingDay, input.value || "09:00");
        selectedDays.add(pendingDay);
        dayButtons[pendingDay]?.classList.add("active");
        timePopover.hidden = true;
        pendingDay = null;
      };
      input.addEventListener("change", apply);
      timePopover.replaceChildren(
        h("span", null, `Время для ${WEEKDAYS[day]}`),
        input,
        h(
          "button",
          { class: "text-button", type: "button", onclick: apply },
          "ОК",
        ),
        h(
          "button",
          {
            class: "text-button",
            type: "button",
            onclick: () => {
              timePopover.hidden = true;
              pendingDay = null;
            },
          },
          "Отмена",
        ),
      );
      timePopover.hidden = false;
      input.focus();
    }

    WEEKDAYS.forEach((label, index) => {
      const button = h(
        "button",
        {
          type: "button",
          class: `chip${selectedDays.has(index) ? " active" : ""}`,
          onclick: () => {
            if (selectedDays.has(index)) {
              selectedDays.delete(index);
              trainingTimes.delete(index);
              button.classList.remove("active");
              timePopover.hidden = true;
              pendingDay = null;
            } else {
              openTimePopover(index);
            }
          },
        },
        label,
      );
      dayButtons.push(button);
    });
    const status = h("p", { class: "notify-status", role: "status" });
    const save = h(
      "button",
      { class: "btn btn-primary", type: "submit" },
      "Сохранить",
    );
    const test = h(
      "button",
      { class: "btn", type: "button" },
      "Тест",
    );
    test.addEventListener("click", async () => {
      test.disabled = true;
      status.textContent = "Отправляем…";
      try {
        const result = await api.profile.testNotification();
        status.textContent = result.detail;
      } catch (testError) {
        status.textContent =
          testError instanceof Error ? testError.message : "Не отправлено";
      } finally {
        test.disabled = false;
      }
    });

    const form = h(
      "form",
      {
        class: "notify-form",
        onsubmit: async (event: Event) => {
          event.preventDefault();
          status.textContent = "";
          save.disabled = true;
          try {
            const updated = await api.profile.updateNotifications({
              new_report:
                eventInputs.find((item) => item.key === "new_report")?.input
                  .checked ?? true,
              inactivity:
                eventInputs.find((item) => item.key === "inactivity")?.input
                  .checked ?? true,
              goals:
                eventInputs.find((item) => item.key === "goals")?.input
                  .checked ?? true,
              training:
                eventInputs.find((item) => item.key === "training")?.input
                  .checked ?? true,
              messages:
                eventInputs.find((item) => item.key === "messages")?.input
                  .checked ?? true,
              training_time:
                [...trainingTimes.values()][0] || settings.training_time,
              training_days: [...selectedDays].sort((left, right) => left - right),
              training_schedule: Object.fromEntries(
                [...selectedDays].map((day) => [
                  day,
                  (trainingTimes.get(day) ?? settings.training_time) || "09:00",
                ]),
              ),
            });
            renderNotifications(updated, "Сохранено");
          } catch (saveError) {
            status.textContent =
              saveError instanceof Error ? saveError.message : "Не сохранено";
            save.disabled = false;
          }
        },
      },
      pushBox,
      h(
        "div",
        { class: "notify-events" },
        ...eventInputs.map((item) =>
          h(
            "label",
            { class: "notify-check" },
            item.input,
            h("span", null, item.label),
          ),
        ),
      ),
      h("div", { class: "profile-divider" }),
      h(
        "div",
        { class: "notify-training" },
        h("strong", null, "График тренировок"),
        h(
          "p",
          { class: "muted" },
          "Напоминание придёт в выбранные дни в указанное время.",
        ),
        h("div", { class: "chip-row training-days" }, ...dayButtons),
        timePopover,
      ),
      status,
      h("div", { class: "notify-actions" }, save, test),
    );
    if (flash) status.textContent = flash;
    notifyBox.replaceChildren(form);
  };

  const refresh = (): void => {
    avatarBox.replaceChildren(
      avatarEl(currentUser.avatar_url, currentUser.display_name, "xl"),
    );
    identityName.textContent = currentUser.display_name;
    identityEmail.textContent = currentUser.email ?? "Почта не указана";
    sexBadge.textContent = sexLabel(currentUser.sex);
    sexBadge.className = `sex-badge ${currentUser.sex ?? "unknown"}`;
    emailStatus.textContent = currentUser.email_verified
      ? "Почта подтверждена"
      : "Почта не подтверждена";
    emailStatus.className = `profile-email-status ${
      currentUser.email_verified ? "ok" : "warn"
    }`;
    resendButton.hidden = currentUser.email_verified || !currentUser.email;
    emailInput.value = currentUser.email ?? "";
    birthDateInput.value = currentUser.birth_date ?? "";
    selectedSex = currentUser.sex;
    syncSex();
  };
  refresh();

  resendButton.addEventListener("click", async () => {
    if (!currentUser.email) return;
    error.textContent = "";
    notice.textContent = "";
    resendButton.disabled = true;
    try {
      const result = await api.resendVerification(currentUser.email);
      notice.replaceChildren(
        result.email_sent
          ? "Письмо отправлено ещё раз."
          : "Письмо не отправлено. Проверьте SMTP-настройки.",
      );
      if (result.verification_url) {
        notice.append(
          " ",
          h("a", { href: result.verification_url }, "Открыть ссылку"),
        );
      }
    } catch (resendError) {
      error.textContent =
        resendError instanceof Error
          ? resendError.message
          : "Не удалось отправить письмо";
    } finally {
      resendButton.disabled = false;
    }
  });

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    fileInput.value = "";
    if (!file) return;
    error.textContent = "";
    notice.textContent = "";
    avatarButton.disabled = true;
    const previousLabel = avatarButton.textContent;
    avatarButton.textContent = "Загружаем…";
    try {
      const updated = await api.profile.uploadAvatar(file);
      currentUser = updated;
      ctx.updateUser(updated);
      refresh();
      notice.textContent = "Аватар обновлён.";
    } catch (uploadError) {
      error.textContent =
        uploadError instanceof Error
          ? uploadError.message
          : "Не удалось загрузить аватар";
    } finally {
      avatarButton.disabled = false;
      avatarButton.textContent = previousLabel;
    }
  });

  const form = h(
    "form",
    {
      class: "profile-form",
      onsubmit: async (event: Event) => {
        event.preventDefault();
        error.textContent = "";
        notice.textContent = "";

        const payload: {
          email?: string;
          sex?: Sex;
          birth_date?: string;
          current_password?: string;
        } = {};
        const email = emailInput.value.trim();
        if (email && email.toLowerCase() !== (currentUser.email ?? "").toLowerCase()) {
          payload.email = email;
          if (currentPasswordInput.value) {
            payload.current_password = currentPasswordInput.value;
          }
        }
        if (selectedSex && selectedSex !== currentUser.sex) {
          payload.sex = selectedSex;
        }
        const birthDate = birthDateInput.value.trim();
        if (birthDate !== (currentUser.birth_date ?? "")) {
          payload.birth_date = birthDate;
        }

        if (
          !payload.email &&
          !payload.sex &&
          payload.birth_date === undefined
        ) {
          notice.textContent = "Изменений нет.";
          return;
        }

        saveButton.disabled = true;
        try {
          const result = await api.profile.update(payload);
          currentUser = result.user;
          ctx.updateUser(currentUser);
          currentPasswordInput.value = "";
          refresh();
          if (result.email_changed) {
            notice.replaceChildren(
              result.verification_sent
                ? "Почта изменена. Проверьте письмо и подтвердите новый адрес."
                : "Почта изменена, но письмо не отправлено. Проверьте SMTP-настройки.",
            );
            if (result.verification_url) {
              notice.append(
                " ",
                h("a", { href: result.verification_url }, "Открыть ссылку"),
              );
            }
          } else {
            notice.textContent = "Профиль сохранён.";
          }
        } catch (saveError) {
          error.textContent =
            saveError instanceof Error ? saveError.message : "Не удалось сохранить профиль";
        } finally {
          saveButton.disabled = false;
        }
      },
    },
    h(
      "label",
      { class: "field" },
      h("span", null, "Почта"),
      emailInput,
      h("span", { class: "profile-email-line" }, emailStatus, resendButton),
    ),
    h(
      "label",
      { class: "field" },
      h("span", null, "Текущий пароль"),
      currentPasswordInput,
      h("small", { class: "muted" }, "Нужен только для смены почты."),
    ),
    h(
      "label",
      { class: "field" },
      h("span", null, "Дата рождения"),
      birthDateInput,
      h("small", { class: "muted" }, "Используется в профиле и расчётах возраста."),
    ),
    h(
      "div",
      { class: "field" },
      h("span", null, "Пол"),
      sexChoice,
      h("small", { class: "muted" }, "Пол определяет схему тела: мужскую или женскую."),
    ),
    error,
    notice,
    saveButton,
  );

  const fontValue = h(
    "output",
    { class: "font-value" },
    `${Math.round(currentFontScale() * 100)}%`,
  );
  const fontSlider = h("input", {
    type: "range",
    class: "font-slider",
    min: String(FONT_SCALE_MIN),
    max: String(FONT_SCALE_MAX),
    step: String(FONT_SCALE_STEP),
    value: String(currentFontScale()),
    "aria-label": "Размер шрифта",
    oninput: (event: Event) => {
      const value = Number((event.target as HTMLInputElement).value);
      applyFontScale(value);
      fontValue.textContent = `${Math.round(value * 100)}%`;
    },
  });

  void loadNotifications();
  return h(
    "section",
    { class: "view" },
    viewHead("Аккаунт", "Профиль"),
    h(
      "div",
      { class: "profile-layout" },
      h(
        "article",
        { class: "card profile-card" },
        h(
          "div",
          { class: "profile-identity" },
          avatarBox,
          h(
            "div",
            { class: "profile-identity-copy" },
            identityName,
            identityEmail,
            sexBadge,
          ),
        ),
        h(
          "div",
          { class: "profile-avatar-actions" },
          avatarButton,
          fileInput,
          h("p", { class: "hint muted" }, "JPG, PNG или WebP, до 15 МБ"),
        ),
        h("div", { class: "profile-divider" }),
        form,
      ),
      h(
        "aside",
        { class: "profile-aside" },
        h(
          "section",
          { class: "settings-card card" },
          h("h2", null, "Настройки"),
          h(
            "div",
            { class: "settings-row" },
            h(
              "div",
              null,
              h("strong", null, "Размер шрифта"),
              h(
                "p",
                { class: "muted" },
                "Крупнее текст в приложении. Настройка сохраняется в браузере.",
              ),
            ),
            h(
              "div",
              { class: "font-scale" },
              h(
                "div",
                { class: "font-slider-head" },
                h("span", { class: "muted" }, "Меньше"),
                fontValue,
                h("span", { class: "muted" }, "Больше"),
              ),
              fontSlider,
              h(
                "p",
                { class: "font-preview" },
                "Пример: «Сегодня · Проверка связи · 11:58»",
              ),
            ),
          ),
        ),
        notificationsCard,
      ),
    ),
  );
}
