export const METRICS = [
    { key: "weight_kg", label: "Вес", short: "Вес", unit: "кг", digits: 1, better: "down" },
    { key: "muscle_mass_kg", label: "Мышечная масса", short: "Мышцы", unit: "кг", digits: 1, better: "up" },
    { key: "body_fat_pct", label: "Процент жира", short: "Жир, %", unit: "%", digits: 1, better: "down" },
    { key: "body_fat_kg", label: "Жировая масса", short: "Жир, кг", unit: "кг", digits: 1, better: "down" },
    { key: "water_kg", label: "Вода", short: "Вода", unit: "кг", digits: 1, better: "up" },
    { key: "visceral_fat", label: "Висцеральный жир", short: "Висц. жир", unit: "", digits: 1, better: "down" },
    { key: "bmi", label: "Индекс массы тела", short: "ИМТ", unit: "", digits: 1, better: "down" },
    { key: "lean_mass_kg", label: "Безжировая масса", short: "Без жира", unit: "кг", digits: 1, better: "up" },
    { key: "bmr_kcal", label: "Обмен веществ", short: "Обмен", unit: "ккал", digits: 0, better: "up" },
    { key: "inbody_score", label: "Оценка InBody", short: "InBody", unit: "/100", digits: 0, better: "up" },
];
export function metricValue(measurement, key) {
    const value = measurement[key];
    return typeof value === "number" ? value : null;
}
export function metricByKey(key) {
    return METRICS.find((metric) => metric.key === key) ?? METRICS[0];
}
//# sourceMappingURL=metrics.js.map