import type { Measurement, MetricKey } from "../core/types.js";

export interface ExtraMetric {
  key: MetricKey;
  unit: string;
  digits: number;
  label: string;
  short?: string;
}

export interface MetricDefinition {
  key: MetricKey;
  label: string;
  short: string;
  unit: string;
  digits: number;
  better: "up" | "down";
  extras?: ExtraMetric[];
}

export const METRICS: MetricDefinition[] = [
  { key: "weight_kg", label: "Вес", short: "Вес", unit: "кг", digits: 1, better: "down" },
  { key: "muscle_mass_kg", label: "Мышечная масса", short: "Мышцы", unit: "кг", digits: 1, better: "up" },
  {
    key: "body_fat_pct",
    label: "Жир",
    short: "Жир",
    unit: "%",
    digits: 1,
    better: "down",
    extras: [
      { key: "body_fat_kg", unit: "кг", digits: 1, label: "Жир, кг" },
      { key: "visceral_fat", unit: "", digits: 1, label: "Висцеральный жир", short: "висц." },
    ],
  },
  { key: "water_kg", label: "Вода", short: "Вода", unit: "кг", digits: 1, better: "up" },
  { key: "bmi", label: "Индекс массы тела", short: "ИМТ", unit: "", digits: 1, better: "down" },
  { key: "inbody_score", label: "Оценка InBody", short: "InBody", unit: "/100", digits: 0, better: "up" },
];

export function metricValue(measurement: Measurement, key: MetricKey): number | null {
  const value = measurement[key];
  return typeof value === "number" ? value : null;
}

export function metricByKey(key: MetricKey): MetricDefinition {
  return METRICS.find((metric) => metric.key === key) ?? METRICS[0];
}
