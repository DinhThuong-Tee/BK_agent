"""GET /v1/wayfinding/image/{id}: the route image /chiduong drew (mcp_servers/services/wayfinding/render.py).

Read only. The id is the 20-hex hash render.image_id made; anything else is a 404, so no path outside
data/wayfinding/out/ can be asked for. Serving an image marks it opened (render.mark_used), so image_cleanup.py
keeps it another N days.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from mcp_servers.services.wayfinding import render

router = APIRouter(prefix="/v1/wayfinding", tags=["wayfinding"])


@router.get("/image/{image}", response_class=FileResponse)
def route_image(image: str) -> FileResponse:
    path = render.path_of(image)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Không có ảnh dẫn đường này.")
    render.mark_used(path)
    # Same id, same picture: the id is a hash of the route and the drawing style.
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=31536000, immutable"})
