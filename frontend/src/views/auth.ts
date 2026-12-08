import { api } from "../api.js";
import { h } from "../dom.js";
import { icons } from "../icons.js";
import type { AuthProviders, User } from "../types.js";

interface AuthOptions {
  providers: AuthProviders;
  onAuthenticated: (user: User) => void | Promise<void>;
}

const AUTH_ERRORS: Record<string, string> = {
  access_denied: "Вход отменён.",
  state_mismatch: "Сессия входа истекла. Попробуйте снова.",
  provider_error: "Не удалось войти через соцсеть.",
  provider_unavailable: "Соцсеть временно недоступна. Попробуйте позже.",
  account_conflict: "Этот аккаунт уже привязан к другому пользователю.",
};

type Mode = "login" | "register";

export function renderAuth(options: AuthOptions): HTMLElement {
  let mode: Mode = "login";

  const title = h("h1", null, "С возвращением");
  const subtitle = h(
    "p",
    { class: "muted auth-subtitle" },
    "Войдите, чтобы вести дневник тела и следить за прогрессом друзей.",
  );
  const formError = h("p", { class: "auth-error", role: "alert" });

  const emailInput = h("input", {
    type: "email",
    name: "email",
    autocomplete: "email",
    placeholder: "you@example.com",
    required: true,
  });
  const passwordInput = h("input", {
    type: "password",
    name: "password",
    autocomplete: "current-password",
    placeholder: "Минимум 8 символов",
    required: true,
    minLength: 8,
  });
  const nameInput = h("input", {
    type: "text",
    name: "name",
    autocomplete: "name",
    placeholder: "Как вас зовут",
  });
  const nameField = h(
    "label",
    { class: "field register-only" },
    h("span", null, "Имя"),
    nameInput,
  );
  const inviteInput = h("input", {
    type: "text",
    name: "invite",
    placeholder: "Код от того, кто вас пригласил",
    autocomplete: "off",
  });
  const inviteField = h(
    "label",
    { class: "field invite-only" },
    h("span", null, "Код приглашения"),
    inviteInput,
  );

  const submit = h(
    "button",
    { class: "btn btn-primary auth-submit", type: "submit" },
    "Войти",
  );

  const form = h(
    "form",
    {
      class: "auth-form",
      onsubmit: async (event: Event) => {
        event.preventDefault();
        formError.textContent = "";
        submit.disabled = true;
        submit.textContent = mode === "login" ? "Входим…" : "Создаём аккаунт…";
        try {
          const user =
            mode === "login"
              ? await api.login(emailInput.value.trim(), passwordInput.value)
              : await api.register(
                  emailInput.value.trim(),
                  passwordInput.value,
                  nameInput.value.trim(),
                  inviteInput.value.trim(),
                );
          await options.onAuthenticated(user);
        } catch (error) {
          formError.textContent =
            error instanceof Error ? error.message : "Не получилось. Попробуйте ещё раз.";
        } finally {
          submit.disabled = false;
          submit.textContent = mode === "login" ? "Войти" : "Зарегистрироваться";
        }
      },
    },
    h("label", { class: "field" }, h("span", null, "Почта"), emailInput),
    h("label", { class: "field" }, h("span", null, "Пароль"), passwordInput),
    nameField,
    inviteField,
    formError,
    submit,
  );

  const loginTab = h(
    "button",
    { type: "button", class: "active", onclick: () => setMode("login") },
    "Вход",
  );
  const registerTab = h(
    "button",
    { type: "button", onclick: () => setMode("register") },
    "Регистрация",
  );
  const tabs = h("div", { class: "segmented auth-tabs" }, loginTab, registerTab);

  function setMode(next: Mode): void {
    mode = next;
    loginTab.classList.toggle("active", next === "login");
    registerTab.classList.toggle("active", next === "register");
    nameField.hidden = next === "login";
    inviteField.hidden = next === "login" || !options.providers.invite_required;
    passwordInput.autocomplete = next === "login" ? "current-password" : "new-password";
    title.textContent = next === "login" ? "С возвращением" : "Создать аккаунт";
    subtitle.textContent =
      next === "login"
        ? "Войдите, чтобы вести дневник тела и следить за прогрессом друзей."
        : "Пара полей — и можно загружать первый отчёт InBody.";
    submit.textContent = next === "login" ? "Войти" : "Зарегистрироваться";
    formError.textContent = "";
  }
  setMode("login");

  const oauthButtons: HTMLElement[] = [];
  if (options.providers.google) {
    oauthButtons.push(
      h(
        "a",
        { class: "oauth-btn google", href: "/api/auth/oauth/google/start" },
        h("span", { class: "oauth-badge google" }, "G"),
        "Продолжить с Google",
        h("span", { class: "oauth-arrow", html: icons.arrow }),
      ),
    );
  }
  if (options.providers.vk) {
    oauthButtons.push(
      h(
        "a",
        { class: "oauth-btn vk", href: "/api/auth/oauth/vk/start" },
        h("span", { class: "oauth-badge vk" }, "VK"),
        "Продолжить с ВКонтакте",
        h("span", { class: "oauth-arrow", html: icons.arrow }),
      ),
    );
  }

  const oauthBlock =
    oauthButtons.length > 0
      ? h(
          "div",
          { class: "oauth-block" },
          h("div", { class: "auth-divider" }, h("span", null, "или")),
          h("div", { class: "oauth-row" }, ...oauthButtons),
        )
      : h(
          "p",
          { class: "auth-provider-note muted" },
          "Вход через Google и ВКонтакте появится после настройки OAuth на сервере.",
        );

  const params = new URLSearchParams(window.location.search);
  const authError = params.get("auth_error");
  if (authError) {
    formError.textContent =
      AUTH_ERRORS[authError] ?? "Не удалось войти. Попробуйте ещё раз.";
    params.delete("auth_error");
    const query = params.toString();
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`,
    );
  }

  return h(
    "section",
    { class: "auth-view" },
    h(
      "div",
      { class: "auth-card card" },
      h(
        "div",
        { class: "auth-brand" },
        h("span", { class: "brand-mark" }, "WY"),
        h("span", { class: "auth-brand-name" }, "WatchYourBody"),
      ),
      title,
      subtitle,
      tabs,
      form,
      oauthBlock,
      h(
        "p",
        { class: "auth-legal muted" },
        "Продолжая, вы соглашаетесь, что это личный трекер, а не медицинский сервис.",
      ),
    ),
  );
}
