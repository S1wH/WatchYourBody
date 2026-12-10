import { api } from "./api.js";
import { avatarEl } from "./components.js";
import { h } from "./dom.js";
import { sexLabel } from "./format.js";
import { icons } from "./icons.js";
import type {
  AppContext,
  AuthProviders,
  Measurement,
  Route,
  Theme,
  User,
} from "./types.js";
import { loadFontScale } from "./settings.js";
import { renderAdmin } from "./views/admin.js";
import { renderAuth } from "./views/auth.js";
import { renderBody } from "./views/body.js";
import { renderCharts } from "./views/charts.js";
import { renderFriends } from "./views/friends.js";
import { renderImport } from "./views/import.js";
import { renderOverview } from "./views/overview.js";
import { renderProfile } from "./views/profile.js";

const ROUTES: Route[] = [
  "overview",
  "charts",
  "body",
  "friends",
  "import",
  "profile",
  "admin",
];

const NAV: { route: Route; label: string; icon: string }[] = [
  { route: "overview", label: "Обзор", icon: icons.overview },
  { route: "charts", label: "Графики", icon: icons.charts },
  { route: "body", label: "Тело", icon: icons.body },
  { route: "friends", label: "Друзья", icon: icons.friends },
  { route: "import", label: "Импорт", icon: icons.import },
];

const state: { measurements: Measurement[]; route: Route } = {
  measurements: [],
  route: "overview",
};

let user: User | null = null;
let providers: AuthProviders = {
  email: true,
  invite_required: false,
};
let pendingResetToken: string | null = null;

function currentRoute(): Route {
  const hash = window.location.hash.replace(/^#\/?/, "");
  return (ROUTES as string[]).includes(hash) ? (hash as Route) : "overview";
}

function toast(message: string, kind: "success" | "error" = "success"): void {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const element = h("div", { class: `toast ${kind}` }, message);
  root.append(element);
  window.setTimeout(() => {
    element.classList.add("out");
    window.setTimeout(() => element.remove(), 240);
  }, 3200);
}

async function reload(): Promise<Measurement[]> {
  state.measurements = await api.list();
  return state.measurements;
}

async function reloadUser(): Promise<User | null> {
  const current = await api.me();
  if (current) {
    user = current;
    renderUserMenu();
  }
  return current;
}

function updateUser(next: User): void {
  user = next;
  renderUserMenu();
}

function updateNav(route: Route | null): void {
  document.querySelectorAll<HTMLAnchorElement>(".nav-link").forEach((link) => {
    const active = link.dataset.route === route;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

function buildNav(): void {
  const nav = document.getElementById("nav");
  if (!nav) return;
  for (const item of NAV) {
    nav.append(
      h(
        "a",
        { class: "nav-link", href: `#/${item.route}`, dataset: { route: item.route } },
        h("span", { class: "nav-icon", html: item.icon }),
        h("span", { class: "nav-label" }, item.label),
      ),
    );
  }
}

function renderUserMenu(): void {
  const slot = document.getElementById("user-slot");
  if (!slot) return;
  if (!user) {
    slot.replaceChildren();
    return;
  }
  slot.replaceChildren(
    h(
      "details",
      { class: "user-menu" },
      h(
        "summary",
        { class: "user-summary" },
        avatarEl(user.avatar_url, user.display_name, "sm"),
        h("span", { class: "user-summary-name" }, user.display_name),
      ),
      h(
        "div",
        { class: "user-popover" },
        h(
          "div",
          { class: "user-popover-head" },
          avatarEl(user.avatar_url, user.display_name, "md"),
          h(
            "div",
            { class: "user-popover-copy" },
            h("strong", null, user.display_name),
            h("span", { class: "muted" }, user.email ?? "Почта не указана"),
            h("span", { class: "user-sex" }, sexLabel(user.sex)),
          ),
        ),
        h(
          "a",
          {
            class: "user-menu-link",
            href: "#/profile",
            onclick: (event: Event) => {
              (event.currentTarget as HTMLElement)
                .closest("details")
                ?.removeAttribute("open");
            },
          },
          h("span", { class: "btn-icon", html: icons.profile }),
          "Профиль",
        ),
        user.is_admin
          ? h(
              "a",
              {
                class: "user-menu-link",
                href: "#/admin",
                onclick: (event: Event) => {
                  (event.currentTarget as HTMLElement)
                    .closest("details")
                    ?.removeAttribute("open");
                },
              },
              h("span", { class: "btn-icon", html: icons.friends }),
              "Админ-панель",
            )
          : null,
        h(
          "div",
          { class: "friend-code-inline" },
          h("span", { class: "muted" }, "Код для друзей"),
          h("strong", null, user.friend_code),
        ),
        h(
          "button",
          {
            class: "btn btn-ghost user-logout",
            type: "button",
            onclick: () => {
              void logout();
            },
          },
          h("span", { class: "btn-icon", html: icons.logout }),
          "Выйти",
        ),
      ),
    ),
  );
}

async function handleAuthenticated(authUser: User): Promise<void> {
  user = authUser;
  pendingResetToken = null;
  document.body.classList.remove("auth-mode");
  await reload();
  if (!window.location.hash) {
    window.history.replaceState(null, "", "#/overview");
  }
  render();
}

async function logout(): Promise<void> {
  try {
    await api.logout();
  } catch {
    // The local session is cleared even if the network request failed.
  }
  user = null;
  pendingResetToken = null;
  state.measurements = [];
  try {
    providers = await api.providers();
  } catch {
    // Keep the previous provider flags.
  }
  window.history.replaceState(null, "", window.location.pathname);
  render();
}

function render(): void {
  const viewRoot = document.getElementById("view");
  if (!viewRoot) return;

  if (!user || pendingResetToken) {
    document.body.classList.add("auth-mode");
    updateNav(null);
    renderUserMenu();
    viewRoot.replaceChildren(
      renderAuth({
        providers,
        onAuthenticated: handleAuthenticated,
        resetToken: pendingResetToken,
        onResetDone: () => {
          pendingResetToken = null;
        },
      }),
    );
    return;
  }

  const currentUser = user;
  document.body.classList.remove("auth-mode");
  state.route = currentRoute();
  updateNav(state.route);
  renderUserMenu();

  const ctx: AppContext = {
    get measurements() {
      return state.measurements;
    },
    user: currentUser,
    reload,
    reloadUser,
    updateUser,
    rerender: render,
    navigate: (route) => {
      window.location.hash = `#/${route}`;
    },
    toast,
  };

  let view: HTMLElement;
  switch (state.route) {
    case "charts":
      view = renderCharts(ctx);
      break;
    case "body":
      view = renderBody(ctx);
      break;
    case "friends":
      view = renderFriends(ctx);
      break;
    case "import":
      view = renderImport(ctx);
      break;
    case "profile":
      view = renderProfile(ctx);
      break;
    case "admin":
      view = renderAdmin(ctx);
      break;
    default:
      view = renderOverview(ctx);
  }
  viewRoot.replaceChildren(view);
  window.scrollTo(0, 0);
}

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

function updateThemeButton(): void {
  const theme = currentTheme();
  const button = document.getElementById("theme-toggle");
  if (button) {
    button.innerHTML = theme === "dark" ? icons.sun : icons.moon;
    button.setAttribute(
      "aria-label",
      theme === "dark" ? "Включить светлую тему" : "Включить тёмную тему",
    );
  }
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (meta) meta.content = theme === "dark" ? "#0c0e09" : "#f3f2ec";
}

function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem("wyb-theme", theme);
  } catch {
    // Private mode can block localStorage; the theme still applies for the session.
  }
  updateThemeButton();
}

async function handleVerificationFragment(): Promise<void> {
  const match = window.location.hash.match(/^#verify=(.+)$/);
  if (!match) return;
  let token = match[1];
  try {
    token = decodeURIComponent(token);
  } catch {
    // Keep the raw value.
  }
  const base = window.location.pathname;
  try {
    await api.verifyEmail(token);
    window.history.replaceState(null, "", `${base}?email_verified=1`);
  } catch {
    window.history.replaceState(null, "", `${base}?auth_error=verification_failed`);
  }
}

function extractResetToken(): string | null {
  const match = window.location.hash.match(/^#reset=(.+)$/);
  if (!match) return null;
  let token = match[1];
  try {
    token = decodeURIComponent(token);
  } catch {
    // Keep the raw value.
  }
  window.history.replaceState(null, "", window.location.pathname);
  return token;
}

async function boot(): Promise<void> {
  loadFontScale();
  pendingResetToken = extractResetToken();
  buildNav();
  updateThemeButton();
  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    applyTheme(currentTheme() === "dark" ? "light" : "dark");
  });

  document.addEventListener("click", (event) => {
    document
      .querySelectorAll<HTMLDetailsElement>("details.user-menu[open]")
      .forEach((details) => {
        if (!details.contains(event.target as Node)) details.open = false;
      });
  });

  const today = document.getElementById("today");
  if (today) {
    today.textContent = new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "long",
    }).format(new Date());
  }

  await handleVerificationFragment();
  window.addEventListener("hashchange", render);

  try {
    user = await api.me();
  } catch (error) {
    toast(
      error instanceof Error ? error.message : "Не удалось проверить сессию",
      "error",
    );
  }

  if (user) {
    if (!window.location.hash) {
      window.history.replaceState(null, "", "#/overview");
    }
    try {
      await reload();
    } catch (error) {
      toast(
        error instanceof Error ? error.message : "Не удалось загрузить данные",
        "error",
      );
    }
  } else {
    try {
      providers = await api.providers();
    } catch {
      // Email login still works if the providers endpoint is unavailable.
    }
  }

  render();
}

void boot();
