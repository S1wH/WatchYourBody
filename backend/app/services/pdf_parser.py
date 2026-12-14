"""Import an InBody body-composition report (PDF).

Most InBody PDFs print the numbers as a normal text layer, but some gyms export
reports whose Cyrillic labels have a broken font encoding.  The numbers and
their positions survive in both cases, so this module combines two strategies:

1. semantic parsing of readable Russian text (best effort);
2. layout parsing of the numeric tokens for the standard InBody sheet layout.

The second strategy is what makes the DDX Fitness / InBody reports work even
when the labels extract as "?????".
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, BinaryIO

import pdfplumber

logger = logging.getLogger(__name__)
# Some InBody PDFs have broken font descriptors; pdfminer warns about every
# glyph while still extracting the numbers correctly.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

# The layout strategy was calibrated on this page size (US Letter, points).
_REF_WIDTH = 612.0
_REF_HEIGHT = 792.0

_NUMBER_RE = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_DATE_RE = re.compile(r"\b(\d{1,2})[.](\d{1,2})[.](\d{2,4})\b")

# field -> (top, x0, x1) on the reference page.
_LAYOUT_FIELDS: dict[str, tuple[float, float, float]] = {
    "weight_kg": (81.93, 55, 145),
    "muscle_mass_kg": (162.93, 55, 145),
    "body_fat_pct": (243.18, 55, 145),
    "inbody_score": (68.43, 225, 252),
    # Right-hand summary column.
    "visceral_fat": (310.20, 495, 555),
    "bmi": (348.45, 495, 555),
    "lean_mass_kg": (386.70, 495, 555),
    "bmr_kcal": (442.95, 495, 555),
    "daily_calories_kcal": (463.20, 495, 555),
    "ideal_weight_kg": (484.20, 495, 555),
    # Left-hand bars.
    "water_kg": (424.95, 250, 300),
    "protein_kg": (463.20, 250, 300),
    "bone_kg": (500.70, 250, 300),
    # Bottom panel headers.
    "body_fat_kg": (556.20, 510, 555),
}

_SEGMENT_ROWS = {
    "arm_kg": 594.12,
    "arm_pct": 614.49,
    "torso_kg": 654.12,
    "torso_pct": 676.74,
    "leg_pct": 715.74,
    "leg_kg": 725.37,
}
_SEGMENT_PANELS = {
    "muscle": (55.0, 306.0),
    "fat": (306.0, 560.0),
}


class InBodyParseError(ValueError):
    """Raised when a PDF does not look like a supported InBody report."""


@dataclass
class ParsedMeasurement:
    measured_at: date
    weight_kg: float
    muscle_mass_kg: float
    body_fat_pct: float
    body_fat_kg: float | None = None
    water_kg: float | None = None
    protein_kg: float | None = None
    bone_kg: float | None = None
    visceral_fat: float | None = None
    bmi: float | None = None
    lean_mass_kg: float | None = None
    bmr_kcal: float | None = None
    daily_calories_kcal: float | None = None
    ideal_weight_kg: float | None = None
    inbody_score: int | None = None
    height_cm: float | None = None
    age: int | None = None
    name: str | None = None
    sex: str | None = None
    segments: dict[str, dict[str, dict[str, float | None]]] = field(default_factory=dict)

    def to_db_values(self) -> dict[str, Any]:
        values = {
            "measured_at": self.measured_at.isoformat(),
            "weight_kg": self.weight_kg,
            "muscle_mass_kg": self.muscle_mass_kg,
            "body_fat_pct": self.body_fat_pct,
            "body_fat_kg": self.body_fat_kg,
            "water_kg": self.water_kg,
            "protein_kg": self.protein_kg,
            "bone_kg": self.bone_kg,
            "visceral_fat": self.visceral_fat,
            "bmi": self.bmi,
            "lean_mass_kg": self.lean_mass_kg,
            "bmr_kcal": self.bmr_kcal,
            "daily_calories_kcal": self.daily_calories_kcal,
            "ideal_weight_kg": self.ideal_weight_kg,
            "inbody_score": self.inbody_score,
            "height_cm": self.height_cm,
            "age": self.age,
            "segments_json": self.segments or None,
        }
        return values


def _to_float(text: str) -> float | None:
    match = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if not match:
        return None
    return float(match.group(0).replace(",", "."))


def _to_int(text: str) -> int | None:
    value = _to_float(text)
    return int(round(value)) if value is not None else None


def _parse_date(value: str) -> date | None:
    match = _DATE_RE.search(value)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _numeric_word(word: dict[str, Any]) -> float | None:
    text = word["text"].strip()
    if not _NUMBER_RE.match(text):
        return None
    return _to_float(text)


def _pick_number(
    words: list[dict[str, Any]],
    top: float,
    x0: float,
    x1: float,
    tolerance: float,
) -> float | None:
    candidates: list[tuple[float, float, float]] = []
    center = (x0 + x1) / 2
    for word in words:
        if not (x0 <= word["x0"] <= x1):
            continue
        value = _numeric_word(word)
        if value is None:
            continue
        dy = abs(word["top"] - top)
        if dy > tolerance:
            continue
        candidates.append((dy, abs(word["x0"] - center), value))
    if not candidates:
        return None
    return min(candidates)[2]


def _row_values(
    words: list[dict[str, Any]],
    top: float,
    x0: float,
    x1: float,
    tolerance: float,
) -> list[float]:
    values: list[tuple[float, float]] = []
    for word in words:
        if not (x0 <= word["x0"] <= x1):
            continue
        if abs(word["top"] - top) > tolerance:
            continue
        value = _numeric_word(word)
        if value is not None:
            values.append((word["x0"], value))
    return [value for _, value in sorted(values)]


def _extract_segments(
    words: list[dict[str, Any]], sx: float, sy: float, tolerance: float
) -> dict[str, dict[str, dict[str, float | None]]]:
    segments: dict[str, dict[str, dict[str, float | None]]] = {}
    for panel, (panel_x0, panel_x1) in _SEGMENT_PANELS.items():
        rows = {
            name: _row_values(
                words, top * sy, panel_x0 * sx, panel_x1 * sx, tolerance
            )
            for name, top in _SEGMENT_ROWS.items()
        }

        def pair(values: list[float]) -> list[float | None]:
            return [values[0] if len(values) > 0 else None, values[1] if len(values) > 1 else None]

        arm_kg, arm_pct = pair(rows["arm_kg"]), pair(rows["arm_pct"])
        leg_kg, leg_pct = pair(rows["leg_kg"]), pair(rows["leg_pct"])
        torso_kg = rows["torso_kg"][0] if rows["torso_kg"] else None
        torso_pct = rows["torso_pct"][0] if rows["torso_pct"] else None

        regions = {
            "left_arm": {"kg": arm_kg[0], "percent": arm_pct[0]},
            "right_arm": {"kg": arm_kg[1], "percent": arm_pct[1]},
            "torso": {"kg": torso_kg, "percent": torso_pct},
            "left_leg": {"kg": leg_kg[0], "percent": leg_pct[0]},
            "right_leg": {"kg": leg_kg[1], "percent": leg_pct[1]},
        }
        cleaned = {
            name: value
            for name, value in regions.items()
            if value["kg"] is not None or value["percent"] is not None
        }
        if cleaned:
            segments[panel] = cleaned
    return segments


def _extract_layout(
    words: list[dict[str, Any]], width: float, height: float
) -> dict[str, Any]:
    sx = width / _REF_WIDTH
    sy = height / _REF_HEIGHT
    tolerance = max(2.5, 3.5 * min(sx, sy))

    values: dict[str, Any] = {}
    for name, (top, x0, x1) in _LAYOUT_FIELDS.items():
        number = _pick_number(words, top * sy, x0 * sx, x1 * sx, tolerance)
        if number is not None:
            if name in {"inbody_score"}:
                values[name] = int(round(number))
            else:
                values[name] = number

    # Header metadata: date, age, height.
    top_zone = [w for w in words if w["top"] < 40 * sy]
    date_word = max(
        (w for w in top_zone if _DATE_RE.search(w["text"])),
        key=lambda w: w["x0"],
        default=None,
    )
    if date_word:
        parsed = _parse_date(date_word["text"])
        if parsed:
            values["measured_at"] = parsed

    age = _pick_number(top_zone, 19.95 * sy, 345 * sx, 372 * sx, tolerance)
    height = _pick_number(top_zone, 19.95 * sy, 420 * sx, 448 * sx, tolerance)
    if age is not None and 10 <= age <= 100:
        values["age"] = int(age)
    if height is not None and 100 <= height <= 250:
        values["height_cm"] = height

    segments = _extract_segments(words, sx, sy, tolerance)
    if segments:
        values["segments"] = segments
    return values


def _normalise_text(text: str) -> str:
    replacements = {
        "KΓ": "кг",
        "Kг": "кг",
        "kΓ": "кг",
        "kг": "кг",
        "\u00a0": " ",
        "–": "-",
        "—": "-",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


def _has_readable_russian(text: str) -> bool:
    cyrillic = sum(1 for char in text if "А" <= char <= "я" or char in "Ёё")
    return cyrillic >= 40


def _extract_semantics(text: str) -> dict[str, Any]:
    """Best-effort extraction from readable Russian text."""
    values: dict[str, Any] = {}
    text = _normalise_text(text)

    date_match = re.search(r"Дата\s*(\d{1,2}[.]\d{1,2}[.]\d{2,4})", text)
    if not date_match:
        date_match = _DATE_RE.search(text)
    if date_match:
        parsed = _parse_date(date_match.group(0))
        if parsed:
            values["measured_at"] = parsed

    name_match = re.search(r"Имя\s+([^\s|]+)", text)
    if name_match:
        values["name"] = name_match.group(1).strip()[:80]

    sex_match = re.search(r"Пол\s*([МЖмж])", text)
    if sex_match:
        values["sex"] = "male" if sex_match.group(1) in "Мм" else "female"

    age_match = re.search(r"Возраст\s*(\d{1,3})", text)
    if age_match and 10 <= int(age_match.group(1)) <= 100:
        values["age"] = int(age_match.group(1))

    height_match = re.search(r"Рост\s*(\d{2,3})", text)
    if height_match and 100 <= int(height_match.group(1)) <= 250:
        values["height_cm"] = float(height_match.group(1))

    kg_values = [
        float(match.replace(",", "."))
        for match in re.findall(r"(\d+[.,]\d+)\s*кг", text, flags=re.IGNORECASE)
    ]
    if kg_values:
        values["weight_kg"] = kg_values[0]
    if len(kg_values) > 1:
        values["muscle_mass_kg"] = kg_values[1]

    percent_values = [
        float(match.replace(",", "."))
        for match in re.findall(r"(\d+[.,]\d+)\s*%", text)
    ]
    if percent_values:
        values["body_fat_pct"] = percent_values[0]

    fat_mass = re.search(
        r"Содержание\s+жира\s*(\d+[.,]\d+)", text, flags=re.IGNORECASE
    )
    if fat_mass:
        values["body_fat_kg"] = float(fat_mass.group(1).replace(",", "."))

    score = re.search(r"(\d{1,3})\s*/\s*100", text)
    if score:
        values["inbody_score"] = int(score.group(1))

    return values


def _clean_measurement(values: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(values)
    for name in (
        "weight_kg",
        "muscle_mass_kg",
        "body_fat_pct",
        "body_fat_kg",
        "water_kg",
        "protein_kg",
        "bone_kg",
        "visceral_fat",
        "bmi",
        "lean_mass_kg",
        "bmr_kcal",
        "daily_calories_kcal",
        "ideal_weight_kg",
        "height_cm",
    ):
        if cleaned.get(name) is not None:
            cleaned[name] = round(float(cleaned[name]), 2)

    weight = cleaned.get("weight_kg")
    fat_pct = cleaned.get("body_fat_pct")
    if cleaned.get("body_fat_kg") is None and weight and fat_pct:
        cleaned["body_fat_kg"] = round(weight * fat_pct / 100, 2)
    if cleaned.get("lean_mass_kg") is None and weight and cleaned.get("body_fat_kg"):
        cleaned["lean_mass_kg"] = round(weight - cleaned["body_fat_kg"], 2)
    if cleaned.get("bmi") is None and weight and cleaned.get("height_cm"):
        height_m = cleaned["height_cm"] / 100
        cleaned["bmi"] = round(weight / (height_m * height_m), 1)
    return cleaned


def parse_inbody_pdf(source: BinaryIO | bytes) -> ParsedMeasurement:
    """Parse an InBody PDF and return a validated measurement."""
    stream = io.BytesIO(source) if isinstance(source, bytes) else source

    pages: list[tuple[list[dict[str, Any]], float, float, str]] = []
    try:
        with pdfplumber.open(stream) as pdf:
            if len(pdf.pages) > 10:
                raise InBodyParseError(
                    "PDF содержит слишком много страниц для отчёта InBody (максимум 10)."
                )
            for page in pdf.pages:
                words = page.extract_words()
                text = page.extract_text() or ""
                pages.append((words, page.width, page.height, text))
    except InBodyParseError:
        raise
    except Exception as exc:  # noqa: BLE001 - surfaced as a clean API error
        logger.warning("Could not read PDF: %s", exc)
        raise InBodyParseError(
            "Не удалось прочитать PDF. Убедитесь, что файл не повреждён."
        ) from exc

    if not pages:
        raise InBodyParseError("PDF пустой.")

    best_values: dict[str, Any] = {}
    best_count = -1
    for words, width, height, text in pages:
        values = _extract_layout(words, width, height)
        if _has_readable_russian(text):
            for key, value in _extract_semantics(text).items():
                values.setdefault(key, value)
        count = sum(
            value is not None
            for key, value in values.items()
            if key not in {"segments", "measured_at"}
        )
        if count > best_count:
            best_count = count
            best_values = values

    values = _clean_measurement(best_values)
    missing = [
        label
        for key, label in (
            ("weight_kg", "вес"),
            ("muscle_mass_kg", "мышечная масса"),
            ("body_fat_pct", "процент жира"),
        )
        if values.get(key) is None
    ]
    if missing:
        raise InBodyParseError(
            "Не удалось распознать основные показатели ("
            + ", ".join(missing)
            + "). Поддерживаются отчёты InBody; проверьте, что загружен верный PDF."
        )

    weight = float(values["weight_kg"])
    muscle = float(values["muscle_mass_kg"])
    fat_pct = float(values["body_fat_pct"])
    if not (20 <= weight <= 400):
        raise InBodyParseError("Вес выглядит некорректно. Проверьте PDF-отчёт.")
    if not (1 <= fat_pct <= 75):
        raise InBodyParseError("Процент жира выглядит некорректно. Проверьте PDF-отчёт.")
    if not (5 <= muscle <= 250):
        raise InBodyParseError("Мышечная масса выглядит некорректно. Проверьте PDF-отчёт.")

    measured_at = values.get("measured_at") or date.today()

    return ParsedMeasurement(
        measured_at=measured_at,
        weight_kg=weight,
        muscle_mass_kg=muscle,
        body_fat_pct=fat_pct,
        body_fat_kg=values.get("body_fat_kg"),
        water_kg=values.get("water_kg"),
        protein_kg=values.get("protein_kg"),
        bone_kg=values.get("bone_kg"),
        visceral_fat=values.get("visceral_fat"),
        bmi=values.get("bmi"),
        lean_mass_kg=values.get("lean_mass_kg"),
        bmr_kcal=values.get("bmr_kcal"),
        daily_calories_kcal=values.get("daily_calories_kcal"),
        ideal_weight_kg=values.get("ideal_weight_kg"),
        inbody_score=values.get("inbody_score"),
        height_cm=values.get("height_cm"),
        age=values.get("age"),
        name=values.get("name"),
        sex=values.get("sex"),
        segments=values.get("segments") or {},
    )


if __name__ == "__main__":  # pragma: no cover - convenience CLI
    import json
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m app.services.pdf_parser <file.pdf>")
    with open(sys.argv[1], "rb") as handle:
        parsed = parse_inbody_pdf(handle)
    print(json.dumps(parsed.to_db_values(), ensure_ascii=False, indent=2, default=str))
