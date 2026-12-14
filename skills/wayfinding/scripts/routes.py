"""GET /v1/wayfinding/image/{id}: the route image /chiduong drew (skills/wayfinding/scripts/render.py).

Read only. The id is the 20-hex hash render.image_id made; anything else is a 404, so no path outside
data/wayfinding/out/ can be asked for.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from skills.wayfinding.scripts import render

router = APIRouter(prefix="/v1/wayfinding", tags=["wayfinding"])


@router.get("/image/{image}", response_class=FileResponse)
def route_image(image: str) -> FileResponse:
    path = render.path_of(image)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Không có ảnh dẫn đường này.")
    # Same id, same picture: the id is a hash of the route and the drawing style.
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=31536000, immutable"})
