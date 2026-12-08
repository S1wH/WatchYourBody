import type {
  AuthProviders,
  Friend,
  FriendProgress,
  FriendRequests,
  Measurement,
  User,
} from "./types.js";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function errorMessage(response: Response): Promise<string> {
  let message = `Ошибка ${response.status}`;
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string") message = data.detail;
  } catch {
    // Keep the status-based message.
  }
  return message;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new ApiError(await errorMessage(response), response.status);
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
  upload(file: File): Promise<Measurement> {
    const form = new FormData();
    form.append("file", file);
    return request<Measurement>("/api/measurements/upload", {
      method: "POST",
      body: form,
    });
  },
  remove(id: number): Promise<void> {
    return request<void>(`/api/measurements/${id}`, { method: "DELETE" });
  },

  async me(): Promise<User | null> {
    const response = await fetch("/api/auth/session");
    if (!response.ok) throw new ApiError(await errorMessage(response), response.status);
    const data = (await response.json()) as { user: User | null };
    return data.user;
  },
  providers(): Promise<AuthProviders> {
    return request<AuthProviders>("/api/auth/providers");
  },
  login(email: string, password: string): Promise<User> {
    return request<User>("/api/auth/login", jsonInit({ email, password }));
  },
  register(
    email: string,
    password: string,
    displayName: string,
    inviteCode = "",
  ): Promise<User> {
    return request<User>(
      "/api/auth/register",
      jsonInit({
        email,
        password,
        display_name: displayName,
        invite_code: inviteCode,
      }),
    );
  },
  logout(): Promise<void> {
    return request<void>("/api/auth/logout", { method: "POST" });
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
