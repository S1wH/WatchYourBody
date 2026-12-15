import { api } from "../core/api.js";
import { avatarEl, viewHead } from "../ui/components.js";
import { h } from "../core/dom.js";
import { EMOJI_GROUPS } from "../ui/emoji.js";
import { formatDate, formatMetric, sexLabel } from "../core/format.js";
import { icons } from "../ui/icons.js";
import { onChatEvent } from "../core/realtime.js";
let selectedChatId = null;
const timeFormatter = new Intl.DateTimeFormat("ru-RU", {
    hour: "2-digit",
    minute: "2-digit",
});
const dayFormatter = new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
});
const shortDayFormatter = new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
});
function formatTime(iso) {
    return timeFormatter.format(new Date(iso));
}
function formatClock(value) {
    const seconds = Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
    return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}
function dayKey(iso) {
    return new Date(iso).toDateString();
}
function dayLabel(iso) {
    const date = new Date(iso);
    const today = new Date();
    const yesterday = new Date();
    yesterday.setDate(today.getDate() - 1);
    if (date.toDateString() === today.toDateString())
        return "Сегодня";
    if (date.toDateString() === yesterday.toDateString())
        return "Вчера";
    return dayFormatter.format(date);
}
function listTime(iso) {
    if (!iso)
        return "";
    const date = new Date(iso);
    const today = new Date();
    if (date.toDateString() === today.toDateString())
        return formatTime(iso);
    return shortDayFormatter.format(date).replace(/\.$/, "");
}
export function renderChats(ctx) {
    let conversations = [];
    let messages = [];
    let hasMore = false;
    let peer = null;
    let listTimer = 0;
    let messageTimer = 0;
    let sending = false;
    const mediaElements = new Set();
    let activeMediaStop = null;
    function registerMedia(element) {
        mediaElements.add(element);
    }
    function stopAllMedia() {
        for (const element of mediaElements)
            element.pause();
        activeMediaStop = null;
    }
    function activateMedia(stop) {
        if (activeMediaStop && activeMediaStop !== stop)
            activeMediaStop();
        activeMediaStop = stop;
    }
    const listBox = h("div", { class: "chat-conversations" });
    const chatHead = h("header", { class: "chat-head" });
    const messagesBox = h("div", { class: "chat-messages" });
    const composer = h("div", { class: "chat-composer" });
    const emptyChat = h("div", { class: "chat-empty" }, h("div", { class: "empty-icon", html: icons.chat }), h("h2", null, "Выберите чат"), h("p", { class: "muted" }, "Здесь появятся ваши разговоры с друзьями. Начать новый можно кнопкой сверху."));
    const windowPanel = h("section", { class: "chat-window card" }, chatHead, messagesBox, composer, emptyChat);
    const listPanel = h("aside", { class: "chat-list-panel card" }, listBox);
    const layout = h("div", { class: "chat-layout" }, listPanel, windowPanel);
    const root = h("section", { class: "view chat-view" }, viewHead("", "Чаты", h("button", {
        class: "btn btn-primary",
        type: "button",
        onclick: () => void openNewChatDialog(),
    }, h("span", { class: "btn-icon", html: icons.plus }), "Новый чат")), layout);
    const textarea = h("textarea", {
        rows: 1,
        maxlength: 4000,
        placeholder: "Сообщение…",
        "aria-label": "Сообщение",
    });
    const sendButton = h("button", {
        class: "icon-btn chat-send",
        type: "button",
        "aria-label": "Отправить",
        html: icons.send,
        onclick: () => void sendText(),
    });
    const attachInput = h("input", {
        type: "file",
        accept: "image/*,video/*",
        class: "sr-only",
    });
    const attachButton = h("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Прикрепить фото или видео",
        html: icons.attach,
        onclick: () => attachInput.click(),
    });
    const viewOnceInput = h("input", {
        type: "file",
        accept: "image/*",
        class: "sr-only",
    });
    const viewOnceButton = h("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Отправить одноразовое фото",
        title: "Одноразовое фото",
        html: icons.viewOnce,
        onclick: () => viewOnceInput.click(),
    });
    const emojiButton = h("button", {
        class: "icon-btn",
        type: "button",
        "aria-label": "Эмодзи",
        html: icons.emoji,
        onclick: () => {
            picker.hidden = !picker.hidden;
        },
    });
    const picker = h("div", { class: "emoji-picker", hidden: true });
    for (const group of EMOJI_GROUPS) {
        picker.append(h("h4", null, group.label), h("div", { class: "emoji-grid" }, ...group.emojis.map((emoji) => h("button", {
            class: "emoji",
            type: "button",
            onclick: () => insertEmoji(emoji),
        }, emoji))));
    }
    const recordButton = h("button", {
        class: "icon-btn record-button",
        type: "button",
        "aria-label": "Удерживайте для записи. Нажмите, чтобы переключить режим.",
        html: icons.mic,
        onpointerdown: (event) => beginHold(event),
        onpointermove: (event) => moveHold(event),
        onpointerup: (event) => endHold(event),
        onpointercancel: () => abortHold(),
        oncontextmenu: (event) => event.preventDefault(),
        onselectstart: (event) => event.preventDefault(),
        ondragstart: (event) => event.preventDefault(),
    });
    const recordTimerLabel = h("span", { class: "record-timer" }, "00:00");
    const recordHint = h("span", { class: "record-hint" }, "Отпустите, чтобы отправить");
    const recordPreview = h("video", {
        class: "record-preview",
        autoplay: true,
        muted: true,
        playsInline: true,
        hidden: true,
    });
    const recordMic = h("div", {
        class: "record-mic",
        html: icons.mic,
        hidden: true,
    });
    const recordStage = h("div", { class: "record-stage" }, recordPreview, recordMic, h("div", { class: "record-stage-overlay" }, h("span", { class: "record-dot" }), recordTimerLabel));
    const recordSendButton = h("button", {
        class: "btn btn-small btn-primary record-send",
        type: "button",
        hidden: true,
        onclick: () => {
            if (recordingLocked)
                stopRecording();
        },
    }, "Отправить");
    const recordPanel = h("div", { class: "chat-recording", hidden: true }, recordStage, h("div", { class: "record-controls" }, recordHint, recordSendButton, h("button", {
        class: "btn btn-small",
        type: "button",
        onclick: () => cancelRecording(),
    }, "Отмена")));
    const composerRow = h("div", { class: "chat-composer-row" }, emojiButton, attachButton, viewOnceButton, recordButton, attachInput, viewOnceInput, textarea, sendButton);
    composer.append(picker, recordPanel, composerRow);
    function insertEmoji(emoji) {
        const start = textarea.selectionStart ?? textarea.value.length;
        const end = textarea.selectionEnd ?? start;
        textarea.value =
            textarea.value.slice(0, start) + emoji + textarea.value.slice(end);
        const position = start + emoji.length;
        textarea.focus();
        textarea.setSelectionRange(position, position);
        autoGrow();
    }
    function autoGrow() {
        const max = 140;
        textarea.style.height = "auto";
        const next = Math.min(textarea.scrollHeight, max);
        textarea.style.height = `${next}px`;
        textarea.style.overflowY = textarea.scrollHeight > max ? "auto" : "hidden";
    }
    let recorder = null;
    let recordingStream = null;
    let recordingChunks = [];
    let recordingKind = null;
    let recordingStartedAt = 0;
    let recordingTimer = 0;
    let discardRecording = false;
    let recordMode = "audio";
    let holdTimer = 0;
    let holdStart = null;
    let holdReleased = false;
    let cancelIntent = false;
    let recordingLocked = false;
    let pendingLock = false;
    function syncRecordButton() {
        recordButton.innerHTML =
            recordMode === "audio" ? icons.mic : icons.videoNote;
        recordButton.classList.toggle("video-note-mode", recordMode === "video_note");
        recordButton.setAttribute("aria-label", recordMode === "audio"
            ? "Удерживайте для голосового. Нажмите, чтобы переключить на кружок."
            : "Удерживайте для кружка. Нажмите, чтобы переключить на голосовое.");
    }
    syncRecordButton();
    function beginHold(event) {
        if (recorder ||
            holdTimer ||
            (event.pointerType === "mouse" && event.button !== 0)) {
            return;
        }
        event.preventDefault();
        window.getSelection()?.removeAllRanges();
        holdStart = { x: event.clientX, y: event.clientY };
        holdReleased = false;
        cancelIntent = false;
        recordingLocked = false;
        pendingLock = false;
        try {
            recordButton.setPointerCapture(event.pointerId);
        }
        catch {
            // Pointer capture is best-effort.
        }
        holdTimer = window.setTimeout(() => {
            holdTimer = 0;
            if (!holdReleased)
                void startRecording(recordMode);
        }, 220);
    }
    function moveHold(event) {
        if (!holdStart)
            return;
        const dx = event.clientX - holdStart.x;
        const dy = event.clientY - holdStart.y;
        if (!recorder) {
            if (dy < -70 && Math.abs(dx) < 80)
                pendingLock = true;
            return;
        }
        if (!recordingLocked && (pendingLock || (dy < -70 && Math.abs(dx) < 80))) {
            lockRecording();
            return;
        }
        if (recordingLocked)
            return;
        const distance = Math.hypot(dx, dy);
        cancelIntent = distance > 90;
        recordHint.textContent = cancelIntent
            ? "Отпустите, чтобы отменить"
            : "Отпустите: отправить, вверх: закрепить";
        recordPanel.classList.toggle("will-cancel", cancelIntent);
    }
    function lockRecording() {
        if (recordingLocked)
            return;
        recordingLocked = true;
        cancelIntent = false;
        recordPanel.classList.remove("will-cancel");
        recordPanel.classList.add("locked");
        recordHint.textContent = "Запись закреплена";
        recordSendButton.hidden = false;
        navigator.vibrate?.(20);
    }
    function endHold(event) {
        holdReleased = true;
        holdStart = null;
        if (holdTimer) {
            window.clearTimeout(holdTimer);
            holdTimer = 0;
            recordMode = recordMode === "audio" ? "video_note" : "audio";
            syncRecordButton();
            return;
        }
        if (!recorder)
            return;
        if (recordingLocked) {
            // Hands-free: keep recording until «Отправить» or «Отмена».
        }
        else if (cancelIntent) {
            cancelRecording();
        }
        else {
            stopRecording();
        }
        if (recordButton.hasPointerCapture(event.pointerId)) {
            recordButton.releasePointerCapture(event.pointerId);
        }
    }
    function abortHold() {
        holdReleased = true;
        holdStart = null;
        if (holdTimer) {
            window.clearTimeout(holdTimer);
            holdTimer = 0;
        }
        if (recorder && !recordingLocked)
            cancelRecording();
    }
    function supportedMime(kind) {
        const candidates = kind === "audio"
            ? [
                "audio/webm;codecs=opus",
                "audio/webm",
                "audio/ogg;codecs=opus",
                "audio/mp4",
            ]
            : [
                "video/webm;codecs=vp9,opus",
                "video/webm;codecs=vp8,opus",
                "video/webm",
                "video/mp4",
            ];
        return candidates.find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
    }
    async function startRecording(kind) {
        if (recorder || selectedChatId === null)
            return;
        picker.hidden = true;
        if (!navigator.mediaDevices?.getUserMedia ||
            typeof MediaRecorder === "undefined") {
            ctx.toast("Браузер не поддерживает запись аудио/видео", "error");
            return;
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia(kind === "audio"
                ? { audio: true }
                : {
                    audio: true,
                    video: {
                        facingMode: "user",
                        width: { ideal: 480 },
                        height: { ideal: 480 },
                    },
                });
            if (holdReleased) {
                stream.getTracks().forEach((track) => track.stop());
                return;
            }
            const mimeType = supportedMime(kind);
            const mediaRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
            recorder = mediaRecorder;
            recordingStream = stream;
            recordingChunks = [];
            recordingKind = kind;
            discardRecording = false;
            recordingStartedAt = Date.now();
            recordTimerLabel.textContent = "00:00";
            recordHint.textContent = "Отпустите: отправить, вверх: закрепить";
            recordingLocked = false;
            recordSendButton.hidden = true;
            recordPanel.classList.remove("locked", "will-cancel");
            recordPanel.classList.toggle("video-note", kind === "video_note");
            recordPreview.hidden = kind !== "video_note";
            recordMic.hidden = kind === "video_note";
            recordPreview.srcObject = kind === "video_note" ? stream : null;
            recordPanel.hidden = false;
            if (pendingLock && !holdReleased)
                lockRecording();
            mediaRecorder.addEventListener("dataavailable", (event) => {
                if (event.data.size > 0)
                    recordingChunks.push(event.data);
            });
            mediaRecorder.addEventListener("stop", () => {
                void finishRecording();
            });
            mediaRecorder.start(250);
            recordingTimer = window.setInterval(() => {
                if (!root.isConnected) {
                    cancelRecording();
                    return;
                }
                const seconds = Math.floor((Date.now() - recordingStartedAt) / 1000);
                recordTimerLabel.textContent = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
            }, 250);
        }
        catch (error) {
            const name = error instanceof DOMException ? error.name : "";
            const message = !window.isSecureContext
                ? "Запись работает только по HTTPS или на localhost."
                : name === "NotAllowedError"
                    ? "Браузер запретил доступ к камере или микрофону. Разрешите его в настройках сайта."
                    : name === "NotFoundError"
                        ? "Камера или микрофон не найдены."
                        : name === "NotReadableError"
                            ? "Камера или микрофон заняты другим приложением."
                            : "Не удалось начать запись. Проверьте разрешения браузера.";
            ctx.toast(message, "error");
        }
    }
    function stopRecording() {
        recorder?.stop();
    }
    function cancelRecording() {
        discardRecording = true;
        recorder?.stop();
    }
    async function finishRecording() {
        const kind = recordingKind;
        const mime = recorder?.mimeType || (kind === "audio" ? "audio/webm" : "video/webm");
        const chunks = recordingChunks;
        const discard = discardRecording;
        const durationMs = recordingStartedAt
            ? Date.now() - recordingStartedAt
            : undefined;
        window.clearInterval(recordingTimer);
        recordingStream?.getTracks().forEach((track) => track.stop());
        recordPreview.srcObject = null;
        recordPreview.hidden = true;
        recordMic.hidden = true;
        recorder = null;
        recordingStream = null;
        recordingChunks = [];
        recordingKind = null;
        discardRecording = false;
        recordingLocked = false;
        pendingLock = false;
        recordSendButton.hidden = true;
        recordPanel.hidden = true;
        recordPanel.classList.remove("video-note", "will-cancel", "locked");
        if (discard || chunks.length === 0 || !kind)
            return;
        const blob = new Blob(chunks, { type: mime });
        const extension = mime.includes("ogg")
            ? "ogg"
            : mime.includes("mp4")
                ? kind === "audio"
                    ? "m4a"
                    : "mp4"
                : mime.includes("wav")
                    ? "wav"
                    : mime.includes("mpeg")
                        ? "mp3"
                        : "webm";
        const file = new File([blob], `${kind === "audio" ? "voice" : "video-note"}.${extension}`, { type: mime });
        await sendMedia(file, kind === "video_note" ? "video_note" : "", false, durationMs);
    }
    textarea.addEventListener("input", autoGrow);
    textarea.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            void sendText();
        }
    });
    attachInput.addEventListener("change", () => {
        const file = attachInput.files?.[0];
        attachInput.value = "";
        if (file)
            void sendMedia(file);
    });
    viewOnceInput.addEventListener("change", () => {
        const file = viewOnceInput.files?.[0];
        viewOnceInput.value = "";
        if (file)
            void sendMedia(file, "", true);
    });
    const closePicker = (event) => {
        if (!root.isConnected) {
            document.removeEventListener("click", closePicker);
            return;
        }
        if (!picker.hidden &&
            !picker.contains(event.target) &&
            !emojiButton.contains(event.target)) {
            picker.hidden = true;
        }
    };
    document.addEventListener("click", closePicker);
    function nearBottom() {
        return (messagesBox.scrollHeight - messagesBox.scrollTop - messagesBox.clientHeight <
            120);
    }
    function scrollToBottom() {
        messagesBox.scrollTop = messagesBox.scrollHeight;
    }
    function messageBubble(message) {
        return h("div", {
            class: `chat-message ${message.mine ? "mine" : "theirs"}`,
            dataset: { messageId: String(message.id) },
        }, !message.mine ? h("span", { class: "chat-sender" }, message.sender_name) : null, message.attachment ? attachmentNode(message) : null, message.text ? h("p", { class: "chat-text" }, message.text) : null, h("span", { class: "chat-meta" }, h("span", { class: "chat-time" }, formatTime(message.created_at)), h("button", {
            class: "chat-message-menu",
            type: "button",
            "aria-label": "Действия с сообщением",
            html: icons.more,
            onclick: () => openMessageActions(message),
        })));
    }
    function videoNoteNode(attachment) {
        const video = h("video", {
            class: "chat-video-note",
            src: attachment.url,
            playsInline: true,
            preload: "metadata",
        });
        registerMedia(video);
        const ring = h("span", {
            class: "chat-note-ring",
            html: '<svg viewBox="0 0 100 100" aria-hidden="true"><circle class="chat-note-ring-track" cx="50" cy="50" r="47"/><circle class="chat-note-ring-progress" cx="50" cy="50" r="47"/></svg>',
        });
        const progress = ring.querySelector(".chat-note-ring-progress");
        const circumference = 2 * Math.PI * 47;
        progress.style.strokeDasharray = String(circumference);
        progress.style.strokeDashoffset = String(circumference);
        const knownDuration = (attachment.duration_ms ?? 0) / 1000;
        const mediaDuration = () => Number.isFinite(video.duration) ? video.duration : knownDuration;
        const currentLabel = h("span", { class: "chat-note-time" }, "00:00");
        const totalLabel = h("span", { class: "chat-note-time" }, formatClock(knownDuration));
        const playBadge = h("span", { class: "chat-note-play", html: icons.play });
        const muteButton = h("button", {
            class: "chat-note-mute",
            type: "button",
            "aria-label": "Выключить звук",
            html: icons.volume,
        });
        const stage = h("div", { class: "chat-video-note-stage" }, video, playBadge, h("div", { class: "chat-note-overlay" }, currentLabel, totalLabel), muteButton);
        const paint = () => {
            const duration = mediaDuration();
            const ratio = duration > 0 ? Math.min(1, video.currentTime / duration) : 0;
            progress.style.strokeDashoffset = String(circumference * (1 - ratio));
            currentLabel.textContent = formatClock(video.currentTime);
        };
        stage.addEventListener("click", (event) => {
            if (event.target.closest(".chat-note-mute"))
                return;
            if (video.paused) {
                void video.play().catch(() => undefined);
            }
            else {
                video.pause();
            }
        });
        muteButton.addEventListener("click", (event) => {
            event.stopPropagation();
            video.muted = !video.muted;
            muteButton.innerHTML = video.muted ? icons.volumeOff : icons.volume;
            muteButton.setAttribute("aria-label", video.muted ? "Включить звук" : "Выключить звук");
        });
        const stop = () => video.pause();
        video.addEventListener("loadedmetadata", () => {
            totalLabel.textContent = formatClock(mediaDuration());
            paint();
        });
        video.addEventListener("timeupdate", paint);
        video.addEventListener("play", () => {
            activateMedia(stop);
            playBadge.hidden = true;
        });
        video.addEventListener("pause", () => {
            if (activeMediaStop === stop)
                activeMediaStop = null;
            playBadge.hidden = false;
            paint();
        });
        video.addEventListener("ended", () => {
            video.currentTime = 0;
            paint();
        });
        video.addEventListener("error", () => ctx.toast("Не удалось воспроизвести кружок: формат не поддерживается браузером.", "error"));
        return h("div", { class: "chat-video-note-wrap" }, ring, stage);
    }
    function audioNode(attachment) {
        const audio = h("audio", {
            src: attachment.url,
            preload: "metadata",
        });
        registerMedia(audio);
        const phase = (attachment.id % 11) * 0.7;
        const bars = Array.from({ length: 44 }, (_, index) => {
            const wave = Math.sin((index + phase) * 0.55) * 0.5 +
                Math.sin((index + phase) * 1.7) * 0.3 +
                Math.sin((index + phase) * 0.13) * 0.2;
            const height = Math.round(8 + Math.abs(wave) * 20);
            return h("span", {
                class: "chat-audio-bar",
                style: `height:${height}px`,
            });
        });
        const knownDuration = (attachment.duration_ms ?? 0) / 1000;
        const mediaDuration = () => Number.isFinite(audio.duration) ? audio.duration : knownDuration;
        const playButton = h("button", {
            class: "chat-audio-play",
            type: "button",
            "aria-label": "Воспроизвести",
            html: icons.play,
        });
        const currentLabel = h("span", { class: "chat-audio-time" }, "00:00");
        const totalLabel = h("span", { class: "chat-audio-total" }, formatClock(knownDuration));
        const wave = h("div", { class: "chat-audio-wave" }, ...bars);
        const paint = () => {
            const duration = mediaDuration();
            const ratio = duration > 0 ? Math.min(1, audio.currentTime / duration) : 0;
            const played = Math.round(ratio * bars.length);
            bars.forEach((bar, index) => bar.classList.toggle("played", index < played));
            currentLabel.textContent = formatClock(audio.currentTime);
        };
        const sync = () => {
            playButton.innerHTML = audio.paused ? icons.play : icons.pause;
            playButton.setAttribute("aria-label", audio.paused ? "Воспроизвести" : "Пауза");
        };
        const stop = () => audio.pause();
        playButton.addEventListener("click", () => {
            if (audio.paused) {
                void audio.play().catch(() => undefined);
            }
            else {
                audio.pause();
            }
        });
        wave.addEventListener("click", (event) => {
            const duration = mediaDuration();
            if (!duration)
                return;
            const rect = wave.getBoundingClientRect();
            const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
            audio.currentTime = ratio * duration;
            paint();
        });
        audio.addEventListener("loadedmetadata", () => {
            totalLabel.textContent = formatClock(mediaDuration());
            paint();
        });
        audio.addEventListener("timeupdate", paint);
        audio.addEventListener("play", () => {
            activateMedia(stop);
            sync();
        });
        audio.addEventListener("pause", () => {
            if (activeMediaStop === stop)
                activeMediaStop = null;
            sync();
        });
        audio.addEventListener("ended", () => {
            audio.currentTime = 0;
            paint();
            sync();
        });
        audio.addEventListener("error", () => ctx.toast("Не удалось воспроизвести голосовое сообщение.", "error"));
        return h("div", { class: "chat-audio" }, playButton, h("div", { class: "chat-audio-main" }, wave, h("div", { class: "chat-audio-meta" }, currentLabel, totalLabel)), audio);
    }
    function attachmentNode(message) {
        const attachment = message.attachment;
        if (!attachment)
            return null;
        if (attachment.kind === "image") {
            if (attachment.view_once) {
                return h("button", {
                    class: "chat-view-once",
                    type: "button",
                    "aria-label": "Открыть одноразовое фото",
                    onclick: () => openViewOnce(attachment, message.mine),
                }, h("span", { class: "chat-view-once-blur" }), h("span", { class: "chat-view-once-label" }, h("span", { class: "btn-icon", html: icons.viewOnce }), "Открыть один раз"));
            }
            return h("a", {
                class: "chat-media-link",
                href: attachment.url,
                target: "_blank",
                rel: "noopener noreferrer",
            }, h("img", {
                class: "chat-photo",
                src: attachment.url,
                alt: "Фото",
                loading: "lazy",
                width: attachment.width ?? undefined,
                height: attachment.height ?? undefined,
            }));
        }
        if (attachment.kind === "video") {
            return h("video", {
                class: "chat-video",
                src: attachment.url,
                controls: true,
                preload: "metadata",
                playsInline: true,
                onerror: () => ctx.toast("Не удалось воспроизвести видео: формат не поддерживается браузером.", "error"),
            });
        }
        if (attachment.kind === "audio") {
            return audioNode(attachment);
        }
        if (attachment.kind === "video_note") {
            return videoNoteNode(attachment);
        }
        return null;
    }
    function openMessageActions(message) {
        const dialog = h("dialog", { class: "chat-dialog message-actions" });
        const close = () => dialog.close();
        const action = (label, scope, danger = false) => h("button", {
            class: `btn${danger ? " btn-danger" : ""}`,
            type: "button",
            onclick: () => {
                close();
                void deleteMessage(message, scope);
            },
        }, label);
        dialog.append(h("div", { class: "chat-dialog-body" }, h("div", { class: "chat-dialog-head" }, h("h2", null, "Сообщение"), h("button", {
            class: "icon-btn",
            type: "button",
            "aria-label": "Закрыть",
            html: icons.close,
            onclick: close,
        })), action("Удалить у себя", "me"), message.mine ? action("Удалить у всех", "all", true) : null, h("button", { class: "btn btn-ghost", type: "button", onclick: close }, "Отмена")));
        dialog.addEventListener("close", () => dialog.remove(), { once: true });
        document.body.append(dialog);
        dialog.showModal();
    }
    async function deleteMessage(message, scope) {
        try {
            await api.chats.removeMessage(message.id, scope);
            messages = messages.filter((item) => item.id !== message.id);
            renderAllMessages(false, true);
            await refreshConversations(true);
        }
        catch (error) {
            ctx.toast(error instanceof Error ? error.message : "Не удалось удалить сообщение", "error");
        }
    }
    function openViewOnce(attachment, mine) {
        const dialog = h("dialog", { class: "view-once-dialog" });
        const image = h("img", {
            class: "view-once-image",
            src: attachment.url,
            alt: "Одноразовое фото",
        });
        dialog.append(h("div", { class: "view-once-body" }, h("button", {
            class: "view-once-close",
            type: "button",
            "aria-label": "Закрыть",
            html: icons.close,
            onclick: () => dialog.close(),
        }), image, h("p", { class: "view-once-hint" }, mine
            ? "Это ваше одноразовое фото"
            : "Закроете окно — фото исчезнет у всех")));
        image.addEventListener("error", () => {
            ctx.toast("Фото уже просмотрено или недоступно", "error");
            dialog.close();
        });
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog)
                dialog.close();
        });
        dialog.addEventListener("close", () => {
            dialog.remove();
            if (mine)
                return;
            void api.chats
                .consumeViewOnce(attachment.id)
                .catch(() => ctx.toast("Не удалось завершить просмотр фото", "error"))
                .finally(() => {
                messages = messages.filter((item) => item.attachment?.id !== attachment.id);
                renderAllMessages(false, true);
                void refreshConversations(true);
            });
        }, { once: true });
        document.body.append(dialog);
        dialog.showModal();
    }
    function messageNodes(message, previous) {
        const nodes = [];
        if (!previous || dayKey(previous.created_at) !== dayKey(message.created_at)) {
            nodes.push(h("div", { class: "chat-day" }, dayLabel(message.created_at)));
        }
        nodes.push(messageBubble(message));
        return nodes;
    }
    function renderAllMessages(forceScroll = false, keepScroll = false) {
        const oldHeight = messagesBox.scrollHeight;
        const oldTop = messagesBox.scrollTop;
        const wasNearBottom = nearBottom();
        messagesBox.replaceChildren();
        messages.forEach((message, index) => {
            messagesBox.append(...messageNodes(message, messages[index - 1]));
        });
        if (hasMore) {
            messagesBox.prepend(h("button", {
                class: "btn btn-small chat-load-more",
                type: "button",
                onclick: () => void loadOlder(),
            }, "Показать более ранние"));
        }
        if (keepScroll) {
            messagesBox.scrollTop = messagesBox.scrollHeight - oldHeight + oldTop;
        }
        else if (forceScroll || wasNearBottom) {
            scrollToBottom();
        }
    }
    function appendMessages(incoming, forceScroll = false) {
        const known = new Set(messages.map((message) => message.id));
        const fresh = incoming.filter((message) => !known.has(message.id));
        if (fresh.length === 0)
            return 0;
        const stick = forceScroll || nearBottom();
        for (const message of fresh) {
            const previous = messages[messages.length - 1];
            messagesBox.append(...messageNodes(message, previous));
            messages.push(message);
        }
        if (stick)
            scrollToBottom();
        return fresh.length;
    }
    function previewOf(message) {
        const text = (message.text ?? "").trim();
        if (text)
            return text.slice(0, 80);
        if (message.attachment?.kind === "image")
            return "Фото";
        if (message.attachment?.kind === "video")
            return "Видео";
        return "";
    }
    function touchConversation(message, incoming = false) {
        const index = conversations.findIndex((conversation) => conversation.id === message.conversation_id);
        const preview = previewOf(message);
        if (index >= 0) {
            const [conversation] = conversations.splice(index, 1);
            conversation.last_message = preview;
            conversation.last_message_at = message.created_at;
            if (incoming)
                conversation.unread += 1;
            conversations.unshift(conversation);
        }
        else if (peer) {
            conversations.unshift({
                id: message.conversation_id,
                peer,
                last_message: preview,
                last_message_at: message.created_at,
                unread: incoming ? 1 : 0,
            });
        }
        renderList();
    }
    async function loadOlder() {
        if (selectedChatId === null || !hasMore || messages.length === 0)
            return;
        try {
            const page = await api.chats.messages(selectedChatId, messages[0].id);
            const older = page.messages.filter((message) => !messages.some((existing) => existing.id === message.id));
            messages = [...older, ...messages];
            hasMore = page.has_more;
            renderAllMessages(false, true);
        }
        catch (error) {
            ctx.toast(error instanceof Error ? error.message : "Ошибка", "error");
        }
    }
    function renderHead() {
        if (!peer) {
            chatHead.replaceChildren();
            chatHead.hidden = true;
            return;
        }
        chatHead.hidden = false;
        chatHead.replaceChildren(h("button", {
            class: "icon-btn chat-back",
            type: "button",
            "aria-label": "Назад к чатам",
            html: icons.back,
            onclick: closeChat,
        }), h("button", {
            class: "chat-peer-avatar",
            type: "button",
            "aria-label": `Открыть профиль ${peer.display_name}`,
            onclick: () => void openPeerProfile(),
        }, avatarEl(peer.avatar_url, peer.display_name, "md")), h("div", { class: "chat-peer" }, h("strong", null, peer.display_name)));
    }
    function metricTile(label, value, hint) {
        return h("div", { class: "friend-metric" }, h("span", { class: "muted" }, label), h("strong", null, value), hint ? h("span", { class: "muted" }, hint) : null);
    }
    async function openPeerProfile() {
        const target = peer;
        if (!target)
            return;
        const dialog = h("dialog", { class: "chat-dialog peer-profile-dialog" });
        const content = h("div", { class: "chat-dialog-body" }, h("p", { class: "muted" }, "Загружаем профиль…"));
        const close = () => dialog.close();
        dialog.append(content);
        document.body.append(dialog);
        dialog.addEventListener("close", () => dialog.remove(), { once: true });
        dialog.showModal();
        try {
            const progress = await api.friends.progress(target.id);
            content.replaceChildren(renderPeerProfile(progress, close));
        }
        catch (error) {
            content.replaceChildren(h("div", { class: "chat-dialog-head" }, h("h2", null, "Профиль"), h("button", {
                class: "icon-btn",
                type: "button",
                "aria-label": "Закрыть",
                html: icons.close,
                onclick: close,
            })), h("p", { class: "profile-error" }, error instanceof Error
                ? error.message
                : "Не удалось загрузить профиль"));
        }
    }
    function renderPeerProfile(progress, close) {
        const latest = progress.latest;
        const musclePercent = latest && latest.weight_kg > 0
            ? (latest.muscle_mass_kg / latest.weight_kg) * 100
            : null;
        const sex = progress.friend.sex ?? null;
        return h("div", { class: "peer-profile" }, h("div", { class: "chat-dialog-head" }, h("h2", null, "Профиль"), h("button", {
            class: "icon-btn",
            type: "button",
            "aria-label": "Закрыть",
            html: icons.close,
            onclick: close,
        })), h("div", { class: "profile-identity peer-profile-identity" }, avatarEl(progress.friend.avatar_url, progress.friend.display_name, "xl"), h("div", { class: "profile-identity-copy" }, h("h2", null, progress.friend.display_name), h("p", { class: "muted" }, "Друг"), h("span", { class: `sex-badge ${sex ?? "unknown"}` }, sexLabel(sex)))), latest
            ? h("div", { class: "friend-metrics peer-profile-metrics" }, metricTile("Вес", formatMetric(latest.weight_kg, "кг")), metricTile("Мышцы", formatMetric(musclePercent, "%"), formatMetric(latest.muscle_mass_kg, "кг")), metricTile("Жир", formatMetric(latest.body_fat_pct, "%")), metricTile("ИМТ", formatMetric(latest.bmi, "")), metricTile("Висцеральный жир", latest.visceral_fat === null ? "—" : String(latest.visceral_fat)), metricTile("InBody", latest.inbody_score === null ? "—" : `${latest.inbody_score}/100`))
            : h("p", { class: "muted" }, "Друг ещё не загрузил ни одного отчёта."), latest
            ? h("p", { class: "muted peer-profile-date" }, `Последнее измерение · ${formatDate(latest.measured_at)}`)
            : null);
    }
    function renderList() {
        if (conversations.length === 0) {
            listBox.replaceChildren(h("p", { class: "muted chat-list-empty" }, "Пока нет чатов. Нажмите «Новый чат» и выберите друга."));
            return;
        }
        listBox.replaceChildren(...conversations.map((conversation) => h("button", {
            class: `chat-conversation${conversation.id === selectedChatId ? " active" : ""}`,
            type: "button",
            onclick: () => void openConversation(conversation.id),
        }, avatarEl(conversation.peer.avatar_url, conversation.peer.display_name, "md"), h("span", { class: "chat-conversation-main" }, h("span", { class: "chat-conversation-top" }, h("strong", null, conversation.peer.display_name), h("span", { class: "chat-conversation-time" }, listTime(conversation.last_message_at))), h("span", { class: "chat-conversation-bottom" }, h("span", { class: "chat-preview" }, conversation.last_message ?? "Нет сообщений"), conversation.unread > 0
            ? h("span", { class: "chat-unread" }, String(conversation.unread))
            : null)))));
        syncActiveConversation();
    }
    function syncActiveConversation() {
        listBox.querySelectorAll(".chat-conversation").forEach((item, index) => {
            item.classList.toggle("active", conversations[index]?.id === selectedChatId);
        });
    }
    async function refreshConversations(silent = false) {
        try {
            const data = await api.chats.conversations();
            conversations = data;
            if (selectedChatId !== null) {
                const current = data.find((conversation) => conversation.id === selectedChatId);
                if (!current) {
                    closeChat();
                }
                else if (!peer || current.peer.id !== peer.id) {
                    peer = current.peer;
                    renderHead();
                }
            }
            renderList();
        }
        catch (error) {
            if (!silent) {
                ctx.toast(error instanceof Error ? error.message : "Не удалось загрузить чаты", "error");
            }
        }
    }
    function startListPolling() {
        window.clearInterval(listTimer);
        listTimer = window.setInterval(() => {
            if (!root.isConnected) {
                stopAllMedia();
                window.clearInterval(listTimer);
                return;
            }
            void refreshConversations(true);
        }, 5000);
    }
    function startMessagePolling() {
        window.clearInterval(messageTimer);
        messageTimer = window.setInterval(() => {
            if (!root.isConnected || selectedChatId === null) {
                window.clearInterval(messageTimer);
                return;
            }
            void pollMessages();
        }, 3000);
    }
    async function pollMessages() {
        if (selectedChatId === null)
            return;
        try {
            const page = await api.chats.messages(selectedChatId);
            const added = appendMessages(page.messages);
            if (added > 0) {
                window.dispatchEvent(new Event("wyb:chats-updated"));
            }
        }
        catch {
            // Silent: the next poll or an explicit action will surface errors.
        }
    }
    async function openConversation(conversationId) {
        selectedChatId = conversationId;
        layout.classList.add("chat-open");
        const conversation = conversations.find((item) => item.id === conversationId);
        peer = conversation?.peer ?? null;
        renderHead();
        emptyChat.hidden = true;
        chatHead.hidden = peer === null;
        composer.hidden = false;
        messagesBox.hidden = false;
        messagesBox.replaceChildren(h("p", { class: "muted chat-loading" }, "Загружаем…"));
        syncActiveConversation();
        picker.hidden = true;
        try {
            const page = await api.chats.messages(conversationId);
            messages = page.messages;
            hasMore = page.has_more;
            renderAllMessages(true);
            startMessagePolling();
            window.dispatchEvent(new Event("wyb:chats-updated"));
        }
        catch (error) {
            messagesBox.replaceChildren(h("p", { class: "profile-error" }, error instanceof Error ? error.message : "Не удалось открыть чат"));
        }
    }
    function closeChat(resetSelection = true) {
        if (recorder)
            cancelRecording();
        stopAllMedia();
        if (resetSelection)
            selectedChatId = null;
        window.clearInterval(messageTimer);
        layout.classList.remove("chat-open");
        messages = [];
        hasMore = false;
        peer = null;
        chatHead.hidden = true;
        messagesBox.hidden = true;
        composer.hidden = true;
        emptyChat.hidden = false;
        renderHead();
        syncActiveConversation();
    }
    async function sendText() {
        const text = textarea.value.trim();
        if (!text || selectedChatId === null || sending)
            return;
        sending = true;
        sendButton.disabled = true;
        try {
            const message = await api.chats.send(selectedChatId, text);
            textarea.value = "";
            autoGrow();
            appendMessages([message], true);
            touchConversation(message);
            await refreshConversations(true);
        }
        catch (error) {
            ctx.toast(error instanceof Error ? error.message : "Не отправлено", "error");
        }
        finally {
            sending = false;
            sendButton.disabled = false;
        }
    }
    async function sendMedia(file, kind = "", viewOnce = false, durationMs) {
        if (selectedChatId === null || sending)
            return;
        sending = true;
        sendButton.disabled = true;
        const placeholder = h("div", { class: "chat-uploading" }, h("div", { class: "spinner" }), h("span", null, "Отправляем файл…"));
        messagesBox.append(placeholder);
        scrollToBottom();
        try {
            const caption = textarea.value.trim();
            const message = await api.chats.sendMedia(selectedChatId, file, caption, kind, viewOnce, durationMs);
            textarea.value = "";
            autoGrow();
            placeholder.remove();
            appendMessages([message], true);
            touchConversation(message);
            await refreshConversations(true);
        }
        catch (error) {
            placeholder.remove();
            ctx.toast(error instanceof Error ? error.message : "Не отправлено", "error");
        }
        finally {
            sending = false;
            sendButton.disabled = false;
        }
    }
    async function openNewChatDialog() {
        const dialog = h("dialog", { class: "chat-dialog" });
        const close = () => {
            dialog.close();
            dialog.remove();
        };
        const content = h("div", { class: "chat-dialog-body" });
        dialog.append(content);
        document.body.append(dialog);
        dialog.addEventListener("close", () => dialog.remove(), { once: true });
        dialog.showModal();
        content.append(h("div", { class: "chat-dialog-head" }, h("h2", null, "Новый чат"), h("button", {
            class: "icon-btn",
            type: "button",
            "aria-label": "Закрыть",
            html: icons.close,
            onclick: close,
        })), h("p", { class: "muted" }, "Загружаем друзей…"));
        try {
            const friends = await api.friends.list();
            const rows = friends.map((friend) => h("button", {
                class: "chat-friend-row",
                type: "button",
                onclick: async () => {
                    try {
                        const conversation = await api.chats.create(friend.id);
                        conversations = [
                            conversation,
                            ...conversations.filter((item) => item.id !== conversation.id),
                        ];
                        renderList();
                        close();
                        await openConversation(conversation.id);
                        void refreshConversations(true);
                    }
                    catch (error) {
                        ctx.toast(error instanceof Error ? error.message : "Не удалось открыть чат", "error");
                    }
                },
            }, avatarEl(friend.avatar_url, friend.display_name, "md"), h("span", null, friend.display_name), h("span", { class: "muted" }, "написать")));
            content.replaceChildren(h("div", { class: "chat-dialog-head" }, h("h2", null, "Новый чат"), h("button", {
                class: "icon-btn",
                type: "button",
                "aria-label": "Закрыть",
                html: icons.close,
                onclick: close,
            })), friends.length === 0
                ? h("p", { class: "muted" }, "Сначала добавьте друга в разделе «Друзья».")
                : h("div", { class: "chat-friend-list" }, ...rows));
        }
        catch (error) {
            content.replaceChildren(h("p", { class: "profile-error" }, error instanceof Error ? error.message : "Не удалось загрузить друзей"));
        }
    }
    let unsubscribe = () => { };
    unsubscribe = onChatEvent((event) => {
        if (!root.isConnected) {
            stopAllMedia();
            unsubscribe();
            return;
        }
        if (event.type === "message_deleted") {
            if (event.conversation_id === selectedChatId) {
                messages = messages.filter((item) => item.id !== event.message_id);
                renderAllMessages(false, true);
            }
            void refreshConversations(true);
            return;
        }
        const message = {
            ...event.message,
            mine: event.message.sender_id === ctx.user.id,
        };
        if (event.conversation_id === selectedChatId) {
            appendMessages([message]);
            void api.chats
                .markRead(event.conversation_id)
                .then(() => {
                window.dispatchEvent(new Event("wyb:chats-updated"));
                return refreshConversations(true);
            })
                .catch(() => undefined);
        }
        touchConversation(message, !message.mine && event.conversation_id !== selectedChatId);
        void refreshConversations(true);
    });
    const onEscape = (event) => {
        if (!root.isConnected) {
            document.removeEventListener("keydown", onEscape);
            return;
        }
        if (event.key !== "Escape")
            return;
        if (document.querySelector("dialog[open]"))
            return;
        if (recorder) {
            event.preventDefault();
            cancelRecording();
            return;
        }
        if (!picker.hidden) {
            picker.hidden = true;
            return;
        }
        if (selectedChatId !== null) {
            event.preventDefault();
            closeChat();
        }
    };
    document.addEventListener("keydown", onEscape);
    closeChat();
    startListPolling();
    void (async () => {
        await refreshConversations();
        if (selectedChatId !== null) {
            await openConversation(selectedChatId);
        }
    })();
    return root;
}
//# sourceMappingURL=chats.js.map