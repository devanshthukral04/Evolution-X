"""SQLite library with atomic commits and a retained history of verified snapshots."""

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import ForeignKey, LargeBinary, String, create_engine, delete, event, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

from ..schemas.living import WorldRequest
from ..simulation import snapshot


LOGGER = logging.getLogger(__name__)
RETAIN = 4


class Base(DeclarativeBase):
    pass


class SavedWorld(Base):
    __tablename__ = "worlds"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    preset: Mapped[str] = mapped_column(String(24))
    created: Mapped[str]
    modified: Mapped[str]
    tick: Mapped[int]
    elapsed: Mapped[float]
    population: Mapped[int]


class Snapshot(Base):
    __tablename__ = "world_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    world_id: Mapped[str] = mapped_column(ForeignKey("worlds.id", ondelete="CASCADE"), index=True)
    version: Mapped[int]
    saved_at: Mapped[str]
    digest: Mapped[str] = mapped_column(String(64))
    payload: Mapped[bytes] = mapped_column(LargeBinary)


class Preferences(Base):
    __tablename__ = "world_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    autosave: Mapped[int]
    active_id: Mapped[str | None] = mapped_column(ForeignKey("worlds.id", ondelete="SET NULL"))


class DamagedWorld(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _summary(row: SavedWorld) -> dict:
    return {key: getattr(row, key) for key in ("id", "name", "preset", "created", "modified", "tick", "elapsed", "population")}


def _nonfinite(value: str):
    raise ValueError(f"Invalid numeric token {value}")


def import_snapshot(payload: bytes):
    if len(payload) > snapshot.MAX_BYTES:
        raise DamagedWorld("World snapshot exceeds the local storage limit")
    try:
        data = json.loads(payload, parse_constant=_nonfinite)
        digest = data.pop("sha256", None)
        if digest is not None and digest != hashlib.sha256(snapshot.encode(data)).hexdigest():
            raise ValueError("Invalid portable snapshot checksum")
        request = WorldRequest.model_validate(data["request"])
        speed = data["speed"]
        if type(speed) not in (int, float) or speed not in (0.25, 0.5, 1, 2, 4):
            raise ValueError("Invalid playback speed")
        interventions = data.get("interventions", [])
        if not isinstance(interventions, list) or len(interventions) > 100 or any(
            row["mode"] not in ("resilience", "recovery", "experiment") or type(row["tick"]) is not int
            or not isinstance(row["detail"], str) or len(row["detail"]) > 200 for row in interventions
        ):
            raise ValueError("Invalid intervention history")
        return snapshot.restore(data["world"]), request, speed, interventions
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        raise DamagedWorld("Snapshot data is incompatible or corrupt") from exc


def _decode(saved: Snapshot):
    if saved.version != snapshot.VERSION:
        raise DamagedWorld("Unsupported snapshot version")
    if hashlib.sha256(saved.payload).hexdigest() != saved.digest:
        raise DamagedWorld("Snapshot failed its integrity check")
    return import_snapshot(saved.payload)


class Library:
    def __init__(self, path: Path | None):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout": 5})
        else:
            self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

        @event.listens_for(self.engine, "connect")
        def configure(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if path:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=FULL")
            cursor.close()

        Base.metadata.create_all(self.engine)
        with Session(self.engine) as session, session.begin():
            if session.get(Preferences, 1) is None:
                session.add(Preferences(id=1, autosave=30))

    def settings(self, autosave: int | None = None) -> dict:
        with Session(self.engine) as session, session.begin():
            prefs = session.get(Preferences, 1)
            if autosave is not None:
                prefs.autosave = autosave
            return {"autosave": prefs.autosave, "active_id": prefs.active_id}

    def set_active(self, world_id: str | None) -> None:
        with Session(self.engine) as session, session.begin():
            session.get(Preferences, 1).active_id = world_id

    @staticmethod
    def _world(session: Session, key: str) -> SavedWorld:
        row = session.get(SavedWorld, key)
        if row is None:
            raise KeyError(key)
        return row

    @staticmethod
    def _snapshots(session: Session, key: str):
        return select(Snapshot).where(Snapshot.world_id == key).order_by(Snapshot.id.desc())

    def listing(self) -> list[dict]:
        with Session(self.engine) as session:
            return [_summary(row) for row in session.scalars(select(SavedWorld).order_by(
                SavedWorld.modified.desc(), SavedWorld.id)).all()]

    def save(self, key, name, world, request, playing, speed, interventions, *, activate=True) -> dict:
        payload = snapshot.encode({"world": snapshot.dump(world),
                                   "request": request.model_copy(update={"playing": playing}).model_dump(),
                                   "speed": speed, "interventions": interventions})
        timestamp = _now()
        with Session(self.engine) as session, session.begin():
            if key is None:
                if session.scalar(select(SavedWorld.id).offset(199).limit(1)) is not None:
                    raise ValueError("The world library supports up to 199 saved worlds")
                row = SavedWorld(id=uuid4().hex, name=name, preset=request.preset, created=timestamp)
                session.add(row)
            else:
                row = self._world(session, key)
                if name:
                    row.name = name
            row.modified, row.tick = timestamp, world.tick
            row.elapsed, row.population = world.tick * world.config.dt, world.metrics()["population"]
            session.flush()
            session.add(Snapshot(world_id=row.id, saved_at=timestamp, version=snapshot.VERSION,
                                 payload=payload, digest=hashlib.sha256(payload).hexdigest()))
            if activate:
                session.get(Preferences, 1).active_id = row.id
            session.flush()
            # Preserve all recent valid slots. A corrupt row never becomes a recovery source.
            old_ids = select(Snapshot.id).where(Snapshot.world_id == row.id).order_by(Snapshot.id.desc()).offset(RETAIN)
            session.execute(delete(Snapshot).where(Snapshot.id.in_(old_ids)))
            return _summary(row)

    def _valid_snapshot(self, session: Session, key: str, *, before_tick: int | None = None):
        if before_tick is None:
            latest = True
        else:
            latest = False
        for saved in session.scalars(self._snapshots(session, key)):
            try:
                restored = _decode(saved)
                if before_tick is None or (restored[0].tick < before_tick and restored[0].metrics()["population"]):
                    return saved, restored, not latest if before_tick is None else False
            except DamagedWorld:
                latest = False
                LOGGER.warning("World %s snapshot %s failed validation", key, saved.id)
        raise DamagedWorld("No compatible, intact snapshot is available for this world.")

    def load(self, key: str, *, before_tick: int | None = None):
        with Session(self.engine) as session:
            row = self._world(session, key)
            saved, restored, recovered = self._valid_snapshot(session, key, before_tick=before_tick)
            return _summary(row), saved.saved_at, recovered, restored

    def export(self, key: str) -> bytes:
        with Session(self.engine) as session:
            row = self._world(session, key)
            saved, _, _ = self._valid_snapshot(session, key)
            document = json.loads(saved.payload)
            document["request"]["name"] = row.name
            document["sha256"] = hashlib.sha256(snapshot.encode(document)).hexdigest()
            return snapshot.encode(document)

    def import_world(self, payload: bytes) -> dict:
        world, request, speed, interventions = import_snapshot(payload)
        if not world.ecosystem or world.config.width != 384 or world.config.height != 225:
            raise DamagedWorld("Only EvolutionX Living World snapshots are supported by the library")
        return self.save(None, request.name or "Imported ecosystem", world, request,
                         request.playing, speed, interventions, activate=False)

    def rename(self, key: str, name: str) -> dict:
        with Session(self.engine) as session, session.begin():
            row = self._world(session, key)
            row.name, row.modified = name, _now()
            return _summary(row)

    def duplicate(self, key: str, name: str | None) -> dict:
        with Session(self.engine) as session, session.begin():
            source = self._world(session, key)
            if session.scalar(select(SavedWorld.id).offset(199).limit(1)) is not None:
                raise ValueError("The world library supports up to 199 saved worlds")
            saved, restored, _ = self._valid_snapshot(session, key)
            world, request, _, _ = restored
            timestamp = _now()
            row = SavedWorld(id=uuid4().hex, name=name or f"{source.name[:73]} (copy)",
                             preset=request.preset, created=timestamp, modified=timestamp,
                             tick=world.tick, elapsed=world.tick * world.config.dt,
                             population=world.metrics()["population"])
            session.add(row)
            session.flush()
            session.add(Snapshot(world_id=row.id, saved_at=timestamp, version=saved.version,
                                 digest=saved.digest, payload=saved.payload))
            return _summary(row)

    def delete(self, key: str) -> None:
        with Session(self.engine) as session, session.begin():
            session.delete(self._world(session, key))

    def close(self) -> None:
        self.engine.dispose()
