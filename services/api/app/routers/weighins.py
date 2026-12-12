"""Scale photo reading (build.md section 6.1). The Issue gold flow that uses it is M4.

POST /api/weighins/read                    photo + guide box -> both readers, agreement
GET  /api/weighins/photos/{id}/crop        the processed crop the readers saw
POST /api/weighins/photos/{id}/confirm     the user confirms or types the reading (manual path)
"""
import hashlib
import os
import uuid
from datetime import datetime, timezone

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.ml import scale_reader as sr
from app.models import Photo

router = APIRouter(prefix="/api/weighins", tags=["weighins"])
MAX_BYTES = 12 * 1024 * 1024


class ReadOut(BaseModel):
    photo_id: uuid.UUID
    reading_g: str | None
    reader_a: str | None
    reader_b: str | None
    agreed: bool
    confidence: float
    needs_manual: bool
    crop_url: str


class ConfirmIn(BaseModel):
    reading_g: str = Field(pattern=r"^\d{1,4}\.\d{2,3}$", examples=["19.907"])


class ConfirmOut(BaseModel):
    photo_id: uuid.UUID
    final_reading_mg: int
    agreed: bool
    manual_override: bool
    flags: list[str]


def _paths(photo_id: uuid.UUID) -> tuple[str, str]:
    base = settings.STORAGE_DIR
    return (os.path.join(base, "photos", f"{photo_id}.jpg"),
            os.path.join(base, "crops", f"{photo_id}.png"))


@router.post("/read", response_model=ReadOut)
def read_photo(photo: UploadFile = File(...),
               box_x: int | None = Form(None), box_y: int | None = Form(None),
               box_w: int | None = Form(None), box_h: int | None = Form(None),
               device_id: str | None = Form(None), captured_at: datetime | None = Form(None),
               session: Session = Depends(get_session)):
    data = photo.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="photo larger than 12 MB")
    try:
        img = sr.decode_image(data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    parts = [box_x, box_y, box_w, box_h]
    if any(p is not None for p in parts) and not all(p is not None for p in parts):
        raise HTTPException(status_code=422, detail="give all of box_x, box_y, box_w, box_h or none")
    box = tuple(parts) if parts[0] is not None else None
    try:
        r = sr.read(img, box)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    pid = uuid.uuid4()
    photo_path, crop_path = _paths(pid)
    os.makedirs(os.path.dirname(photo_path), exist_ok=True)
    os.makedirs(os.path.dirname(crop_path), exist_ok=True)
    with open(photo_path, "wb") as f:
        f.write(data)
    cv2.imwrite(crop_path, r.crop)

    session.add(Photo(id=pid, sha256=hashlib.sha256(data).hexdigest(), device_id=device_id,
                      captured_at=captured_at or datetime.now(timezone.utc),
                      reader_a=r.reader_a, reader_b=r.reader_b, agreed=r.agreed,
                      final_reading_mg=sr.to_mg(r.reading_g) if r.agreed else None,
                      manual_override=False, flags=[] if r.agreed else ["readers_disagree"],
                      path=photo_path))
    session.commit()
    return ReadOut(photo_id=pid, **r.as_dict(), needs_manual=not r.agreed,
                   crop_url=f"/api/weighins/photos/{pid}/crop")


@router.get("/photos/{photo_id}/crop")
def get_crop(photo_id: uuid.UUID):
    _, crop_path = _paths(photo_id)
    if not os.path.exists(crop_path):
        raise HTTPException(status_code=404, detail="crop not found")
    return FileResponse(crop_path, media_type="image/png")


@router.post("/photos/{photo_id}/confirm", response_model=ConfirmOut)
def confirm_reading(photo_id: uuid.UUID, body: ConfirmIn, session: Session = Depends(get_session)):
    """The user confirms the auto reading or types what the scale shows.

    Typing a value is always allowed (it never blocks the user), but it is recorded as a
    manual override whenever it differs from an agreed reading or no agreement existed.
    """
    p = session.get(Photo, photo_id)
    if p is None:
        raise HTTPException(status_code=404, detail="photo not found")
    typed_mg = sr.to_mg(body.reading_g)
    manual = not p.agreed or typed_mg != p.final_reading_mg
    flags = list(p.flags or [])
    if manual and "manual_entry" not in flags:
        flags.append("manual_entry")
    p.final_reading_mg, p.manual_override, p.flags = typed_mg, manual, flags
    session.commit()
    return ConfirmOut(photo_id=p.id, final_reading_mg=typed_mg, agreed=bool(p.agreed),
                      manual_override=manual, flags=flags)
