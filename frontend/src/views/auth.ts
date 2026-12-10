import { ApiError, api } from "../api.js";
import { h } from "../dom.js";
import { icons } from "../icons.js";
import type { AuthProviders, RegisterResult, User } from "../types.js";

interface AuthOptions {
  providers: AuthProviders;
  onAuthenticated: (user: User) => void | Promise<void>;
}

const AUTH_ERRORS: Record<string, string> = {
  verification_failed: "Ссылка подтверждения недействительна или истекла.",
};

type Mode = "login" | "register";

export function renderAuth(options: AuthOptions): HTMLElement {
  let mode: Mode = "login";
  let pendingEmail = "";

  const title = h("h1", null, "С возвращением");
  const subtitle = h(
    "p",
    { class: "muted auth-subtitle" },
    "Войдите, чтобы вести дневник тела и следить за прогрессом друзей.",
  );
  const formError = h("p", { class: "auth-error", role: "alert" });
  const notice = h("p", { class: "auth-notice", role: "status" });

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
        notice.textContent = "";
        submit.disabled = true;
        submit.textContent = mode === "login" ? "Входим…" : "Создаём аккаунт…";
        try {
          if (mode === "login") {
            const user = await api.login(emailInput.value.trim(), passwordInput.value);
            await options.onAuthenticated(user);
          } else {
            const result = await api.register(
              emailInput.value.trim(),
              passwordInput.value,
              nameInput.value.trim(),
              inviteInput.value.trim(),
            );
            showVerification(emailInput.value.trim(), result);
          }
        } catch (error) {
          if (error instanceof ApiError && error.status === 403) {
            pendingEmail = emailInput.value.trim();
            resendRow.hidden = false;
          }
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

  const verification = h("div", { class: "auth-verify", hidden: true });
  const resendRow = h(
    "div",
    { class: "auth-resend", hidden: true },
    h("span", { class: "muted" }, "Не пришло письмо?"),
    h(
      "button",
      { class: "text-button", type: "button", onclick: () => void resend() },
      "Отправить ещё раз",
    ),
  );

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
    resendRow.hidden = true;
  }
  setMode("login");

  function showNotice(
    text: string,
    kind: "success" | "error" | "info",
    url?: string | null,
  ): void {
    notice.className = `auth-notice ${kind}`;
    notice.replaceChildren(text);
    if (url) {
      notice.append(" ", h("a", { href: url }, "Открыть ссылку"));
    }
  }

  function showVerification(email: string, result: RegisterResult): void {
    pendingEmail = email;
    form.hidden = true;
    tabs.hidden = true;
    resendRow.hidden = true;
    formError.textContent = "";
    verification.hidden = false;
    const nodes: (Node | string)[] = [
      h("div", { class: "auth-verify-icon", html: icons.mail }),
      h("h2", null, "Проверьте почту"),
      h(
        "p",
        { class: "muted" },
        "Мы отправили ссылку для подтверждения на ",
        h("strong", null, email),
        ".",
      ),
    ];
    if (result.verification_url) {
      nodes.push(
        h(
          "a",
          { class: "btn btn-primary", href: result.verification_url },
          "Открыть ссылку (режим разработки)",
        ),
      );
    }
    nodes.push(
      h(
        "p",
        { class: "auth-hint muted" },
        result.email_sent
          ? "Письмо может попасть в спам. Ссылка действует 24 часа."
          : "Письмо не отправлено. Проверьте SMTP-настройки или ссылку в логах сервера.",
      ),
      h(
        "button",
        { class: "btn", type: "button", onclick: () => void resend() },
        "Отправить ещё раз",
      ),
      h(
        "button",
        {
          class: "btn btn-ghost",
          type: "button",
          onclick: () => {
            verification.hidden = true;
            form.hidden = false;
            tabs.hidden = false;
            emailInput.value = email;
            setMode("login");
          },
        },
        "Вернуться ко входу",
      ),
    );
    verification.replaceChildren(...nodes);
    showNotice(
      result.email_sent ? "Письмо отправлено." : "Проверьте логи сервера.",
      result.email_sent ? "success" : "info",
      result.verification_url,
    );
  }

  async function resend(): Promise<void> {
    const email = pendingEmail || emailInput.value.trim();
    if (!email) {
      formError.textContent = "Введите почту";
      return;
    }
    formError.textContent = "";
    try {
      const result = await api.resendVerification(email);
      showNotice(
        result.email_sent ? "Письмо отправлено ещё раз." : "Если аккаунт существует, письмо отправлено.",
        "info",
        result.verification_url,
      );
      resendRow.hidden = true;
    } catch (error) {
      formError.textContent =
        error instanceof Error ? error.message : "Не удалось отправить письмо";
    }
  }

  const params = new URLSearchParams(window.location.search);
  if (params.get("email_verified") === "1") {
    showNotice("Почта подтверждена. Теперь можно войти.", "success");
    params.delete("email_verified");
  }
  const authError = params.get("auth_error");
  if (authError) {
    showNotice(
      AUTH_ERRORS[authError] ?? "Не удалось подтвердить почту. Попробуйте ещё раз.",
      "error",
    );
    params.delete("auth_error");
  }
  if (window.location.search) {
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
      resendRow,
      verification,
      notice,
      h(
        "p",
        { class: "auth-legal muted" },
        "Продолжая, вы соглашаетесь, что это личный трекер, а не медицинский сервис.",
      ),
    ),
  );
}
