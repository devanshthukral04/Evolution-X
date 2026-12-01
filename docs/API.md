# Local Living World API

FastAPI listens at `http://127.0.0.1:8000`. The web client served on port 3000 connects to it directly. Local origins on `127.0.0.1` and `localhost` are supported.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Server readiness and target snapshot frequency |
| GET | `/api/presets` | Available and scheduled configurations, plus champion availability |
| GET | `/api/world` | Latest authoritative simulation frame |
| POST | `/api/world` | Validate a configuration and initialize the active world |
| POST | `/api/world/command` | Play, pause, change speed, or reset the active world |
| GET | `/api/world/creatures/{id}?epoch={epoch}` | Living creature physiology, lineage, genome, actual inputs, outputs, and node activations |
| WebSocket | `/ws/world` | Initial frame and subsequent changed frames, with a target rate of up to 12 snapshots per second |

A world can begin with `{"preset":"genesis","seed":42,"playing":true}`. Available presets are `genesis`, `survival`, `predator`, `social`, `extreme`, and `custom`. Optional overrides include population from 1 to 300, food from 0 to 450, regeneration from 0 to 50, metabolism from 0.1 to 3, and predator founder fraction from 0 to 0.5. Founder stock can be `random` or `champion`. The saved Milestone 2 model is adapted to the extended interface at initialization.

Frame fields include dimensions, epoch, revision, playback state, seed, organism positions and traits, food and obstacles, and computed metrics. Each server-side reset or create increments the epoch. A command such as `{"epoch":1,"type":"speed","value":2}` identifies the world it acts on. Supported rates are 0.25×, 0.5×, 1×, 2×, and 4×. The server responds with 409 for a stale epoch and 422 for invalid input.

The stream uses the same snapshot format as the world endpoint. `snapshot_hz` reports the configured target, which defaults to 12 and can be set to 8–24 with `EVOLUTIONX_SNAPSHOT_HZ`. Playback and inspection use REST. Paused frames carry the latest state, and the stream publishes again when controls change. The renderer interpolates positions from the two most recent frames. Neural telemetry is absent before an organism's first evaluated tick.

Frames now include `ecosystem` with biome bounds, current and base conditions, season, active hazards, recent events, and sparse chemical concentrations. `species` contains active clusters, recent emergence and extinction events, and population samples. Inspection adds ecological role, infection status, lineage, and the provenance of creator-edited or cloned organisms.

Every Creator command includes the current `epoch`.

| Type | Additional fields |
| --- | --- |
| `spawn`, `spawn_predator`, `food`, `remove_obstacle` | `x`, `y` in world units |
| `obstacle` | `x`, `y`, optional `radius` from 2 to 24 |
| `event` | `kind` of `drought`, `flood`, or `toxic`, biome `region`, optional `seconds` and `intensity` |
| `tune` | Biome `region`, base `temperature` from −16 to 48, `nutrients` from 0 to 2 |
| `infect`, `clone` | `creature_id` |
| `edit_traits` | `creature_id`, `armor`, `tolerance` from 0.75 to 1.25 |
| `mutation` | Numeric `value` from 0 to 1 for weight and trait mutation probability |

## Research endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/lab` | Validate settings and start a background NEAT run |
| POST | `/api/experiments` | Validate arms and begin matched-seed evaluation |
| GET | `/api/research/{kind}` | List saved runs |
| GET | `/api/research/{kind}/{id}` | Current state, progress, and recorded data |
| POST | `/api/research/{kind}/{id}/{command}` | Pause, resume, or stop |
| GET | `/api/research/{kind}/{id}/results` | Raw results and statistics in JSON, with optional download |
| GET | `/api/research/{kind}/{id}/csv` | Download raw per-seed outcome rows and fitness components |
| GET | `/api/lab/{id}/generations/{generation}` | Individual fitness and the raw episode data for a completed generation |
| WebSocket | `/ws/research/{kind}/{id}` | Job status and changed revisions |
| GET, POST | `/api/champions` | List or import portable genomes |
| GET | `/api/champions/{id}` | Inspect or download the genome |
| GET | `/api/champions/{id}/evaluations` | Recorded held-out assessments and experiments |
| POST | `/api/champions/{id}/evaluate` | Launch a separate held-out assessment |
| POST | `/api/champions/{id}/transfer` | Introduce a champion into the live arena |
| POST | `/api/world/creatures/{id}/library?epoch={epoch}` | Save a live organism's genome to the library |

The research kind is `lab` or `experiments`. Resuming an interrupted Lab uses its latest generation checkpoint. Experiments require unique seeds and labels. Configurations are bounded and validated by the schemas exposed in OpenAPI.

## World library and snapshots

| Endpoint | Function |
| --- | --- |
| `GET /api/worlds` | List persistent world summaries |
| `POST /api/worlds/save` | Atomically save the current epoch, with optional world name |
| `POST /api/worlds/{id}/resume` | Restore the latest intact snapshot and publish a new epoch |
| `POST /api/worlds/{id}/rename` | Rename the library record |
| `POST /api/worlds/{id}/duplicate` | Create an independent copy from the latest intact snapshot |
| `GET /api/worlds/{id}/export` | Download a data-only snapshot with its world settings |
| `POST /api/worlds/import` | Validate raw JSON and add a new library entry |
| `DELETE /api/worlds/{id}` | Remove a saved world and all retained snapshots |
| `POST /api/worlds/compare` | Replay two bounded alternatives with matched starting RNG and state |
| `GET`, `POST /api/world-settings` | Read or choose the real-time autosave interval |
| `GET /api/world/analytics?epoch=…` | Read trait distributions, sampled genetic distance, and natural mutation records |

`/api/world` and `/ws/world` include a `persistence` object with the last successful save timestamp, current saved ID, dirty flag, and recovery status. A failed restoration returns HTTP 409 while leaving existing worlds and database records intact. World imports accept at most 48 MiB. Branch comparisons take 10–120 ticks and leave the active world untouched.

`POST /api/research/configuration/{kind}` validates settings from a standalone configuration or a result document. `GET /api/research/{kind}/{id}/configuration` exports settings. `DELETE /api/research/{kind}/{id}` removes an inactive run. `DELETE /api/champions/{id}` removes an imported or captured library genome. Download metadata is recorded alongside run artifacts.
