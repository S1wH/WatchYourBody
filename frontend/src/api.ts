import type {
  AuthProviders,
  Friend,
  FriendProgress,
  FriendRequests,
  Measurement,
  ProfileUpdateResult,
  RegisterResult,
  User,
} from "./types.js";

export class ApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

const FIELD_LABELS: Record<string, string> = {
  email: "почта",
  password: "пароль",
  display_name: "имя",
  invite_code: "код приглашения",
  query: "поисковый запрос",
};

function defaultMessage(status: number): string {
  switch (status) {
    case 400:
      return "Проверьте введённые данные.";
    case 401:
      return "Нужно войти в приложение.";
    case 403:
      return "Нет доступа к этому действию.";
    case 404:
      return "Запрошенные данные не найдены.";
    case 409:
      return "Такая запись уже существует.";
    case 413:
      return "Файл слишком большой.";
    case 422:
      return "Проверьте правильность заполнения полей.";
    case 429:
      return "Слишком много попыток. Подождите немного.";
    case 500:
      return "На сервере произошла ошибка. Попробуйте позже.";
    case 503:
      return "Сервис временно недоступен. Попробуйте позже.";
    default:
      return `Не удалось выполнить запрос (код ${status}).`;
  }
}

async function parseError(
  response: Response,
): Promise<{ message: string; details?: unknown }> {
  let message = defaultMessage(response.status);
  let details: unknown;
  try {
    const data = (await response.json()) as { detail?: unknown };
    details = data.detail;
    if (typeof data.detail === "string" && data.detail.trim()) {
      message = data.detail;
    } else if (
      data.detail &&
      typeof data.detail === "object" &&
      "message" in data.detail &&
      typeof (data.detail as { message?: unknown }).message === "string"
    ) {
      message = (data.detail as { message: string }).message;
    } else if (Array.isArray(data.detail)) {
      const fields = data.detail
        .map((item) => {
          if (!item || typeof item !== "object" || !("loc" in item)) return "";
          const location = (item as { loc?: unknown }).loc;
          if (!Array.isArray(location) || location.length === 0) return "";
          const field = String(location[location.length - 1]);
          return FIELD_LABELS[field] ?? field;
        })
        .filter(Boolean);
      if (fields.length > 0) message = `Проверьте: ${[...new Set(fields)].join(", ")}.`;
    }
  } catch {
    // Keep the status-based message.
  }
  return { message, details };
}

async function safeFetch(url: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch {
    throw new ApiError(
      "Не удалось связаться с сервером. Проверьте, что приложение запущено, и попробуйте ещё раз.",
      0,
    );
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await safeFetch(url, init);
  if (!response.ok) {
    const { message, details } = await parseError(response);
    throw new ApiError(message, response.status, details);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function jsonInit(body: unknown, method = "POST"): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const api = {
  list(): Promise<Measurement[]> {
    return request<Measurement[]>("/api/measurements");
  },
  upload(file: File, confirmSexChange = false): Promise<Measurement> {
    const form = new FormData();
    form.append("file", file);
    form.append("confirm_sex_change", confirmSexChange ? "true" : "false");
    return request<Measurement>("/api/measurements/upload", {
      method: "POST",
      body: form,
    });
  },
  remove(id: number): Promise<void> {
    return request<void>(`/api/measurements/${id}`, { method: "DELETE" });
  },

  async me(): Promise<User | null> {
    const response = await safeFetch("/api/auth/session");
    if (!response.ok) {
      const { message, details } = await parseError(response);
      throw new ApiError(message, response.status, details);
    }
    const data = (await response.json()) as { user: User | null };
    return data.user;
  },
  providers(): Promise<AuthProviders> {
    return request<AuthProviders>("/api/auth/providers");
  },
  login(email: string, password: string): Promise<User> {
    return request<User>("/api/auth/login", jsonInit({ email, password }));
  },
  verifyEmail(token: string): Promise<{ detail: string }> {
    return request<{ detail: string }>("/api/auth/verify-email", jsonInit({ token }));
  },
  register(
    email: string,
    password: string,
    displayName: string,
    inviteCode = "",
  ): Promise<RegisterResult> {
    return request<RegisterResult>(
      "/api/auth/register",
      jsonInit({
        email,
        password,
        display_name: displayName,
        invite_code: inviteCode,
      }),
    );
  },
  resendVerification(email: string): Promise<RegisterResult> {
    return request<RegisterResult>(
      "/api/auth/resend-verification",
      jsonInit({ email }),
    );
  },
  logout(): Promise<void> {
    return request<void>("/api/auth/logout", { method: "POST" });
  },

  profile: {
    update(payload: {
      email?: string;
      sex?: "male" | "female";
      current_password?: string;
    }): Promise<ProfileUpdateResult> {
      return request<ProfileUpdateResult>("/api/profile", {
        ...jsonInit(payload, "PATCH"),
      });
    },
    uploadAvatar(file: File): Promise<User> {
      const form = new FormData();
      form.append("file", file);
      return request<User>("/api/profile/avatar", { method: "POST", body: form });
    },
  },

  friends: {
    list(): Promise<Friend[]> {
      return request<Friend[]>("/api/friends");
    },
    requests(): Promise<FriendRequests> {
      return request<FriendRequests>("/api/friends/requests");
    },
    send(query: string): Promise<{ status: string; friendship_id: number }> {
      return request("/api/friends/requests", jsonInit({ query }));
    },
    accept(requestId: number): Promise<void> {
      return request<void>(`/api/friends/requests/${requestId}/accept`, {
        method: "POST",
      });
    },
    decline(requestId: number): Promise<void> {
      return request<void>(`/api/friends/requests/${requestId}/decline`, {
        method: "POST",
      });
    },
    remove(friendId: number): Promise<void> {
      return request<void>(`/api/friends/${friendId}`, { method: "DELETE" });
    },
    progress(friendId: number): Promise<FriendProgress> {
      return request<FriendProgress>(`/api/friends/${friendId}/progress`);
    },
  },
};
