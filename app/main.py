import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.communication.adapters import InverterAdapter
from app.core.config import settings
from app.core.runtime import adapter, repository
from app.models.schemas import ConnectionEvent, HealthResponse

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)
APP_DIRECTORY = Path(__file__).resolve().parent


async def _simulation_loop(inverter: InverterAdapter) -> None:
    while True:
        await asyncio.sleep(settings.simulation_interval_seconds)
        try:
            await asyncio.to_thread(inverter.poll)
        except sqlite3.Error:
            logger.exception("Unable to persist the latest simulated reading")


async def _retention_loop(retention_days: int) -> None:
    while True:
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        try:
            deleted_readings, deleted_alerts, deleted_events = await asyncio.to_thread(
                repository.delete_before, cutoff
            )
            if deleted_readings or deleted_alerts or deleted_events:
                logger.info(
                    "Retention removed %s readings, %s alerts, and %s connection events",
                    deleted_readings,
                    deleted_alerts,
                    deleted_events,
                )
        except sqlite3.Error:
            logger.exception("Unable to apply configured database retention")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    repository.initialize()
    background_tasks: list[asyncio.Task[None]] = []
    try:
        if settings.simulation_mode:
            await asyncio.to_thread(adapter.connect)
            await asyncio.to_thread(
                repository.record_connection_event,
                ConnectionEvent(
                    timestamp=datetime.now(timezone.utc),
                    mode="simulation",
                    connected=adapter.connected,
                    message="Simulation adapter connected; hardware communication is disabled.",
                ),
            )
            background_tasks.append(asyncio.create_task(_simulation_loop(adapter)))
            logger.info("Simulation started; hardware communication remains disabled")
        else:
            logger.warning(
                "Simulation is disabled; no hardware communication adapter is configured"
            )
            await asyncio.to_thread(
                repository.record_connection_event,
                ConnectionEvent(
                    timestamp=datetime.now(timezone.utc),
                    mode="disabled",
                    connected=False,
                    message="Simulation and hardware communication are disabled.",
                ),
            )
        if settings.data_retention_days is not None:
            background_tasks.append(
                asyncio.create_task(_retention_loop(settings.data_retention_days))
            )
        yield
    finally:
        for task in background_tasks:
            task.cancel()
        try:
            results = await asyncio.gather(*background_tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, BaseException) and not isinstance(
                    result, asyncio.CancelledError
                ):
                    raise result
        finally:
            await asyncio.to_thread(adapter.disconnect)
            mode = "simulation" if settings.simulation_mode else "disabled"
            try:
                await asyncio.to_thread(
                    repository.record_connection_event,
                    ConnectionEvent(
                        timestamp=datetime.now(timezone.utc),
                        mode=mode,
                        connected=False,
                        message="Application stopped; adapter disconnected.",
                    ),
                )
            except sqlite3.Error:
                logger.exception("Unable to persist adapter shutdown status")


app = FastAPI(
    title=settings.app_name,
    description="Read-only inverter monitoring dashboard with clearly labelled simulated data.",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount(
    "/static",
    StaticFiles(directory=APP_DIRECTORY / "static"),
    name="static",
)
app.include_router(router)


@app.exception_handler(sqlite3.Error)
async def database_error_handler(
    request: Request, exc: sqlite3.Error
) -> JSONResponse:
    logger.error(
        "Database request failed for %s: %s",
        request.url.path,
        exc,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "The monitoring database is temporarily unavailable."},
    )


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(APP_DIRECTORY / "templates" / "index.html")


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        simulation_mode=settings.simulation_mode,
    )
