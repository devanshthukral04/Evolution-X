import json

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.main import create_app
from backend.app.schemas.living import WorldRequest
from backend.app.services.library import Library, Snapshot
from backend.app.services.living import LivingWorld
from backend.app.simulation.snapshot import dump, encode, restore


def test_snapshot_continues_exactly_with_ecology_innovation_and_physiology():
    runtime = LivingWorld(Library(None))
    try:
        runtime.initialize(WorldRequest(preset="predator", population=18, food=45, playing=False))
        world = runtime.world
        world.ecosystem.trigger("flood", "genesis", 14, 0.53, "creator")
        world.ecosystem.tune("frozen", 9.2, 0.65)
        world.introduce_disease(2, source="creator")
        world.clone_creature(4)
        world.edit_traits(4, 0.84, 1.03)
        world.set_mutation_rate(0.58)
        world.ecosystem.field.emit(58, 81, 0.9)
        world.step(157)
        saved = restore(json.loads(encode(dump(world))))
        assert saved.inspect(4) == world.inspect(4)
        assert saved.render_state() == world.render_state()
        world.step(1300)
        saved.step(1300)
        assert encode(dump(saved)) == encode(dump(world))
    finally:
        runtime.library.close()
        runtime.worker.shutdown()


def test_world_library_crud_and_shutdown_restore_across_apps(tmp_path):
    db = tmp_path / "worlds.sqlite3"
    with TestClient(create_app(tmp_path / "research", db)) as client:
        created = client.post("/api/world", json={"name": " Thermal baseline ", "playing": False}).json()
        epoch = created["epoch"]
        response = client.post("/api/worlds/save", json={"epoch": epoch})
        assert response.status_code == 200
        key = response.json()["persistence"]["id"]
        assert client.get("/api/worlds").json()[0]["name"] == "Thermal baseline"
        assert client.post(f"/api/worlds/{key}/rename", json={"name": "Reference"}).json()["name"] == "Reference"
        blank = client.post(f"/api/worlds/{key}/rename", json={"name": "  "})
        assert blank.status_code == 422
        tuned = client.post("/api/world/command", json={
            "epoch": epoch, "type": "tune", "region": "frozen", "temperature": 14, "nutrients": 1.6,
        }).json()
        assert tuned["persistence"]["dirty"]
        copy = client.post(f"/api/worlds/{key}/duplicate").json()
        assert copy["name"] == "Reference (copy)"
        assert copy["id"] != key
        assert client.delete(f"/api/worlds/{copy['id']}").status_code == 200
        assert client.post(f"/api/worlds/{copy['id']}/resume").status_code == 404
    with TestClient(create_app(tmp_path / "research", db)) as client:
        frame = client.get("/api/world").json()
        assert frame["name"] == "Reference"
        assert frame["metrics"] == tuned["metrics"]
        assert frame["ecosystem"] == tuned["ecosystem"]
        assert frame["persistence"]["id"] == key
        assert not frame["playing"] and not frame["persistence"]["dirty"]
        with client.websocket_connect("/ws/world") as socket:
            assert socket.receive_json() == frame
        assert client.delete(f"/api/worlds/{key}").status_code == 200
        assert client.get("/api/world-settings").json()["active_id"] is None


def test_autosave_monotonic_schedule_and_disabled_state(tmp_path, monkeypatch):
    import asyncio
    time = [1000]
    monkeypatch.setattr("backend.app.services.living.monotonic", lambda: time[0])
    runtime = LivingWorld(Library(tmp_path / "worlds.sqlite3"))
    try:
        runtime.initialize(WorldRequest(playing=False, name="Autosave verification"))
        runtime.set_autosave(15)
        time[0] += 14
        runtime.autosave_if_due()
        assert not runtime.library.listing()
        time[0] += 1
        runtime.autosave_if_due()
        assert len(runtime.library.listing()) == 1
        runtime.set_autosave(0)
        runtime.world.step(4)
        runtime.dirty = True
        time[0] += 360
        runtime.autosave_if_due()
        assert runtime.library.listing()[0]["tick"] == 0
    finally:
        asyncio.run(runtime.close())


def test_corrupt_or_incompatible_snapshot_falls_back_without_overwriting(tmp_path):
    db = tmp_path / "worlds.sqlite3"
    with TestClient(create_app(tmp_path / "research", db)) as client:
        frame = client.post("/api/world", json={"playing": False, "preset": "custom", "food": 0}).json()
        initial = client.post("/api/worlds/save", json={"epoch": frame["epoch"]}).json()
        key = initial["persistence"]["id"]
        client.post("/api/world/command", json={"type": "food", "epoch": frame["epoch"], "x": 14, "y": 14})
        assert client.post("/api/worlds/save", json={"epoch": frame["epoch"]}).status_code == 200
    library = Library(db)
    with Session(library.engine) as session, session.begin():
        damaged = session.scalar(select(Snapshot).order_by(Snapshot.id.desc()))
        damaged.payload = b"damaged"
    library.close()
    with TestClient(create_app(tmp_path / "research", db)) as client:
        frame = client.get("/api/world").json()
        assert frame["persistence"]["recovered"]
        assert frame["persistence"]["id"] == key
        assert frame["metrics"]["food"] == 0
        assert frame["persistence"]["saved_at"] == initial["persistence"]["saved_at"]
    library = Library(db)
    with Session(library.engine) as session, session.begin():
        rows = list(session.scalars(select(Snapshot).order_by(Snapshot.id.desc())))
        assert len(rows) == 2 and rows[0].payload == b"damaged"
        rows[1].version = 999
    library.close()
    with TestClient(create_app(tmp_path / "research", db)) as client:
        assert "compatible" in client.get("/api/world").json()["persistence"]["error"]
        assert client.post(f"/api/worlds/{key}/resume").status_code == 409


def test_extinction_interventions_are_explicit_and_bounded(tmp_path):
    runtime = LivingWorld(Library(tmp_path / "worlds.sqlite3"))
    try:
        for mode in ("natural", "resilience", "recovery", "experiment"):
            frame = runtime.initialize(WorldRequest(population=2, playing=False, extinction=mode))
            if mode == "recovery":
                runtime.save(frame["epoch"])
            for creature in list(runtime.world._creatures.values()):
                runtime.world._remove(creature, "starvation")
            runtime.world.step(1)
            runtime.handle_extinction()
            assert bool(runtime.interventions) == (mode != "natural")
            if mode == "natural":
                assert runtime.world.metrics()["population"] == 0
            else:
                assert runtime.world.metrics()["population"] >= 2
    finally:
        runtime.library.close()
        runtime.worker.shutdown()


def test_research_history_export_metadata_and_archive_controls(tmp_path):
    from backend.app.evolution.mutation import InnovationRegistry, random_genome
    from backend.app.training.checkpoints import write_json
    from random import Random

    root = tmp_path / "research"
    run_id = "0123456789ab"
    state = {
        "id": run_id, "name": "Archived run", "status": "completed", "created": "2026-12-01T00:00:00Z",
        "generation": 5, "elapsed": 1, "settings": {"name": "Archived run", "generations": 5},
    }
    path = root / "lab" / run_id
    write_json(path / "state.json", state)
    genome = random_genome(Random(12), InnovationRegistry()).to_dict()
    with TestClient(create_app(root)) as client:
        assert client.post("/api/champions", json={"name": "Invalid", "genome": {}}).status_code == 422
        response = client.post("/api/champions", json={"name": "Genome", "genome": genome})
        assert response.status_code == 201
        key = response.json()["id"]
        imported = client.post("/api/research/configuration/lab", json={"settings": state["settings"]})
        assert imported.json()["generations"] == 5
        assert client.get(f"/api/research/lab/{run_id}/configuration").json() == state["settings"]
    with TestClient(create_app(root)) as client:
        assert client.get("/api/research/lab").json()[0]["id"] == run_id
        assert client.get(f"/api/champions/{key}").json() == genome
        assert json.loads((path / "exports.json").read_text())["configuration"]["count"] == 1
        assert client.delete(f"/api/champions/{key}").status_code == 200
        assert client.delete(f"/api/research/lab/{run_id}").status_code == 200
        assert client.get(f"/api/research/lab/{run_id}").status_code == 404


def test_world_file_round_trip_and_controlled_branches(tmp_path):
    with TestClient(create_app(tmp_path / "research", tmp_path / "worlds.sqlite3")) as client:
        frame = client.post("/api/world", json={"preset": "custom", "population": 5, "playing": False}).json()
        key = client.post("/api/worlds/save", json={"epoch": frame["epoch"]}).json()["persistence"]["id"]
        export = client.get(f"/api/worlds/{key}/export")
        assert export.is_success and "attachment" in export.headers["Content-Disposition"]
        imported = client.post("/api/worlds/import", content=export.content)
        assert imported.status_code == 201 and imported.json()["id"] != key
        assert client.get("/api/world-settings").json()["active_id"] == key
        malformed = export.json()
        malformed.pop("sha256")
        malformed["world"]["creatures"][0]["age_ticks"] = "invalid"
        bad = client.post("/api/worlds/import", content=json.dumps(malformed))
        assert bad.status_code == 409 and len(client.get("/api/worlds").json()) == 2
        unchanged = client.post("/api/worlds/compare", json={"world_id": key, "ticks": 13}).json()
        assert unchanged["reference"] == unchanged["alternative"]
        assert [row["metrics"]["tick"] for row in unchanged["reference"]] == [0, 10, 13]
        tuned = client.post("/api/worlds/compare", json={
            "world_id": key, "temperature": 17, "region": "frozen", "ticks": 10,
        }).json()
        left, right = tuned["reference"][0], tuned["alternative"][0]
        assert left["creatures"] == right["creatures"]
        assert right["regions"][0]["base_temperature"] == 17
        assert client.get("/api/world").json()["metrics"]["tick"] == 0


def test_corrupt_sqlite_file_is_preserved_and_world_starts(tmp_path):
    db = tmp_path / "worlds.sqlite3"
    contents = b"not a usable SQLite file"
    db.write_bytes(contents)
    with TestClient(create_app(tmp_path / "research", db)) as client:
        frame = client.get("/api/world").json()
        assert "could not be opened" in frame["persistence"]["error"]
        assert frame["persistence"]["autosave"] == 0
        assert client.get("/api/worlds").status_code == 503
        assert client.post("/api/worlds/save", json={"epoch": frame["epoch"]}).status_code == 503
    assert db.read_bytes() == contents
