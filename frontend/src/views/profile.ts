import { api } from "../core/api.js";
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
import type { AppContext, Sex, User } from "../core/types.js";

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
    ),
  );
}
