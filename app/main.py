from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.skill_runtime.student_qa.runtime_service import service
from app.core.settings import settings
from app.skill_runtime.connections.google_calendar import router as google_calendar_router
from app.skill_runtime.student_requests.student_requests import router as student_requests_router
from app.core.chat.routes import router as chat_routes
from app.skill_runtime.custom_skills.skills import router as skills_router
from app.skill_runtime.custom_skills.script_runs import router as script_runs_router
from app.skill_runtime.personal_calendar import ics_export
from app.skill_runtime.academic_progress import guest_reads as progress_guest_reads
from app.skill_runtime.academic_registration.task_registration import close_portal
from app.skill_runtime.study_projects import project_routes
from app.core.tasks.task_agent import agent
from app.core.chat.api import chat, router as chat_api_router
from app.web_routes import router as web_router
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.core.http_guard import TRUSTED_HOSTS
from app.core import background_jobs, entry, retention, tracing
from app.core.models import routes as model_routes
from app.core.oauth import handoff as oauth_handoff
from app.core import about, app_page, checkup, computer_files_routes, source_copy
from app.core.models import ollama as ollama_setup
from app.core.memory import dreaming as memory_dreaming, routes as memory_routes
from app.core.mcp import client as mcp_client, drafts as mcp_drafts, routes as mcp_routes, server_page as mcp_server_page, server_link, skill_api
from app.core.persona import personalization_routes
from app.core.updates import service as updates
from app.skill_runtime.student_qa.school_updates import routes as school_update_routes
from app.skill_runtime.student_qa.school_updates import service as school_updates
from app.skill_runtime.student_qa.retrieval import api as retrieval_api
from app.skill_runtime.student_qa.retrieval import sources as source_routes
from app.skill_runtime.student_qa import search_model
from app.skill_runtime.document_reader import ocr_tool
from app.skill_runtime.timetable_lookup import guest_reads as timetable_guest_reads
from app.skill_runtime.wayfinding import image_cleanup, routes as wayfinding_routes


@asynccontextmanager
async def lifespan(app):
    # Old route images go at start (own thread, not after the first reminder pass) and then hourly on the background
    # loop (app/core/background_jobs.py); run_due skips a call within the hour, so the loop's first pass does not repeat it.
    threading.Thread(target=image_cleanup.run_due, name="wayfinding-cleanup", daemon=True).start()
    background_jobs.add(image_cleanup.run_due)
    # The same for the rest of data/ and logs/ that can grow (app/core/retention.py, docs/data_retention.md).
    threading.Thread(target=retention.run_due, name="retention-cleanup", daemon=True).start()
    background_jobs.add(retention.run_due)
    # Dreaming: once a day, while no one chats, one pass consolidates the memory (app/core/memory/dreaming.py).
    background_jobs.add(memory_dreaming.run_due)
    background_jobs.add(server_link.keep_open)  # the MCP server, when it ends by itself
    background_jobs.start()
    # The vector index (rebuilt if input/ changed) and model load in the background, so the
    # server answers at once and the first question does not pay for loading them.
    threading.Thread(target=service.warm, name="student-qa-warm", daemon=True).start()
    search_model.on_startup()  # goes on with a download the student asked for before the app was closed
    ocr_tool.on_startup()
    # New versions of the app and the regulations: a look a day (only the packaged app has a source to look at).
    threading.Thread(target=updates.on_startup, name="updates-start", daemon=True).start()
    background_jobs.add(updates.run_due)
    background_jobs.add(school_updates.run_due)
    # Ollama starts with the app when it is in data/ollama; it is only ever downloaded from Cài đặt model.
    threading.Thread(target=ollama_setup.on_startup, name="ollama-start", daemon=True).start()
    try:
        yield
    finally:
        await run_in_threadpool(background_jobs.stop)
        await run_in_threadpool(close_portal)
        await run_in_threadpool(ollama_setup.stop)  # Ollama runs only with the app (data/ollama)
        await run_in_threadpool(tracing.shutdown)  # the last turns' traces, before the process ends


app = FastAPI(title="BK-Agent API", version="0.2.0", lifespan=lifespan)
app.add_middleware(entry.Door)  # only the app's window and its MCP server (C4)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(TRUSTED_HOSTS))  # blocks DNS rebinding (F002)
app.include_router(entry.router)
app.include_router(google_calendar_router)
app.include_router(oauth_handoff.router)
app.include_router(computer_files_routes.router)
app.include_router(about.router)
app.include_router(app_page.router)
app.include_router(source_copy.router)
app.include_router(checkup.router)
app.include_router(model_routes.router)
app.include_router(personalization_routes.router)
app.include_router(memory_routes.router)
app.include_router(retrieval_api.router)
app.include_router(source_routes.router)
app.include_router(school_update_routes.router)
app.include_router(search_model.router)
app.include_router(ocr_tool.router)
app.include_router(student_requests_router)
app.include_router(chat_routes)
app.include_router(project_routes.router)
app.include_router(script_runs_router)
app.include_router(skills_router)
app.include_router(ics_export.router)
app.include_router(wayfinding_routes.router)
app.include_router(mcp_routes.router)
app.include_router(mcp_server_page.router)
app.include_router(skill_api.router)
app.include_router(progress_guest_reads.router)  # the portals for an agent outside the app, in a window of its own
app.include_router(timetable_guest_reads.router)
app.include_router(mcp_drafts.router)
mcp_client.attach(mcp_routes.forwarder(app))  # the agent loop calls MCP-only tools in process (docs/mcp_plan.md M4)
app.include_router(web_router)
app.include_router(chat_api_router)
