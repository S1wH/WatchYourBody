"""HTTP API for measurements."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse

from .auth import get_current_user
from .config import MAX_UPLOAD_BYTES
from .db import (
    delete_measurement,
    get_measurement,
    list_measurements,
    set_user_sex,
    upsert_measurement,
)
from .pdf_parser import InBodyParseError, parse_inbody_pdf
from .rate_limit import check as check_rate_limit
from .schemas import MeasurementOut

router = APIRouter()

_CSV_COLUMNS = (
    ("measured_at", "Дата"),
    ("weight_kg", "Вес, кг"),
    ("muscle_mass_kg", "Мышцы, кг"),
    ("body_fat_pct", "Жир, %"),
    ("body_fat_kg", "Жир, кг"),
    ("water_kg", "Вода, кг"),
    ("protein_kg", "Белок, кг"),
    ("bone_kg", "Кости, кг"),
    ("visceral_fat", "Висцеральный жир"),
    ("bmi", "ИМТ"),
    ("lean_mass_kg", "Безжировая масса, кг"),
    ("bmr_kcal", "Обмен веществ, ккал"),
    ("daily_calories_kcal", "Суточная норма, ккал"),
    ("ideal_weight_kg", "Идеальный вес, кг"),
    ("inbody_score", "Оценка InBody"),
    ("height_cm", "Рост, см"),
    ("age", "Возраст"),
)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/measurements", response_model=list[MeasurementOut])
def measurements(user: dict = Depends(get_current_user)) -> list[dict]:
    return list_measurements(user["id"])


@router.get("/export/measurements.csv")
def export_measurements_csv(user: dict = Depends(get_current_user)) -> Response:
    rows = sorted(
        list_measurements(user["id"], limit=100_000), key=lambda row: row["measured_at"]
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([label for _, label in _CSV_COLUMNS])
    for row in rows:
        writer.writerow(
            [row.get(key) if row.get(key) is not None else "" for key, _ in _CSV_COLUMNS]
        )
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="watchyourbody-measurements.csv"'
        },
    )


@router.get("/export/measurements.json")
def export_measurements_json(user: dict = Depends(get_current_user)) -> JSONResponse:
    rows = list_measurements(user["id"], limit=100_000)
    return JSONResponse(
        {
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "measurements": rows,
        }
    )


@router.get("/measurements/{measurement_id}", response_model=MeasurementOut)
def measurement(measurement_id: int, user: dict = Depends(get_current_user)) -> dict:
    row = get_measurement(user["id"], measurement_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Измерение не найдено")
    return row


@router.post("/measurements/upload", response_model=MeasurementOut, status_code=201)
async def upload_measurement(
    file: UploadFile = File(...),
    confirm_sex_change: bool = Form(False),
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"upload:{user['id']}", 30, 600)
    filename = file.filename or "inbody-report.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Загрузите файл в формате PDF")

    payload = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        limit_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"Файл больше {limit_mb} МБ")
    if not payload.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Файл не похож на PDF")

    try:
        parsed = parse_inbody_pdf(payload)
    except InBodyParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if (
        parsed.sex
        and user.get("sex")
        and parsed.sex != user["sex"]
        and not confirm_sex_change
    ):
        raise HTTPException(
            status_code=409,
            detail={
                "code": "sex_mismatch",
                "message": (
                    "В документе указан другой пол, чем в профиле. "
                    "Проверьте, что выбрали правильный отчёт."
                ),
                "current_sex": user["sex"],
                "document": {
                    "name": parsed.name,
                    "sex": parsed.sex,
                    "age": parsed.age,
                    "weight_kg": parsed.weight_kg,
                    "measured_at": parsed.measured_at.isoformat(),
                },
            },
        )

    if parsed.sex and (not user.get("sex") or confirm_sex_change):
        set_user_sex(user["id"], parsed.sex)

    values = parsed.to_db_values()
    values["source_filename"] = filename
    return upsert_measurement(user["id"], values)


@router.delete("/measurements/{measurement_id}", status_code=204)
def remove_measurement(
    measurement_id: int,
    user: dict = Depends(get_current_user),
) -> Response:
    if not delete_measurement(user["id"], measurement_id):
        raise HTTPException(status_code=404, detail="Измерение не найдено")
    return Response(status_code=204)
