import { api } from "../core/api.js";
import { avatarEl, confirmAction, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import { sexLabel } from "../core/format.js";
import type {
  AdminUser,
  AdminUserDetails,
  AppContext,
  LoginEvent,
} from "../core/types.js";

let selectedUserId: number | null = null;

function formatDateTime(value: string | number | null): string {
  if (value === null) return "—";
  const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("ru-RU", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(date);
}

export function renderAdmin(ctx: AppContext): HTMLElement {
  if (!ctx.user.is_admin) {
    return h(
      "section",
      { class: "view" },
      viewHead("Служебный раздел", "Админ-панель"),
      h(
        "div",
        { class: "card" },
        h("h2", null, "Нет доступа"),
        h("p", { class: "muted" }, "Для этого раздела нужны права администратора."),
      ),
    );
  }

  const searchInput = h("input", {
    type: "search",
    placeholder: "Почта, имя или код друга",
    "aria-label": "Поиск пользователей",
  });
  const userList = h("div", { class: "admin-user-list" });
  const detail = h("div", { class: "admin-detail" });
  const journal = h("div", { class: "admin-journal" });
  const notice = h("p", { class: "admin-notice", role: "status" });
  const searchForm = h(
    "form",
    {
      class: "admin-search",
      onsubmit: (event: Event) => {
        event.preventDefault();
        void loadUsers(searchInput.value);
      },
    },
    searchInput,
    h("button", { class: "btn btn-primary", type: "submit" }, "Найти"),
  );

  const refresh = async (): Promise<void> => {
    await loadUsers(searchInput.value);
    if (selectedUserId !== null) await selectUser(selectedUserId);
  };

  const selectUser = async (userId: number): Promise<void> => {
    selectedUserId = userId;
    userList.querySelectorAll<HTMLElement>(".admin-user").forEach((element) => {
      element.classList.toggle(
        "active",
        Number(element.dataset.userId) === userId,
      );
    });
    detail.replaceChildren(h("p", { class: "muted" }, "Загружаем…"));
    try {
      const details = await api.admin.user(userId);
      detail.replaceChildren(renderDetails(details, ctx, refresh, notice));
      const events = await api.admin.logins(userId);
      journal.replaceChildren(renderJournal(events, details.user.display_name));
    } catch (error) {
      detail.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error ? error.message : "Не удалось загрузить пользователя",
        ),
      );
    }
  };

  const loadUsers = async (query: string): Promise<void> => {
    try {
      const users = await api.admin.users(query);
      if (users.length === 0) {
        userList.replaceChildren(
          h("p", { class: "muted" }, "Никого не нашли."),
        );
        return;
      }
      userList.replaceChildren(
        ...users.map((user) => renderUserRow(user, selectUser)),
      );
    } catch (error) {
      userList.replaceChildren(
        h(
          "p",
          { class: "profile-error" },
          error instanceof Error ? error.message : "Ошибка поиска",
        ),
      );
    }
  };

  void loadUsers("");

  return h(
    "section",
    { class: "view" },
    viewHead("Служебный раздел", "Админ-панель"),
    h(
      "div",
      { class: "admin-layout" },
      h(
        "aside",
        { class: "admin-side" },
        h("article", { class: "card" }, h("h2", null, "Пользователи"), searchForm, userList),
      ),
      h(
        "div",
        { class: "admin-main" },
        notice,
        detail,
        journal,
      ),
    ),
  );
}

function renderUserRow(
  user: AdminUser,
  onSelect: (id: number) => Promise<void>,
): HTMLElement {
  return h(
    "button",
    {
      class: "admin-user",
      type: "button",
      dataset: { userId: String(user.id) },
      onclick: () => void onSelect(user.id),
    },
    avatarEl(user.avatar_url, user.display_name, "sm"),
    h(
      "span",
      { class: "admin-user-copy" },
      h("strong", null, user.display_name),
      h("span", { class: "muted" }, user.email ?? "почта не указана"),
    ),
    h(
      "span",
      { class: "admin-user-badges" },
      user.is_admin ? h("span", { class: "mini-badge admin" }, "admin") : null,
      user.email_verified
        ? null
        : h("span", { class: "mini-badge warn" }, "не подтв."),
    ),
  );
}

function renderDetails(
  details: AdminUserDetails,
  ctx: AppContext,
  refresh: () => Promise<void>,
  notice: HTMLElement,
): HTMLElement {
  const user = details.user;
  const isSelf = user.id === ctx.user.id;

  const action = (label: string, handler: () => Promise<void>, danger = false) =>
    h(
      "button",
      {
        class: `btn btn-small${danger ? " danger-text" : ""}`,
        type: "button",
        onclick: () => void handler(),
      },
      label,
    );

  return h(
    "article",
    { class: "card admin-user-card" },
    h(
      "div",
      { class: "admin-user-head" },
      avatarEl(user.avatar_url, user.display_name, "lg"),
      h(
        "div",
        { class: "admin-user-title" },
        h("h2", null, user.display_name),
        h("p", { class: "muted" }, user.email ?? "почта не указана"),
        h(
          "div",
          { class: "admin-badges" },
          h("span", { class: "sex-badge" }, sexLabel(user.sex)),
          user.is_admin ? h("span", { class: "mini-badge admin" }, "администратор") : null,
          user.email_verified
            ? h("span", { class: "mini-badge ok" }, "почта подтверждена")
            : h("span", { class: "mini-badge warn" }, "почта не подтверждена"),
        ),
      ),
    ),
    h(
      "div",
      { class: "admin-actions" },
      action("Сбросить пароль", async () => {
        const confirmed = await confirmAction({
          title: "Сбросить пароль?",
          message: `Пользователь ${user.display_name} получит письмо со ссылкой для нового пароля.`,
          confirmLabel: "Отправить ссылку",
          danger: false,
        });
        if (!confirmed) return;
        try {
          const result = await api.admin.resetPassword(user.id);
          notice.replaceChildren(result.detail);
          if (result.verification_url) {
            notice.append(
              " ",
              h("a", { href: result.verification_url }, "Открыть ссылку"),
            );
          }
          await refresh();
        } catch (error) {
          notice.textContent = error instanceof Error ? error.message : "Ошибка";
        }
      }),
      action(
        "Завершить все сессии",
        async () => {
          const confirmed = await confirmAction({
            title: "Завершить все сессии?",
            message: `Все устройства ${user.display_name} выйдут из аккаунта.`,
            confirmLabel: "Завершить",
          });
          if (!confirmed) return;
          try {
            const result = await api.admin.logoutAll(user.id);
            notice.textContent = `Завершено сессий: ${result.sessions_terminated}.`;
            await refresh();
          } catch (error) {
            notice.textContent = error instanceof Error ? error.message : "Ошибка";
          }
        },
        true,
      ),
      !isSelf
        ? action(user.is_admin ? "Снять права админа" : "Сделать админом", async () => {
            const confirmed = await confirmAction({
              title: user.is_admin ? "Снять права администратора?" : "Выдать права администратора?",
              message: `Аккаунт: ${user.display_name} (${user.email ?? "без почты"}).`,
              confirmLabel: "Подтвердить",
              danger: user.is_admin,
            });
            if (!confirmed) return;
            try {
              await api.admin.setAdmin(user.id, !user.is_admin);
              notice.textContent = "Права обновлены.";
              await refresh();
            } catch (error) {
              notice.textContent = error instanceof Error ? error.message : "Ошибка";
            }
          })
        : h("span", { class: "muted admin-self-note" }, "Это ваш аккаунт"),
    ),
    h(
      "div",
      { class: "admin-facts" },
      fact("Код друга", user.friend_code),
      fact("Измерений", String(details.measurements_count)),
      fact("Сессий", String(details.sessions.length)),
    ),
    h("h3", null, "Активные сессии"),
    details.sessions.length === 0
      ? h("p", { class: "muted" }, "Нет активных сессий.")
      : h(
          "div",
          { class: "admin-sessions" },
          ...details.sessions.map((session) =>
            h(
              "div",
              { class: "admin-session" },
              h("strong", null, formatDateTime(session.created_at)),
              h("span", { class: "muted" }, `до ${formatDateTime(session.expires_at)}`),
              h("span", null, session.ip ?? "IP неизвестен"),
              h(
                "span",
                { class: "admin-session-agent" },
                session.user_agent ?? "клиент неизвестен",
              ),
            ),
          ),
        ),
  );
}

function fact(label: string, value: string): HTMLElement {
  return h(
    "div",
    { class: "admin-fact" },
    h("span", { class: "muted" }, label),
    h("strong", null, value),
  );
}

function renderJournal(events: LoginEvent[], name: string): HTMLElement {
  return h(
    "article",
    { class: "card admin-log-card" },
    h("h2", null, `Журнал входов · ${name}`),
    events.length === 0
      ? h("p", { class: "muted" }, "Событий пока нет.")
      : h(
          "div",
          { class: "admin-log" },
          h(
            "div",
            { class: "admin-log-row admin-log-head" },
            h("span", null, "Когда"),
            h("span", null, "Итог"),
            h("span", null, "IP"),
            h("span", null, "Метод"),
          ),
          ...events.map((event) =>
            h(
              "div",
              { class: "admin-log-row" },
              h("span", null, formatDateTime(event.created_at)),
              h(
                "span",
                { class: event.success ? "log-ok" : "log-fail" },
                event.success ? "успех" : "отказ",
                event.reason ? ` · ${event.reason}` : "",
              ),
              h("span", null, event.ip ?? "—"),
              h("span", null, event.method),
            ),
          ),
        ),
  );
}
