import { api } from "./api.js";
import type { NotificationSettings } from "./types.js";

export interface PushStatus {
  supported: boolean;
  permission: NotificationPermission | "unsupported";
  subscribed: boolean;
  available: boolean;
  publicKey: string | null;
  reason?: string;
}

function isIOS(): boolean {
  return (
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
  );
}

function isStandalone(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!("serviceWorker" in navigator)) return null;
  try {
    return await navigator.serviceWorker.register("/sw.js");
  } catch {
    return null;
  }
}

function urlBase64ToUint8Array(value: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (value.length % 4)) % 4);
  const base64 = (value + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = window.atob(base64);
  const output = new Uint8Array(new ArrayBuffer(raw.length));
  for (let index = 0; index < raw.length; index += 1) {
    output[index] = raw.charCodeAt(index);
  }
  return output;
}

export async function getPushStatus(
  settings?: NotificationSettings,
): Promise<PushStatus> {
  const config = settings ?? (await api.profile.notifications());
  const publicKey = config.vapid_public_key;
  const available = config.push_available && !!publicKey;
  const supported =
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window;

  if (!supported) {
    return {
      supported: false,
      permission: "unsupported",
      subscribed: false,
      available,
      publicKey,
      reason: "Браузер не поддерживает Web Push.",
    };
  }
  if (isIOS() && !isStandalone()) {
    return {
      supported: false,
      permission: Notification.permission,
      subscribed: false,
      available,
      publicKey,
      reason:
        "На iPhone добавьте сайт на экран «Домой» и откройте его из иконки.",
    };
  }

  const registration = await registerServiceWorker();
  const subscription = registration
    ? await registration.pushManager.getSubscription()
    : null;
  return {
    supported: true,
    permission: Notification.permission,
    subscribed: subscription !== null,
    available,
    publicKey,
  };
}

export async function enablePush(publicKey: string): Promise<string | null> {
  const registration = await registerServiceWorker();
  if (!registration) return "Service worker не зарегистрировался.";
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    return "Разрешение на уведомления не выдано.";
  }
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(publicKey),
  });
  const json = subscription.toJSON();
  await api.profile.subscribePush({
    endpoint: subscription.endpoint,
    keys: json.keys ?? {},
  });
  return null;
}

export async function disablePush(): Promise<void> {
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.getSubscription();
  if (!subscription) return;
  await api.profile.unsubscribePush(subscription.endpoint);
  await subscription.unsubscribe();
}
