"""Parser tests.

The layout tests use synthetic word boxes that mirror an InBody sheet, so they
run everywhere.  The optional integration test checks a real report when
WYB_SAMPLE_PDF points to one.
"""

from __future__ import annotations

import os

import pytest
from app.services.pdf_parser import (
    _clean_measurement,
    _extract_layout,
    _extract_segments,
    _parse_date,
    _to_float,
    parse_inbody_pdf,
)


def word(text: str, top: float, x0: float) -> dict:
    return {"text": text, "top": top, "x0": x0, "x1": x0 + 12, "bottom": top + 10}


def test_number_normalisation() -> None:
    assert _to_float("75,7") == 75.7
    assert _to_float(" 1 685 ") == 1.0  # thousands separators are not guessed
    assert _to_float("101.7 %") == 101.7
    assert _to_float("нет числа") is None


def test_date_parsing() -> None:
    assert _parse_date("08.12.26").isoformat() == "2026-12-08"
    assert _parse_date("2026-12-08") is None  # the reports use dd.mm.yy
    assert _parse_date("31.02.26") is None


def test_layout_extracts_core_fields() -> None:
    words = [
        word("75.7", 81.93, 61.69),
        word("34.7", 162.93, 61.69),
        word("19.6", 243.18, 61.69),
        word("81", 68.43, 232.79),
        word("5", 310.20, 544.58),
        word("25.6", 348.45, 530.95),
        word("60.9", 386.70, 517.96),
        word("1685", 442.95, 505.58),
        word("2819", 463.20, 506.12),
        word("71.6", 484.20, 521.21),
        word("44.6", 424.95, 265.62),
        word("12.2", 463.20, 265.00),
        word("4.13", 500.70, 264.14),
        word("14.8", 556.20, 520.16),
        word("08.12.26", 19.95, 523.07),
        word("22", 19.95, 355.65),
        word("172", 19.95, 430.22),
    ]
    values = _extract_layout(words, 612, 792)

    assert values["weight_kg"] == 75.7
    assert values["muscle_mass_kg"] == 34.7
    assert values["body_fat_pct"] == 19.6
    assert values["inbody_score"] == 81
    assert values["visceral_fat"] == 5
    assert values["bmi"] == 25.6
    assert values["lean_mass_kg"] == 60.9
    assert values["bmr_kcal"] == 1685
    assert values["daily_calories_kcal"] == 2819
    assert values["ideal_weight_kg"] == 71.6
    assert values["water_kg"] == 44.6
    assert values["protein_kg"] == 12.2
    assert values["bone_kg"] == 4.13
    assert values["body_fat_kg"] == 14.8
    assert values["height_cm"] == 172
    assert values["age"] == 22
    assert values["measured_at"].isoformat() == "2026-12-08"


def test_segment_extraction() -> None:
    words = [
        word("3.3", 594.12, 69.12),
        word("3.3", 594.12, 250.48),
        word("102", 614.49, 72.83),
        word("102", 614.49, 265.45),
        word("26.18", 654.12, 153.42),
        word("101.7", 676.74, 167.21),
        word("107.6", 715.74, 72.83),
        word("107.6", 715.74, 260.57),
        word("9.66", 725.37, 69.12),
        word("9.66", 725.37, 241.68),
    ]
    segments = _extract_segments(words, 1, 1, 3.5)

    assert segments["muscle"]["left_arm"] == {"kg": 3.3, "percent": 102}
    assert segments["muscle"]["right_arm"] == {"kg": 3.3, "percent": 102}
    assert segments["muscle"]["torso"] == {"kg": 26.18, "percent": 101.7}
    assert segments["muscle"]["left_leg"] == {"kg": 9.66, "percent": 107.6}
    assert segments["muscle"]["right_leg"] == {"kg": 9.66, "percent": 107.6}


def test_derived_values_are_filled() -> None:
    cleaned = _clean_measurement(
        {"weight_kg": 75.7, "body_fat_pct": 19.6, "height_cm": 172}
    )
    assert cleaned["body_fat_kg"] == pytest.approx(14.84, abs=0.01)
    assert cleaned["lean_mass_kg"] == pytest.approx(60.86, abs=0.02)
    assert cleaned["bmi"] == pytest.approx(25.6, abs=0.1)


@pytest.mark.skipif(
    not os.getenv("WYB_SAMPLE_PDF"),
    reason="Set WYB_SAMPLE_PDF to a real InBody report to run this test",
)
def test_real_inbody_report() -> None:
    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        parsed = parse_inbody_pdf(handle)

    assert parsed.measured_at.isoformat() == "2026-12-08"
    assert parsed.weight_kg == 75.7
    assert parsed.muscle_mass_kg == 34.7
    assert parsed.body_fat_pct == 19.6
    assert parsed.body_fat_kg == 14.8
    assert parsed.water_kg == 44.6
    assert parsed.visceral_fat == 5
    assert parsed.bmi == 25.6
    assert parsed.inbody_score == 81
    assert parsed.segments["muscle"]["torso"] == {"kg": 26.18, "percent": 101.7}
    assert parsed.segments["fat"]["torso"] == {"kg": 7.6, "percent": 184.05}
    assert parsed.sex == "male"
    assert parsed.name == "Павел"
    assert parsed.age == 22
    assert parsed.height_cm == 172
