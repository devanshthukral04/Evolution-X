import asyncio
from contextlib import suppress
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response

from ..schemas.research import ChampionImport, ExperimentSettings, LabSettings
from ..services.research import Conflict, read_json
from ..services.living import StaleWorld


Kind = Literal["lab", "experiments"]


def safe(call, *args):
    try:
        return call(*args)
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    except (FileNotFoundError, KeyError) as error:
        raise HTTPException(404, "Research artifact unavailable") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def routes(origins):
    router = APIRouter()

    @router.post("/api/lab", status_code=202)
    def start_lab(request: Request, settings: LabSettings):
        return safe(request.app.state.research.start, "lab", settings)

    @router.post("/api/experiments", status_code=202)
    def start_experiment(request: Request, settings: ExperimentSettings):
        return safe(request.app.state.research.start, "experiments", settings)

    @router.get("/api/research/{kind}")
    def jobs(request: Request, kind: Kind):
        return safe(request.app.state.research.listing, kind)

    @router.get("/api/research/{kind}/{key}")
    def state(request: Request, kind: Kind, key: str):
        return safe(request.app.state.research.state, kind, key)

    @router.post("/api/research/{kind}/{key}/{command}")
    def control(request: Request, kind: Kind, key: str, command: Literal["pause", "resume", "stop"]):
        return safe(request.app.state.research.control, kind, key, command)

    @router.delete("/api/research/{kind}/{key}")
    def delete_job(request: Request, kind: Kind, key: str):
        return safe(request.app.state.research.delete, kind, key)

    @router.post("/api/research/configuration/{kind}")
    def validate_configuration(kind: Kind, document: dict):
        schema = LabSettings if kind == "lab" else ExperimentSettings
        return safe(schema.model_validate, document.get("settings", document))

    @router.get("/api/research/{kind}/{key}/configuration")
    def export_configuration(request: Request, kind: Kind, key: str):
        data = safe(request.app.state.research.state, kind, key)
        safe(request.app.state.research.record_export, kind, key, "configuration")
        return JSONResponse(data["settings"], headers={"Content-Disposition": f'attachment; filename="{key}-configuration.json"'})

    @router.get("/api/research/{kind}/{key}/results")
    def results(request: Request, kind: Kind, key: str, download: bool = False):
        data = safe(request.app.state.research.result, kind, key)
        if download:
            safe(request.app.state.research.record_export, kind, key, "json")
        headers = {"Content-Disposition": f'attachment; filename="{key}.json"'} if download else None
        return JSONResponse(data, headers=headers)

    @router.get("/api/research/{kind}/{key}/csv")
    def csv(request: Request, kind: Kind, key: str):
        data = safe(request.app.state.research.export_csv, kind, key)
        safe(request.app.state.research.record_export, kind, key, "csv")
        return Response(data, media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{key}.csv"'})

    @router.get("/api/lab/{key}/generations/{generation}")
    def generation(request: Request, key: str, generation: int):
        folder = safe(request.app.state.research.folder, "lab", key)
        return safe(read_json, folder / "generations" / f"{generation:03}.json")

    @router.get("/api/champions")
    def champions(request: Request):
        return safe(request.app.state.research.champions)

    @router.post("/api/champions", status_code=201)
    def import_champion(request: Request, body: ChampionImport):
        return safe(request.app.state.research.import_genome, body)

    @router.get("/api/champions/{key}")
    def champion(request: Request, key: str, download: bool = False):
        genome = safe(request.app.state.research.genome, key)
        headers = {"Content-Disposition": f'attachment; filename="champion-{key}.json"'} if download else None
        return JSONResponse(genome.to_dict(), headers=headers)

    @router.delete("/api/champions/{key}")
    def delete_champion(request: Request, key: str):
        return safe(request.app.state.research.delete, "champions", key)

    @router.get("/api/champions/{key}/evaluations")
    def evaluations(request: Request, key: str):
        return safe(request.app.state.research.evaluations, key)

    @router.post("/api/champions/{key}/evaluate", status_code=202)
    def evaluate(request: Request, key: str):
        return safe(request.app.state.research.evaluate_champion, key)

    @router.post("/api/champions/{key}/transfer", status_code=201)
    async def transfer(request: Request, key: str):
        genome = await asyncio.to_thread(safe, request.app.state.research.genome, key)
        living = request.app.state.living
        try:
            return await living.submit(living.transfer, genome)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @router.post("/api/world/creatures/{creature_id}/library", status_code=201)
    async def save_creature(request: Request, creature_id: int, epoch: int):
        living = request.app.state.living
        try:
            genome = await living.submit(living.export_creature, creature_id, epoch)
        except StaleWorld as error:
            raise HTTPException(409, str(error)) from error
        except (KeyError, ValueError) as error:
            raise HTTPException(404, "Portable organism unavailable") from error
        body = ChampionImport(name=f"Living World organism #{creature_id}", genome=genome.to_dict())
        return await asyncio.to_thread(request.app.state.research.import_genome, body)

    @router.websocket("/ws/research/{kind}/{key}")
    async def stream(socket: WebSocket, kind: Kind, key: str):
        origin = socket.headers.get("origin")
        if origin is not None and origin not in origins:
            await socket.close(1008)
            return
        await socket.accept()
        receive = asyncio.create_task(socket.receive())
        previous = None
        try:
            while True:
                state = await asyncio.to_thread(socket.app.state.research.state, kind, key)
                signature = (state["revision"], state["status"])
                if signature != previous:
                    await socket.send_json(state)
                    previous = signature
                if state["status"] == "completed":
                    await socket.close(1000)
                    return
                ready, _ = await asyncio.wait({receive}, timeout=0.25)
                if ready:
                    if receive.result()["type"] != "websocket.disconnect":
                        await socket.close(1008)
                    return
        except WebSocketDisconnect:
            pass
        except (FileNotFoundError, KeyError):
            await socket.close(1008)
        finally:
            receive.cancel()
            with suppress(asyncio.CancelledError):
                await receive

    return router
