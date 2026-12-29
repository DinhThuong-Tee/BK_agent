"""A page of one heading and one sentence, for a browser tab that cannot show the web client: the end of a sign-in
(app/core/oauth/handoff.py) and a tab that did not come from the app (app/core/entry.py)."""
from __future__ import annotations

import html

from fastapi.responses import HTMLResponse

PRIVATE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def answer(heading: str, text: str, status_code: int = 200) -> HTMLResponse:
    body = (
        "<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>BK-Agent</title>"
        "<meta name=\"viewport\" content=\"width=device-width\">"
        "<style>body{font-family:'Segoe UI',system-ui,sans-serif;background:#faf9f5;color:#1f1e1d;line-height:1.55;"
        "display:grid;place-items:center;min-height:100vh;margin:0}main{max-width:28rem;padding:1rem;text-align:center}"
        "h1{font-size:1.5rem;line-height:1.3;text-wrap:balance}p{text-wrap:pretty}"
        "@media(prefers-color-scheme:dark){body{background:#262624;color:#f5f4ef}}</style></head>"
        f"<body><main><h1>{html.escape(heading)}</h1><p>{html.escape(text)}</p></main></body></html>"
    )
    return HTMLResponse(body, status_code=status_code, headers=PRIVATE)
