import { ApiError, api } from "../core/api.js";
import { h } from "../core/dom.js";
import { icons } from "../ui/icons.js";
import type { AuthProviders, RegisterResult, User } from "../core/types.js";

interface AuthOptions {
  providers: AuthProviders;
  onAuthenticated: (user: User) => void | Promise<void>;
  resetToken?: string | null;
  onResetDone?: () => void;
}

const AUTH_ERRORS: Record<string, string> = {
  verification_failed: "Ссылка подтверждения недействительна или истекла.",
};

type Mode = "login" | "register" | "forgot";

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
  const inviteInput = h("input", {
    type: "text",
    name: "invite",
    placeholder: "Код от того, кто вас пригласил",
    autocomplete: "off",
  });

  const emailField = h(
    "label",
    { class: "field" },
    h("span", null, "Почта"),
    emailInput,
  );
  const passwordField = h(
    "label",
    { class: "field" },
    h("span", null, "Пароль"),
    passwordInput,
  );
  const nameField = h(
    "label",
    { class: "field" },
    h("span", null, "Имя"),
    nameInput,
  );
  const inviteField = h(
    "label",
    { class: "field" },
    h("span", null, "Код приглашения"),
    inviteInput,
  );

  const submit = h(
    "button",
    { class: "btn btn-primary auth-submit", type: "submit" },
    "Войти",
  );

  const forgotRow = h(
    "div",
    { class: "auth-links" },
    h(
      "button",
      { class: "text-button", type: "button", onclick: () => setMode("forgot") },
      "Забыли пароль?",
    ),
  );
  const backRow = h(
    "div",
    { class: "auth-links" },
    h(
      "button",
      { class: "text-button", type: "button", onclick: () => setMode("login") },
      "Вернуться ко входу",
    ),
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
        submit.textContent =
          mode === "login"
            ? "Входим…"
            : mode === "register"
              ? "Создаём аккаунт…"
              : "Отправляем…";
        try {
          if (mode === "forgot") {
            const result = await api.forgotPassword(emailInput.value.trim());
            showNotice(
              result.email_sent
                ? "Письмо со ссылкой отправлено."
                : "Если почта зарегистрирована, письмо со ссылкой отправлено.",
              "info",
              result.verification_url,
            );
          } else if (mode === "login") {
            const user = await api.login(
              emailInput.value.trim(),
              passwordInput.value,
            );
            await options.onAuthenticated(user);
          } else {
            const result = await api.register(
              emailInput.value.trim(),
              passwordInput.value,
              nameInput.value.trim(),
              inviteInput.value.trim(),
            );
            if (result.auto_login) {
              const user = await api.me();
              if (user) {
                await options.onAuthenticated(user);
                return;
              }
            }
            showVerification(emailInput.value.trim(), result);
          }
        } catch (error) {
          if (error instanceof ApiError && error.status === 403) {
            pendingEmail = emailInput.value.trim();
            resendRow.hidden = false;
          }
          formError.textContent =
            error instanceof Error
              ? error.message
              : "Не получилось. Попробуйте ещё раз.";
        } finally {
          submit.disabled = false;
          submit.textContent =
            mode === "login"
              ? "Войти"
              : mode === "register"
                ? "Зарегистрироваться"
                : "Отправить ссылку";
        }
      },
    },
    emailField,
    passwordField,
    nameField,
    inviteField,
    formError,
    submit,
    forgotRow,
    backRow,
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
  const resetBox = h("div", { class: "auth-verify", hidden: true });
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
    tabs.hidden = next === "forgot";
    passwordField.hidden = next === "forgot";
    nameField.hidden = next !== "register";
    inviteField.hidden =
      next !== "register" || !options.providers.invite_required;
    forgotRow.hidden = next !== "login";
    backRow.hidden = next !== "forgot";
    passwordInput.autocomplete =
      next === "login" ? "current-password" : "new-password";
    title.textContent =
      next === "login"
        ? "С возвращением"
        : next === "register"
          ? "Создать аккаунт"
          : "Восстановить пароль";
    subtitle.textContent =
      next === "login"
        ? "Войдите, чтобы вести дневник тела и следить за прогрессом друзей."
        : next === "register"
          ? "Пара полей — и можно загружать первый отчёт InBody."
          : "Введите почту аккаунта — пришлём ссылку для нового пароля.";
    submit.textContent =
      next === "login"
        ? "Войти"
        : next === "register"
          ? "Зарегистрироваться"
          : "Отправить ссылку";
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
    if (url) notice.append(" ", h("a", { href: url }, "Открыть ссылку"));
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
        result.email_sent
          ? "Письмо отправлено ещё раз."
          : "Если аккаунт существует, письмо отправлено.",
        "info",
        result.verification_url,
      );
      resendRow.hidden = true;
    } catch (error) {
      formError.textContent =
        error instanceof Error ? error.message : "Не удалось отправить письмо";
    }
  }

  function showReset(token: string): void {
    form.hidden = true;
    tabs.hidden = true;
    forgotRow.hidden = true;
    backRow.hidden = true;
    verification.hidden = true;
    resetBox.hidden = false;
    title.textContent = "Новый пароль";
    subtitle.textContent = "Придумайте новый пароль для аккаунта.";

    const newPassword = h("input", {
      type: "password",
      autocomplete: "new-password",
      placeholder: "Минимум 8 символов",
      required: true,
      minLength: 8,
    });
    const resetError = h("p", { class: "auth-error", role: "alert" });
    const resetSubmit = h(
      "button",
      { class: "btn btn-primary auth-submit", type: "submit" },
      "Сохранить пароль",
    );
    const resetForm = h(
      "form",
      {
        class: "auth-form",
        onsubmit: async (event: Event) => {
          event.preventDefault();
          resetError.textContent = "";
          resetSubmit.disabled = true;
          resetSubmit.textContent = "Сохраняем…";
          try {
            await api.resetPassword(token, newPassword.value);
            options.onResetDone?.();
            resetBox.hidden = true;
            form.hidden = false;
            tabs.hidden = false;
            showNotice("Пароль изменён. Войдите с новым паролем.", "success");
            setMode("login");
          } catch (error) {
            resetError.textContent =
              error instanceof Error ? error.message : "Не удалось сменить пароль";
          } finally {
            resetSubmit.disabled = false;
            resetSubmit.textContent = "Сохранить пароль";
          }
        },
      },
      h(
        "label",
        { class: "field" },
        h("span", null, "Новый пароль"),
        newPassword,
      ),
      resetError,
      resetSubmit,
    );
    resetBox.replaceChildren(
      h("div", { class: "auth-verify-icon", html: icons.mail }),
      h("h2", null, "Сброс пароля"),
      h("p", { class: "muted" }, "Ссылка действует один час."),
      resetForm,
      h(
        "button",
        {
          class: "btn btn-ghost",
          type: "button",
          onclick: () => {
            options.onResetDone?.();
            resetBox.hidden = true;
            form.hidden = false;
            tabs.hidden = false;
            setMode("login");
          },
        },
        "Вернуться ко входу",
      ),
    );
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

  if (options.resetToken) {
    showReset(options.resetToken);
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
      resetBox,
      notice,
      h(
        "p",
        { class: "auth-legal muted" },
        "Продолжая, вы соглашаетесь, что это личный трекер, а не медицинский сервис.",
      ),
    ),
  );
}
