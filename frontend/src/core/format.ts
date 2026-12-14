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

const numberFormatters = new Map<number, Intl.NumberFormat>();

export function parseISODate(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day, 12);
}

export function formatDate(iso: string): string {
  return dateFormatter.format(parseISODate(iso)).replace(/\s*г\.$/, "");
}

export function formatDateShort(iso: string): string {
  return shortFormatter.format(parseISODate(iso)).replace(/\.$/, "");
}

export function formatMonth(iso: string): string {
  return monthFormatter.format(parseISODate(iso)).replace(/\.$/, "");
}

export function formatYear(iso: string): string {
  return yearFormatter.format(parseISODate(iso));
}

export function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  let formatter = numberFormatters.get(digits);
  if (!formatter) {
    formatter = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: digits });
    numberFormatters.set(digits, formatter);
  }
  return formatter.format(value);
}

export function formatMetric(
  value: number | null | undefined,
  unit: string,
  digits = 1,
): string {
  if (value === null || value === undefined) return "—";
  const text = formatNumber(value, digits);
  if (!unit) return text;
  if (unit.startsWith("/")) return `${text}${unit}`;
  return unit === "%" ? `${text} %` : `${text} ${unit}`;
}

export function formatDelta(diff: number, unit: string, digits = 1): string {
  const sign = diff > 0 ? "+" : diff < 0 ? "−" : "";
  const suffix = unit ? ` ${unit}` : "";
  return `${sign}${formatNumber(Math.abs(diff), digits)}${suffix}`;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function sexLabel(sex: string | null | undefined): string {
  if (sex === "male") return "Мужской";
  if (sex === "female") return "Женский";
  return "Не указан";
}

export function share(part: number | null | undefined, whole: number | null | undefined): number | null {
  if (part === null || part === undefined || !whole) return null;
  return (part / whole) * 100;
}
