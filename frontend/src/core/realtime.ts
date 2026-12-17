import type { ChatMessage } from "./types.js";

export interface ChatMessageEvent {
  type: "message";
  conversation_id: number;
  message: Omit<ChatMessage, "mine">;
}

export interface ChatMessageDeletedEvent {
  type: "message_deleted";
  conversation_id: number;
  message_id: number;
  scope: "me" | "all";
}

export interface ChatMessageEditedEvent {
  type: "message_edited";
  conversation_id: number;
  message_id: number;
}

export type ChatEvent =
  | ChatMessageEvent
  | ChatMessageDeletedEvent
  | ChatMessageEditedEvent;

type Handler = (event: ChatEvent) => void;

const handlers = new Set<Handler>();
let socket: WebSocket | null = null;
let reconnectTimer = 0;
let pingTimer = 0;
let attempts = 0;
let started = false;
let disabled = false;
let connected = false;

export function realtimeConnected(): boolean {
  return connected;
}

export function connectRealtime(): void {
  if (started) return;
  started = true;
  disabled = false;
  attempts = 0;
  open();
}

export function disconnectRealtime(): void {
  started = false;
  disabled = false;
  connected = false;
  window.clearTimeout(reconnectTimer);
  window.clearInterval(pingTimer);
  socket?.close();
  socket = null;
}

export function onChatEvent(handler: Handler): () => void {
  handlers.add(handler);
  return () => {
    handlers.delete(handler);
  };
}

function open(): void {
  if (!started || disabled) return;
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  try {
    socket = new WebSocket(`${protocol}://${window.location.host}/api/chats/ws`);
  } catch {
    return;
  }

  socket.addEventListener("open", () => {
    attempts = 0;
    connected = true;
    window.clearInterval(pingTimer);
    pingTimer = window.setInterval(() => {
      if (socket?.readyState === WebSocket.OPEN) socket.send("ping");
    }, 25000);
  });

  socket.addEventListener("message", (event) => {
    try {
      const data = JSON.parse(String(event.data)) as ChatEvent;
      if (data.type === "message" || data.type === "message_deleted") {
        handlers.forEach((handler) => handler(data));
      }
    } catch {
      // Ignore malformed frames.
    }
  });

  socket.addEventListener("close", () => {
    socket = null;
    connected = false;
    window.clearInterval(pingTimer);
    if (!started) return;
    attempts += 1;
    if (attempts > 8) {
      disabled = true;
      return;
    }
    const delay = Math.min(30000, 1000 * 2 ** Math.min(attempts, 5));
    reconnectTimer = window.setTimeout(open, delay);
  });

  socket.addEventListener("error", () => {
    socket?.close();
  });
}
