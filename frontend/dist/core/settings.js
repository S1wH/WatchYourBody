const FONT_SCALE_KEY = "wyb-font-scale";
export const FONT_SCALE_MIN = 0.9;
export const FONT_SCALE_MAX = 1.3;
export const FONT_SCALE_STEP = 0.02;
export function clampFontScale(value) {
    if (!Number.isFinite(value))
        return 1;
    const clamped = Math.min(FONT_SCALE_MAX, Math.max(FONT_SCALE_MIN, value));
    return Math.round(clamped * 100) / 100;
}
export function applyFontScale(value) {
    const scale = clampFontScale(value);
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
    return clampFontScale(raw ? Number(raw) : 1);
}
export function loadFontScale() {
    let value = 1;
    try {
        const stored = Number(localStorage.getItem(FONT_SCALE_KEY));
        if (Number.isFinite(stored) && stored > 0)
            value = stored;
    }
    catch {
        // Keep the default.
    }
    const scale = clampFontScale(value);
    document.documentElement.style.setProperty("--font-scale", String(scale));
    return scale;
}
//# sourceMappingURL=settings.js.map