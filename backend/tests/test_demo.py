import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def run_demo(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "backend.app.simulation.demo", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=15,
    )


def test_cli_emits_reproducible_json_lines_through_the_final_tick():
    args = ("--seed", "7", "--ticks", "7", "--report-every", "3", "--creatures", "4")
    first = run_demo(*args)
    repeated = run_demo(*args)
    assert first.returncode == repeated.returncode == 0
    assert first.stdout == repeated.stdout
    observations = [json.loads(line) for line in first.stdout.splitlines()]
    assert [item["tick"] for item in observations] == [0, 3, 6, 7]
    assert all(item["policy"] == "random-action baseline" for item in observations)
    assert len({item["state_sha256"] for item in observations}) == len(observations)


def test_cli_rejects_invalid_arguments():
    result = run_demo("--report-every", "0")
    assert result.returncode == 2
    assert "--report-every" in result.stderr
