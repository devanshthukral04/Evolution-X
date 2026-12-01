# EvolutionX development rules

- Follow the milestone order and acceptance criteria in docs/ROADMAP.md. Milestone 6 is the final implementation milestone. Keep additional scope subject to user review.
- Keep Python authoritative for world state. The simulation must run headlessly. Policies receive observations and return actions through the same interface in the Living World and Training Lab.
- Advance the simulation in fixed ticks with explicit seeds, stable iteration order, and no wall-clock reads in world mechanics. Keep rendering and network timing outside the simulation.
- Keep runtime data, local virtual environments, and generated outputs out of source control. Create modules when they have an implemented responsibility.
- Label random and heuristic agents as baselines. Evaluate learned agents on held-out scenarios and report measured results.
- Use the versioned portable genome and shared simulation rules for Lab evaluation and the Living World. Keep NEAT-Python's generation loop in the Lab and the per-world innovation registry in continuous evolution.
- Keep policy evaluation and encounter ordering reproducible. Sample collision and feeding priority from the world's dedicated seeded stream.
- Use bounded configuration values and stable IDs. Keep persistence formats versioned and validate imports as data.
- Test each milestone through its normal entry point. Document commands, verified results, and limitations in the roadmap.
- Keep the browser renderer free of simulation decisions. Use authoritative frames and actual inspection data. Keep unsupported configurations and tools visibly unavailable.
- Preserve legacy genome behavior when evolving the shared schema. Treat simulated communication, predation, and migration counts as observations of mechanisms, and reserve claims about cooperation for controlled evidence.
- Use Windows-compatible spawn workers for research. Save generation boundaries as validated data and keep training seeds separate from held-out seeds. Analyze intervention differences by matching seeds.
- Keep live-world persistence on the owner thread. Preserve RNGs, ordered entities, innovation IDs, and physiological counters when evolving the snapshot format. Store local SQLite and research runtime files outside source control.
- Use a fixed background colony for focal-agent comparisons. Retain the legacy protocol identifier when reusing an earlier experiment, and record interventions and raw measurements.

Install Python dependencies only in the root `.venv` from the pinned `backend/requirements.txt`. From the repository root, run `.\.venv\Scripts\python.exe -m pytest -c backend/pyproject.toml` and use the [simulation and training commands](docs/ALGORITHMS.md#headless-simulation) to run the neural world, train models, and evaluate them.
