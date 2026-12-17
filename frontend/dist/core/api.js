export class ApiError extends Error {
    status;
    details;
    constructor(message, status, details) {
        super(message);
        this.name = "ApiError";
        this.status = status;
        this.details = details;
    }
}
const FIELD_LABELS = {
    email: "почта",
    password: "пароль",
    display_name: "имя",
    invite_code: "код приглашения",
    query: "поисковый запрос",
};
function defaultMessage(status) {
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
async function parseError(response) {
    let message = defaultMessage(response.status);
    let details;
    try {
        const data = (await response.json());
        details = data.detail;
        if (typeof data.detail === "string" && data.detail.trim()) {
            message = data.detail;
        }
        else if (data.detail &&
            typeof data.detail === "object" &&
            "message" in data.detail &&
            typeof data.detail.message === "string") {
            message = data.detail.message;
        }
        else if (Array.isArray(data.detail)) {
            const fields = data.detail
                .map((item) => {
                if (!item || typeof item !== "object" || !("loc" in item))
                    return "";
                const location = item.loc;
                if (!Array.isArray(location) || location.length === 0)
                    return "";
                const field = String(location[location.length - 1]);
                return FIELD_LABELS[field] ?? field;
            })
                .filter(Boolean);
            if (fields.length > 0)
                message = `Проверьте: ${[...new Set(fields)].join(", ")}.`;
        }
    }
    catch {
        // Keep the status-based message.
    }
    return { message, details };
}
async function safeFetch(url, init) {
    try {
        return await fetch(url, init);
    }
    catch {
        throw new ApiError("Не удалось связаться с сервером. Проверьте, что приложение запущено, и попробуйте ещё раз.", 0);
    }
}
async function request(url, init) {
    const response = await safeFetch(url, init);
    if (!response.ok) {
        const { message, details } = await parseError(response);
        throw new ApiError(message, response.status, details);
    }
    if (response.status === 204)
        return undefined;
    return (await response.json());
}
function jsonInit(body, method = "POST") {
    return {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    };
}
export const api = {
    list() {
        return request("/api/measurements");
    },
    upload(file, confirmSexChange = false) {
        const form = new FormData();
        form.append("file", file);
        form.append("confirm_sex_change", confirmSexChange ? "true" : "false");
        return request("/api/measurements/upload", {
            method: "POST",
            body: form,
        });
    },
    job(id) {
        return request(`/api/pdf-jobs/${encodeURIComponent(id)}`);
    },
    remove(id) {
        return request(`/api/measurements/${id}`, { method: "DELETE" });
    },
    async me() {
        const response = await safeFetch("/api/auth/session");
        if (!response.ok) {
            const { message, details } = await parseError(response);
            throw new ApiError(message, response.status, details);
        }
        const data = (await response.json());
        return data.user;
    },
    providers() {
        return request("/api/auth/providers");
    },
    login(email, password) {
        return request("/api/auth/login", jsonInit({ email, password }));
    },
    verifyEmail(token) {
        return request("/api/auth/verify-email", jsonInit({ token }));
    },
    forgotPassword(email) {
        return request("/api/auth/forgot-password", jsonInit({ email }));
    },
    resetPassword(token, newPassword) {
        return request("/api/auth/reset-password", jsonInit({ token, new_password: newPassword }));
    },
    register(email, password, displayName, inviteCode = "") {
        return request("/api/auth/register", jsonInit({
            email,
            password,
            display_name: displayName,
            invite_code: inviteCode,
        }));
    },
    resendVerification(email) {
        return request("/api/auth/resend-verification", jsonInit({ email }));
    },
    logout() {
        return request("/api/auth/logout", { method: "POST" });
    },
    profile: {
        update(payload) {
            return request("/api/profile", {
                ...jsonInit(payload, "PATCH"),
            });
        },
        uploadAvatar(file) {
            const form = new FormData();
            form.append("file", file);
            return request("/api/profile/avatar", { method: "POST", body: form });
        },
        setGoals(payload) {
            return request("/api/profile/goals", {
                ...jsonInit(payload, "PUT"),
            });
        },
        notifications() {
            return request("/api/profile/notifications");
        },
        updateNotifications(payload) {
            return request("/api/profile/notifications", {
                ...jsonInit(payload, "PUT"),
            });
        },
        subscribePush(payload) {
            return request("/api/profile/notifications/subscribe", {
                ...jsonInit(payload),
            });
        },
        unsubscribePush(endpoint) {
            return request("/api/profile/notifications/subscribe", { ...jsonInit({ endpoint }, "DELETE") });
        },
    },
    ai: {
        progressInsight() {
            return request("/api/ai/progress-insight");
        },
        refreshProgressInsight() {
            return request("/api/ai/progress-insight/refresh", {
                method: "POST",
            });
        },
    },
    admin: {
        users(query = "") {
            return request(`/api/admin/users?query=${encodeURIComponent(query)}`);
        },
        user(id) {
            return request(`/api/admin/users/${id}`);
        },
        resetPassword(id) {
            return request(`/api/admin/users/${id}/reset-password`, {
                method: "POST",
            });
        },
        logoutAll(id) {
            return request(`/api/admin/users/${id}/logout-all`, { method: "POST" });
        },
        setAdmin(id, isAdmin) {
            return request(`/api/admin/users/${id}/admin`, {
                ...jsonInit({ is_admin: isAdmin }, "PATCH"),
            });
        },
        logins(userId) {
            const suffix = userId === undefined ? "" : `?user_id=${userId}`;
            return request(`/api/admin/logins${suffix}`);
        },
    },
    chats: {
        conversations() {
            return request("/api/chats/conversations");
        },
        create(friendId) {
            return request("/api/chats/conversations", jsonInit({ friend_id: friendId }));
        },
        messages(conversationId, beforeId) {
            const query = beforeId ? `?before_id=${beforeId}` : "";
            return request(`/api/chats/conversations/${conversationId}/messages${query}`);
        },
        send(conversationId, text) {
            return request(`/api/chats/conversations/${conversationId}/messages`, jsonInit({ text }));
        },
        edit(messageId, text) {
            return request(`/api/chats/messages/${messageId}`, {
                ...jsonInit({ text }, "PATCH"),
            });
        },
        markRead(conversationId) {
            return request(`/api/chats/conversations/${conversationId}/read`, { method: "POST" });
        },
        sendMedia(conversationId, file, text = "", kind = "", viewOnce = false, durationMs) {
            const form = new FormData();
            form.append("file", file);
            if (text)
                form.append("text", text);
            if (kind)
                form.append("kind", kind);
            if (viewOnce)
                form.append("view_once", "true");
            if (durationMs !== undefined) {
                form.append("duration_ms", String(Math.round(durationMs)));
            }
            return request(`/api/chats/conversations/${conversationId}/media`, { method: "POST", body: form });
        },
        removeMessage(messageId, scope) {
            return request(`/api/chats/messages/${messageId}?scope=${scope}`, { method: "DELETE" });
        },
        consumeViewOnce(attachmentId) {
            return request(`/api/chats/media/${attachmentId}/consume`, {
                method: "POST",
            });
        },
    },
    friends: {
        list() {
            return request("/api/friends");
        },
        requests() {
            return request("/api/friends/requests");
        },
        send(query) {
            return request("/api/friends/requests", jsonInit({ query }));
        },
        accept(requestId) {
            return request(`/api/friends/requests/${requestId}/accept`, {
                method: "POST",
            });
        },
        decline(requestId) {
            return request(`/api/friends/requests/${requestId}/decline`, {
                method: "POST",
            });
        },
        remove(friendId) {
            return request(`/api/friends/${friendId}`, { method: "DELETE" });
        },
        progress(friendId) {
            return request(`/api/friends/${friendId}/progress`);
        },
        setPartner(friendId) {
            return request("/api/friends/partner", {
                ...jsonInit({ friend_id: friendId }, "PUT"),
            });
        },
    },
};
//# sourceMappingURL=api.js.map