import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from os import environ
from pathlib import Path as LocalPath
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from .api.research import routes
from .schemas.living import BranchRequest, LibrarySettings, RenameRequest, SaveRequest, WorldCommand, WorldRequest
from .services.library import DamagedWorld, Library
from .services.living import CHAMPION, PRESETS, ROOT, SNAPSHOT_HZ, LivingWorld, StaleWorld
from .services.research import Research
from .simulation.branches import compare
from .simulation.snapshot import MAX_BYTES


FRONTEND_PORT = int(environ.get("EVOLUTIONX_FRONTEND_PORT", "3000"))
ORIGINS = tuple(f"http://{host}:{FRONTEND_PORT}" for host in ("127.0.0.1", "localhost"))
LOGGER = logging.getLogger(__name__)


def create_app(research_root: LocalPath | None = None, world_db: LocalPath | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage_error = None
        try:
            library = await asyncio.to_thread(Library, world_db)
        except (SQLAlchemyError, OSError):
            LOGGER.exception("Could not open the SQLite world library")
            library = await asyncio.to_thread(Library, None)
            storage_error = "The local world library could not be opened. The existing database was preserved."
        runtime = LivingWorld(library, storage_error=storage_error)
        app.state.living = runtime
        app.state.comparison = asyncio.Lock()
        app.state.research = Research(research_root or ROOT / "experiments/results/research", CHAMPION)
        task = None
        try:
            await runtime.submit(runtime.boot)
            task = asyncio.create_task(runtime.run())
            yield
        finally:
            try:
                if task is not None:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
            finally:
                await asyncio.gather(runtime.close(), asyncio.to_thread(app.state.research.close))

    app = FastAPI(title="EvolutionX", version="1.0.0", lifespan=lifespan)
    app.include_router(routes(ORIGINS))
    app.add_middleware(
        CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "snapshot_hz": SNAPSHOT_HZ}

    @app.get("/api/presets")
    async def presets():
        return {"presets": PRESETS, "champion_available": CHAMPION.is_file()}

    @app.get("/api/world")
    async def get_world():
        return app.state.living.frame

    async def library_call(function, *args):
        if app.state.living.storage_error and function != app.state.living.analytics:
            raise HTTPException(503, app.state.living.storage_error)
        try:
            return await app.state.living.submit(function, *args)
        except KeyError as error:
            raise HTTPException(404, "This saved world does not exist.") from error
        except (DamagedWorld, StaleWorld) as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except (SQLAlchemyError, OSError) as error:
            raise HTTPException(503, "The local world library is unavailable.") from error

    @app.get("/api/worlds")
    async def saved_worlds():
        return await library_call(app.state.living.library.listing)

    @app.get("/api/world/analytics")
    async def ecology_analytics(epoch: Annotated[int, Query(ge=1)]):
        return await library_call(app.state.living.analytics, epoch)

    @app.post("/api/worlds/save")
    async def save_world(request: SaveRequest):
        return await library_call(app.state.living.save, request.epoch, request.name)

    @app.get("/api/worlds/{key}/export")
    async def export_world(key: str):
        payload = await library_call(app.state.living.library.export, key)
        return Response(payload, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="world-{key}.json"'})

    @app.post("/api/worlds/import", status_code=201)
    async def import_world(request: Request):
        payload = bytearray()
        async for fragment in request.stream():
            if len(payload) + len(fragment) > MAX_BYTES:
                raise HTTPException(413, "World snapshot exceeds the local storage limit")
            payload.extend(fragment)
        return await library_call(app.state.living.library.import_world, bytes(payload))

    @app.post("/api/worlds/compare")
    async def compare_worlds(settings: BranchRequest):
        if app.state.comparison.locked():
            raise HTTPException(409, "Another branch comparison is already running")
        async with app.state.comparison:
            _, saved_at, recovered, (world, _, _, _) = await library_call(
                app.state.living.library.load, settings.world_id)
            try:
                study = await asyncio.to_thread(compare, world, settings)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            return {**study, "saved_at": saved_at, "recovered": recovered}

    @app.post("/api/worlds/{key}/resume")
    async def resume_world(key: str):
        return await library_call(app.state.living.resume, key)

    @app.post("/api/worlds/{key}/rename")
    async def rename_world(key: str, request: RenameRequest):
        return await library_call(app.state.living.rename, key, request.name)

    @app.post("/api/worlds/{key}/duplicate", status_code=201)
    async def duplicate_world(key: str):
        return await library_call(app.state.living.library.duplicate, key, None)

    @app.delete("/api/worlds/{key}")
    async def delete_world(key: str):
        return await library_call(app.state.living.delete, key)

    @app.get("/api/world-settings")
    async def get_settings():
        return await library_call(app.state.living.library.settings)

    @app.post("/api/world-settings")
    async def set_settings(request: LibrarySettings):
        return await library_call(app.state.living.set_autosave, request.autosave)

    @app.post("/api/world", status_code=201)
    async def new_world(request: WorldRequest):
        try:
            return await app.state.living.submit(app.state.living.initialize, request)
        except FileNotFoundError as error:
            raise HTTPException(409, "The saved champion model is unavailable.") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/world/command")
    async def command(request: WorldCommand):
        try:
            return await app.state.living.submit(app.state.living.command, request)
        except (StaleWorld, FileNotFoundError) as error:
            raise HTTPException(409, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "This creature is no longer active.") from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/world/creatures/{creature_id}")
    async def inspect(creature_id: Annotated[int, Path(ge=1)], epoch: Annotated[int, Query(ge=1)]):
        try:
            return await app.state.living.submit(app.state.living.inspect, creature_id, epoch)
        except StaleWorld as error:
            raise HTTPException(409, str(error)) from error
        except KeyError as error:
            raise HTTPException(404, "This creature is no longer active.") from error

    @app.websocket("/ws/world")
    async def stream(socket: WebSocket):
        origin = socket.headers.get("origin")
        if origin is not None and origin not in ORIGINS:
            await socket.close(code=1008)
            return
        await socket.accept()
        received = asyncio.create_task(socket.receive())
        revision = -1
        try:
            while True:
                frame = app.state.living.frame
                if frame["revision"] != revision:
                    await socket.send_json(frame)
                    revision = frame["revision"]
                done, _ = await asyncio.wait({received}, timeout=1 / SNAPSHOT_HZ)
                if done:
                    message = received.result()
                    if message["type"] == "websocket.disconnect":
                        return
                    await socket.close(code=1008)
                    return
        except WebSocketDisconnect:
            pass
        finally:
            received.cancel()
            with suppress(asyncio.CancelledError):
                await received

    return app


app = create_app(
    research_root=LocalPath(environ.get("EVOLUTIONX_RESEARCH_ROOT", ROOT / "experiments/results/research")),
    world_db=LocalPath(environ.get("EVOLUTIONX_WORLD_DB", ROOT / "data/worlds.sqlite3")),
)
