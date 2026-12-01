"""Measure process memory and fixed-tick stability during an extended Windows world run."""

import argparse
import ctypes
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from ctypes import wintypes

from backend.app.schemas.living import WorldRequest
from backend.app.services.library import Library
from backend.app.services.living import LivingWorld
from backend.app.training.checkpoints import write_json


class ProcessMemory(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in ("peak_ws", "working_set", "peak_paged", "paged",
                                            "peak_non_paged", "non_paged", "pagefile", "peak_pagefile", "private")
    ]


def memory() -> dict:
    readings = ProcessMemory()
    readings.size = ctypes.sizeof(readings)
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    process = ctypes.windll.kernel32.GetCurrentProcess()
    measure = ctypes.windll.psapi.GetProcessMemoryInfo
    measure.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD)
    if not measure(process, ctypes.byref(readings), readings.size):
        raise OSError("Could not read Windows process memory")
    return {"working_set_mib": readings.working_set / 2**20, "private_mib": readings.private / 2**20}


def check(seconds: int) -> dict:
    with TemporaryDirectory() as directory:
        runtime = LivingWorld(Library(Path(directory) / "worlds.sqlite3"))
        try:
            runtime.initialize(WorldRequest(name="Stability verification", population=100, food=360,
                                            predators=0, metabolism=0.22, extinction="resilience", playing=False))
            world = runtime.world
            world.config = replace(world.config, max_age_ticks=30 * 600)
            step = 1 / world.config.tick_hz
            readings = []
            started = perf_counter()

            def sample():
                readings.append({"wall_seconds": perf_counter() - started, **world.metrics(), **memory()})

            sample()
            next_sample, next_save = 15, 30
            saves = 0
            while (elapsed := perf_counter() - started) < seconds:
                due = int(elapsed / step) - world.tick
                if due > 0:
                    world.step(min(8, due))
                    runtime.handle_extinction()
                else:
                    sleep(min(0.01, step / 2))
                if elapsed >= next_sample:
                    sample()
                    next_sample += 15
                if elapsed >= next_save:
                    runtime.save(runtime.epoch)
                    saves += 1
                    next_save += 30
            sample()
            runtime.save(runtime.epoch)
            _, _, _, (restored, _, _, _) = runtime.library.load(runtime.saved_id)
            if restored.render_state() != world.render_state():
                raise RuntimeError("Final restored world differs from the saved world")
            return {"wall_seconds": perf_counter() - started, "ticks": world.tick,
                    "samples": readings, "periodic_saves": saves, "final_restore_matches": True}
        finally:
            runtime.worker.shutdown()
            runtime.library.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=120, choices=range(30, 601), metavar="30–600")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check(args.seconds)
    write_json(args.output, report)
    print(f"{report['wall_seconds']:.2f} s, {report['ticks']} ticks, restore verified")


if __name__ == "__main__":
    main()
