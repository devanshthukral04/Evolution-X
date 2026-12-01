from fastapi.testclient import TestClient

from backend.app.main import create_app


def test_catalog_validation_and_world_configuration():
    with TestClient(create_app()) as client:
        assert client.get("/api/health").json()["snapshot_hz"] == 12
        catalog = client.get("/api/presets").json()["presets"]
        assert len(catalog) == 6
        assert all(p["status"] == "available" for p in catalog)
        assert client.post("/api/world", json={"preset": "invalid"}).status_code == 422
        assert client.post("/api/world", json={"population": 301}).status_code == 422
        assert client.post("/api/world", json={"seed": True}).status_code == 422
        response = client.post("/api/world", json={
            "preset": "custom", "seed": 7, "population": 9, "food": 23, "playing": False,
        })
        state = response.json()
        assert response.status_code == 201
        assert state["metrics"]["population"] == len(state["creatures"]) == 9
        assert state["metrics"]["food"] == len(state["food"]) == 23
        assert state["metrics"]["tick"] == 0
        assert state["seed"] == 7
        assert client.get("/api/world").json() == state


def test_play_speed_pause_reset_and_epoch_validation():
    with TestClient(create_app()) as client:
        with client.websocket_connect("/ws/world") as stream:
            first = stream.receive_json()
            epoch = first["epoch"]
            control = lambda **body: client.post("/api/world/command", json={"epoch": epoch, **body})
            assert control(type="speed", value=True).status_code == 422
            assert control(type="speed", value=9).status_code == 422
            assert control(type="speed", value=2).json()["speed"] == 2
            assert control(type="play").json()["playing"]
            frame = stream.receive_json()
            while frame["metrics"]["tick"] == 0:
                frame = stream.receive_json()
            assert frame["playing"] and frame["speed"] == 2
            paused = control(type="pause").json()
            assert not paused["playing"]
            reset = control(type="reset").json()
            assert reset["epoch"] == epoch + 1
            assert reset["speed"] == 2
            assert reset["metrics"]["tick"] == 0
            assert reset["creatures"] == first["creatures"]
            assert control(type="play").status_code == 409


def test_inspection_reports_actual_neural_state_at_tick():
    with TestClient(create_app()) as client:
        frame = client.get("/api/world").json()
        epoch = frame["epoch"]
        creature_id = frame["creatures"][0]["id"]
        endpoint = f"/api/world/creatures/{creature_id}?epoch={epoch}"
        detail = client.get(endpoint).json()
        assert detail["last_action"] is None and detail["activations"] is None
        with client.websocket_connect("/ws/world") as stream:
            stream.receive_json()
            client.post("/api/world/command", json={"epoch": epoch, "type": "play"})
            frame = stream.receive_json()
            while frame["metrics"]["tick"] == 0:
                frame = stream.receive_json()
            detail = client.get(endpoint).json()
        assert detail["genome"]["version"] == 2
        assert detail["last_observation"] and detail["last_action"]
        assert detail["last_action"]["thrust"] == (detail["activations"]["0"] + 1) / 2
        assert client.get(f"/api/world/creatures/12345?epoch={epoch}").status_code == 404


def test_creator_commands_apply_authoritatively_and_validate_inputs():
    with TestClient(create_app()) as client:
        state = client.post("/api/world", json={
            "preset": "custom", "population": 1, "food": 0, "playing": False,
        }).json()
        assert len(state["ecosystem"]["regions"]) == 5
        epoch = state["epoch"]
        first = state["creatures"][0]

        def send(type_, expected=200, **fields):
            reply = client.post("/api/world/command", json={"epoch": epoch, "type": type_, **fields})
            assert reply.status_code == expected, reply.text
            return reply.json()

        state = send("food", x=20, y=20)
        assert state["metrics"]["food"] == 1
        state = send("obstacle", x=20, y=20, radius=3)
        assert state["metrics"]["food"] == 0 and len(state["obstacles"]) == 1
        assert not send("remove_obstacle", x=20, y=20)["obstacles"]
        assert send("spawn_predator", x=42, y=42)["metrics"]["ecology"]["predators"] == 1
        assert send("spawn", x=0, y=0, expected=422)
        assert send("clone", creature_id=first["id"])["metrics"]["population"] == 3
        assert send("infect", creature_id=first["id"])["metrics"]["ecology"]["infected"] == 1
        send("infect", creature_id=first["id"], expected=422)
        send("edit_traits", creature_id=first["id"], armor=1.19, tolerance=0.82)
        detail = client.get(f"/api/world/creatures/{first['id']}?epoch={epoch}").json()
        assert detail["origin"] == "edited" and detail["genome"]["traits"]["armor"] == 1.19
        state = send("event", kind="drought", region="genesis", seconds=2)
        assert state["ecosystem"]["hazards"][0]["kind"] == "drought"
        assert state["ecosystem"]["events"][-1]["source"] == "creator"
        send("event", kind="flood", region="invalid", expected=422)
        state = send("tune", region="luminous", temperature=30, nutrients=1.8)
        luminous = next(zone for zone in state["ecosystem"]["regions"] if zone["id"] == "luminous")
        assert luminous["temperature"] == 30 and luminous["nutrients"] == 1.8
        send("mutation", value=0.9)


def test_new_presets_have_real_predator_and_social_worlds():
    with TestClient(create_app()) as client:
        predator = client.post("/api/world", json={"preset": "predator", "playing": False}).json()
        social = client.post("/api/world", json={"preset": "social", "playing": False}).json()
        assert predator["metrics"]["ecology"]["predators"] > social["metrics"]["ecology"]["predators"]
        assert social["metrics"]["population"] > predator["metrics"]["population"]
