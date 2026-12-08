export class ApiError extends Error {
    status;
    constructor(message, status) {
        super(message);
        this.name = "ApiError";
        this.status = status;
    }
}
async function errorMessage(response) {
    let message = `Ошибка ${response.status}`;
    try {
        const data = (await response.json());
        if (typeof data.detail === "string")
            message = data.detail;
    }
    catch {
        // Keep the status-based message.
    }
    return message;
}
async function request(url, init) {
    const response = await fetch(url, init);
    if (!response.ok) {
        throw new ApiError(await errorMessage(response), response.status);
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
    upload(file) {
        const form = new FormData();
        form.append("file", file);
        return request("/api/measurements/upload", {
            method: "POST",
            body: form,
        });
    },
    remove(id) {
        return request(`/api/measurements/${id}`, { method: "DELETE" });
    },
    async me() {
        const response = await fetch("/api/auth/session");
        if (!response.ok)
            throw new ApiError(await errorMessage(response), response.status);
        const data = (await response.json());
        return data.user;
    },
    providers() {
        return request("/api/auth/providers");
    },
    login(email, password) {
        return request("/api/auth/login", jsonInit({ email, password }));
    },
    register(email, password, displayName, inviteCode = "") {
        return request("/api/auth/register", jsonInit({
            email,
            password,
            display_name: displayName,
            invite_code: inviteCode,
        }));
    },
    logout() {
        return request("/api/auth/logout", { method: "POST" });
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
    },
};
//# sourceMappingURL=api.js.map