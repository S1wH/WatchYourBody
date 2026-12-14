const FONT_SCALE_KEY = "wyb-font-scale";
export const FONT_SCALES = [
    { value: 1, label: "Обычный" },
    { value: 1.08, label: "Крупный" },
    { value: 1.16, label: "Очень крупный" },
];
function isSupported(value) {
    return FONT_SCALES.some((option) => option.value === value);
}
export function applyFontScale(value) {
    const scale = isSupported(value) ? value : 1;
    document.documentElement.style.setProperty("--font-scale", String(scale));
    try {
        localStorage.setItem(FONT_SCALE_KEY, String(scale));
    }
    catch {
        // The scale still applies for this session.
    }
}
export function currentFontScale() {
    const raw = document.documentElement.style.getPropertyValue("--font-scale");
    const value = Number(raw);
    return isSupported(value) ? value : 1;
}
export function loadFontScale() {
    let value = 1;
    try {
        const stored = Number(localStorage.getItem(FONT_SCALE_KEY));
        if (isSupported(stored))
            value = stored;
    }
    catch {
        // Keep the default.
    }
    document.documentElement.style.setProperty("--font-scale", String(value));
    return value;
}
//# sourceMappingURL=settings.js.map