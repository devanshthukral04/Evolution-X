import json
import random
from time import monotonic, sleep

import neat
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.evolution.genome import Genome, NodeGene, Traits
from backend.app.schemas.research import Arena, LabSettings, Weights
from backend.app.training import run_checkpoint
from backend.app.training.research_worker import configure
from backend.app.training.statistics import describe
from backend.app.training.trials import fitness_components, score, trial


def wait_for(client, kind, key, predicate):
    deadline = monotonic() + 25
    while monotonic() < deadline:
        state = client.get(f"/api/research/{kind}/{key}").json()
        if state["status"] == "failed":
            pytest.fail(state.get("error"))
        if predicate(state):
            return state
        sleep(0.06)
    pytest.fail(f"Timed out waiting for {key}: {state}")


def test_fitness_uses_bounded_outcomes_and_never_scores_emissions_or_attempts():
    raw = dict(age_ticks=50, ticks=100, food=80, acquired=10, energy_spent=5, offspring=4,
               healthy_stress_ticks=25, occupied_cells=4, kills=1, emissions=1000, attack_attempts=100)
    parts = fitness_components(raw)
    assert parts == {"survival": 0.5, "food": 1, "efficiency": 2 / 3, "reproduction": 1,
                     "adaptation": 0.25, "exploration": 0.15, "predation": 1 / 3}
    assert score(parts, Weights()) == score(fitness_components({**raw, "emissions": 0, "attack_attempts": 0}), Weights())
    assert fitness_components({**raw, "acquired": 0, "energy_spent": 0})["efficiency"] == 0


def test_paired_profiles_replay_and_ablation_removes_emission():
    arena = Arena(population=5, focal="predator")
    paired = trial(671, 50, arena, Weights(), "random")
    assert paired == trial(671, 50, arena, Weights(), "random")
    genome = Genome(Traits(), tuple(NodeGene(key, 1 if key == 5 else 0) for key in range(6)), (), 2)
    emitting = trial(671, 50, arena, Weights(), "evolved", genome)
    absent = trial(671, 50, arena.model_copy(update={"communication": False}), Weights(), "evolved", genome)
    assert emitting["emissions"] > 0 and absent["emissions"] == 0
    assert describe([1, 2, 3]) == describe([1, 2, 3])
    assert describe([2])["ci95"] is None


def test_checkpoint_continuation_reconstructs_genomes_and_neat_counters_exactly():
    settings = LabSettings(population=8, generations=4, node_mutation=0.72, compatibility=0.8)
    previous = random.getstate()
    try:
        original = neat.Population(configure(settings), seed=settings.seed)

        def synthetic_scores(genomes, config):
            for key, genome in genomes:
                genome.fitness = sum(gene.weight for gene in genome.connections.values()) + key / 1000

        original.run(synthetic_scores, n=2)
        payload = json.loads(json.dumps(run_checkpoint.encode(original)))
        original.run(synthetic_scores, n=2)
        expected = run_checkpoint.encode(original)
        restored = run_checkpoint.decode(configure(settings), payload)
        restored.run(synthetic_scores, n=2)
        assert run_checkpoint.encode(restored) == expected
    finally:
        random.setstate(previous)


def test_windows_training_pause_stop_restart_stream_and_transfer(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        invalid = client.post("/api/lab", json={"workers": 7})
        assert invalid.status_code == 422
        started = client.post("/api/lab", json={
            "name": "Lifecycle", "population": 4, "generations": 2, "ticks": 50,
            "training_seeds": 1, "workers": 2, "checkpoint_interval": 1,
            "arena": {"population": 3, "predators": 0},
        })
        assert started.status_code == 202, started.text
        key = started.json()["id"]
        assert client.post(f"/api/research/lab/{key}/pause", json={}).json()["status"] == "paused"
        paused = wait_for(client, "lab", key, lambda state: state["can_restart"])
        assert paused["status"] == "paused"
        assert client.get("/api/health").status_code == 200
        with client.websocket_connect(f"/ws/research/lab/{key}") as stream:
            assert stream.receive_json()["status"] == "paused"
        assert client.post(f"/api/research/lab/{key}/stop", json={}).status_code == 200
        wait_for(client, "lab", key, lambda state: state["status"] == "stopped")
        assert client.post(f"/api/research/lab/{key}/resume", json={}).status_code == 200
        complete = wait_for(client, "lab", key, lambda state: state["status"] == "completed")
        assert len(complete["history"]) == 2 and complete["best"]["activations"]
        assert (tmp_path / "lab" / key / "checkpoints/generation-002.json").is_file()
        inputs = client.get(f"/api/lab/{key}/generations/1").json()
        assert len(inputs["individuals"]) == 4 and inputs["individuals"][0]["components"]
        transfer = client.post(f"/api/champions/{key}/transfer", json={})
        assert transfer.status_code == 201
        body = transfer.json()
        inspection = client.get(f"/api/world/creatures/{body['id']}?epoch={body['frame']['epoch']}").json()
        assert inspection["origin"] == "lab transfer"
        assert inspection["genome"]["version"] == 2
        assert [edge["weight"] for edge in inspection["genome"]["connections"]] == [
            edge["weight"] for edge in complete["best"]["genome"]["connections"]
        ]
    assert client.app.state.research.processes == {}


def test_experiment_exports_raw_seed_rows_and_paired_statistics(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        settings = {"seeds": [17, 29], "ticks": 24, "workers": 1, "arms": [
            {"label": "=Random", "policy": "random", "arena": {"population": 3, "predators": 0}},
            {"label": "Rule", "policy": "rule", "arena": {"population": 3, "predators": 0, "communication": False}},
        ]}
        assert client.post("/api/experiments", json={**settings, "seeds": [17, 17]}).status_code == 422
        key = client.post("/api/experiments", json=settings).json()["id"]
        wait_for(client, "experiments", key, lambda state: state["status"] == "completed")
        result = client.get(f"/api/research/experiments/{key}/results?download=true")
        assert "attachment" in result.headers["content-disposition"]
        data = result.json()
        assert [[row["seed"] for row in arm["rows"]] for arm in data["arms"]] == [[17, 29]] * 2
        assert data["summary"][1]["paired_fitness_delta"]["n"] == 2
        export = client.get(f"/api/research/experiments/{key}/csv")
        assert "component_predation" in export.text and "'=Random" in export.text


def test_library_import_rejects_invalid_models_and_round_trips_legacy(tmp_path):
    genome = Genome(Traits(), tuple(NodeGene(key, 0) for key in range(4)), ())
    with TestClient(create_app(tmp_path)) as client:
        assert client.post("/api/champions", json={"name": "Invalid", "genome": {"version": 9}}).status_code == 422
        item = client.post("/api/champions", json={"name": "Legacy", "genome": genome.to_dict()})
        assert item.status_code == 201
        key = item.json()["id"]
        download = client.get(f"/api/champions/{key}?download=true")
        assert "attachment" in download.headers["content-disposition"]
        assert download.json() == genome.to_dict()
        frame = client.get("/api/world").json()
        stored = client.post(f"/api/world/creatures/1/library?epoch={frame['epoch']}", json={})
        assert stored.status_code == 201
        assert stored.json()["version"] == 2
