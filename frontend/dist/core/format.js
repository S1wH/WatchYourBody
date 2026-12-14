const dateFormatter = new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    year: "numeric",
});
const shortFormatter = new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
});
const monthFormatter = new Intl.DateTimeFormat("ru-RU", { month: "short" });
const yearFormatter = new Intl.DateTimeFormat("ru-RU", { year: "numeric" });
const numberFormatters = new Map();
export function parseISODate(iso) {
    const [year, month, day] = iso.split("-").map(Number);
    return new Date(year, month - 1, day, 12);
}
export function formatDate(iso) {
    return dateFormatter.format(parseISODate(iso)).replace(/\s*г\.$/, "");
}
export function formatDateShort(iso) {
    return shortFormatter.format(parseISODate(iso)).replace(/\.$/, "");
}
export function formatMonth(iso) {
    return monthFormatter.format(parseISODate(iso)).replace(/\.$/, "");
}
export function formatYear(iso) {
    return yearFormatter.format(parseISODate(iso));
}
export function formatNumber(value, digits = 1) {
    if (value === null || value === undefined || Number.isNaN(value))
        return "—";
    let formatter = numberFormatters.get(digits);
    if (!formatter) {
        formatter = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: digits });
        numberFormatters.set(digits, formatter);
    }
    return formatter.format(value);
}
export function formatMetric(value, unit, digits = 1) {
    if (value === null || value === undefined)
        return "—";
    const text = formatNumber(value, digits);
    if (!unit)
        return text;
    if (unit.startsWith("/"))
        return `${text}${unit}`;
    return unit === "%" ? `${text} %` : `${text} ${unit}`;
}
export function formatDelta(diff, unit, digits = 1) {
    const sign = diff > 0 ? "+" : diff < 0 ? "−" : "";
    const suffix = unit ? ` ${unit}` : "";
    return `${sign}${formatNumber(Math.abs(diff), digits)}${suffix}`;
}
export function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
}
export function sexLabel(sex) {
    if (sex === "male")
        return "Мужской";
    if (sex === "female")
        return "Женский";
    return "Не указан";
}
export function share(part, whole) {
    if (part === null || part === undefined || !whole)
        return null;
    return (part / whole) * 100;
}
//# sourceMappingURL=format.js.map