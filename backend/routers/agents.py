"""Community agent submissions (SPEC 06.4, 09.1, P9-6).

A submission zip holds agent.py, manifest.json, requirements.txt and optionally
model.pt. It is stored under data/agents/<id>/, validated in the sandbox (10 hands
against random opponents) and, if it passes, joins the arena at rating 1500.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import threading
import zipfile
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, BinaryIO

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from sqlalchemy import func, select

from backend.config import DATA_DIR
from backend.db import session_factory
from backend.deps import PageParam, SessionDep, UserDep
from backend.models import Agent, EloHistory, User, new_id
from backend.security_middleware import clean_text

router = APIRouter(prefix="/agents", tags=["agents"])
log = logging.getLogger("maijong.agents")

MAX_ZIP_BYTES = 200 * 1024 * 1024  # the upload itself, and again what it unpacks to
MAX_TEXT_BYTES = 1024 * 1024  # manifest.json and requirements.txt are read into memory
ALLOWED_FILES = {"agent.py", "manifest.json", "requirements.txt", "model.pt"}
ALLOWED_REQUIREMENTS = {"torch", "numpy"}


def agents_dir() -> Path:
    return DATA_DIR / "agents"


def agent_out(a: Agent, owner: str | None = None) -> dict[str, Any]:
    return {
        "id": a.id, "name": a.name, "version": a.version, "elo": round(a.elo, 1),
        "games_played": a.games_played, "status": a.status, "owner": owner,
        "owner_id": a.owner_id, "description": a.manifest.get("description", ""),
        "validation": a.manifest.get("validation"), "model_sha256": a.model_sha256,
        "created_at": a.created_at.isoformat(),
    }


def _chunks(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> Iterator[bytes]:
    """The unpacked file piece by piece, stopping at `limit`: declared sizes can lie."""
    try:
        with z.open(info) as src:
            while chunk := src.read(1024 * 1024):
                limit -= len(chunk)
                if limit < 0:
                    raise HTTPException(413, "submission larger than 200 MB")
                yield chunk
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as e:
        raise HTTPException(422, "the zip file is damaged") from e


def _read_text(z: zipfile.ZipFile, name: str) -> str:
    info = z.getinfo(name)
    if info.file_size > MAX_TEXT_BYTES:
        raise HTTPException(422, f"{name} is too large")
    try:
        return b"".join(_chunks(z, info, MAX_TEXT_BYTES)).decode()
    except UnicodeDecodeError as e:
        raise HTTPException(422, f"{name} is not UTF-8 text") from e


def _read_manifest(z: zipfile.ZipFile) -> dict[str, Any]:
    text = _read_text(z, "manifest.json")
    try:
        manifest = json.loads(text)
        json.dumps(manifest, ensure_ascii=False).encode()  # lone surrogates cannot be stored
    except (ValueError, RecursionError) as e:
        raise HTTPException(422, "manifest.json is not valid JSON") from e
    if not isinstance(manifest, dict) or \
            not all(isinstance(manifest.get(k), str) and clean_text(manifest[k])
                    for k in ("agent_class", "name")):
        raise HTTPException(422, "manifest needs agent_class and name")
    # only the author's own fields: "house" and the like are the platform's, and a house
    # agent runs inside the server instead of the sandbox
    keep = {k: clean_text(str(manifest[k]), 2000) for k in
            ("agent_class", "name", "sdk_version", "model_path", "description")
            if manifest.get(k) is not None}
    return {**keep, "name": keep["name"][:100]}


def _check_zip(file: BinaryIO) -> tuple[dict[str, Any], zipfile.ZipFile]:
    if file.seek(0, 2) > MAX_ZIP_BYTES:
        raise HTTPException(413, "submission larger than 200 MB")
    try:
        z = zipfile.ZipFile(file)
    except (zipfile.BadZipFile, NotImplementedError, ValueError) as e:
        raise HTTPException(422, "not a zip file") from e
    infos = z.infolist()
    names = {i.filename for i in infos}
    if not {"agent.py", "manifest.json"} <= names:
        raise HTTPException(422, "submission needs agent.py and manifest.json")
    if names - ALLOWED_FILES:
        raise HTTPException(422, f"unexpected files: {sorted(names - ALLOWED_FILES)}")
    if len(infos) != len(names):
        raise HTTPException(422, "the zip file is damaged")  # the same name twice
    if any(i.flag_bits & 0x1 for i in infos):
        raise HTTPException(422, "encrypted zip files are not supported")
    if any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in infos):
        # bzip2 and LZMA are unpacked without a bound on the memory they take
        raise HTTPException(422, "the zip file must use normal (deflate) compression")
    if sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
        raise HTTPException(413, "submission larger than 200 MB")
    manifest = _read_manifest(z)
    if "requirements.txt" in names:
        for line in _read_text(z, "requirements.txt").splitlines():
            pkg = line.split("=")[0].split("<")[0].split(">")[0].strip().lower()
            if pkg and not pkg.startswith("#") and pkg not in ALLOWED_REQUIREMENTS:
                raise HTTPException(422, f"requirement {pkg!r} is not allowed")
    return manifest, z


def _unpack(z: zipfile.ZipFile, directory: Path) -> str | None:
    """Write the files out, never more than the limit in total; returns model.pt's SHA-256."""
    left = MAX_ZIP_BYTES
    model: str | None = None
    for info in z.infolist():
        digest = hashlib.sha256()
        with (directory / info.filename).open("wb") as out:
            for chunk in _chunks(z, info, left):
                left -= len(chunk)
                digest.update(chunk)
                out.write(chunk)
        if info.filename == "model.pt":
            model = digest.hexdigest()
    return model


def _validate_later(agent_id: str, directory: Path) -> None:
    def run() -> None:
        from maijong_sdk.validation import validate_submission

        try:
            report = validate_submission(directory, games=10)
        except Exception as e:  # never leave a submission stuck in PENDING
            report = {"passed": False, "errors": [f"{type(e).__name__}: {e}"]}
        with session_factory()() as db:
            a = db.get(Agent, agent_id)
            if a is None:
                return
            a.status = "ACTIVE" if report["passed"] else "REJECTED"
            a.manifest = {**a.manifest, "validation": report}
            db.commit()

    threading.Thread(target=run, daemon=True).start()


@router.post("/submit", status_code=status.HTTP_201_CREATED)
def submit(file: Annotated[UploadFile, File()], db: SessionDep, user: UserDep
           ) -> dict[str, Any]:
    # the upload is already spooled to disk; it is copied and unpacked in pieces
    manifest, z = _check_zip(file.file)
    agent_id = new_id()
    directory = agents_dir() / agent_id
    directory.mkdir(parents=True)
    try:
        sha256 = _unpack(z, directory)
        file.file.seek(0)
        with (directory / "submission.zip").open("wb") as out:
            shutil.copyfileobj(file.file, out)
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    name = manifest["name"]
    version = (db.scalar(select(func.max(Agent.version)).where(
        Agent.owner_id == user.id, Agent.name == name)) or 0) + 1
    agent = Agent(id=agent_id, owner_id=user.id, name=name, version=version, manifest=manifest,
                  status="PENDING", model_sha256=sha256, submission_path=str(directory))
    db.add(agent)
    db.commit()
    _validate_later(agent.id, directory)
    return agent_out(agent, user.username)


@router.get("")
def list_agents(db: SessionDep, page: PageParam = 1, sort: str = "elo", status_: str = "ACTIVE",
                limit: int = 50) -> list[dict[str, Any]]:
    order = Agent.elo.desc() if sort == "elo" else Agent.created_at.desc()
    q = select(Agent, User.username).join(User, User.id == Agent.owner_id, isouter=True)
    if status_ != "ALL":
        q = q.where(Agent.status == status_)
    limit = max(1, min(100, limit))
    rows = db.execute(q.order_by(order).offset((max(1, page) - 1) * limit).limit(limit)).all()
    return [agent_out(a, owner) for a, owner in rows]


@router.get("/{agent_id}")
def get_agent(agent_id: str, db: SessionDep) -> dict[str, Any]:
    a = db.get(Agent, agent_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
    owner = db.get(User, a.owner_id) if a.owner_id else None
    history = db.scalars(select(EloHistory).where(EloHistory.agent_id == agent_id)
                         .order_by(EloHistory.recorded_at)).all()
    return {**agent_out(a, owner.username if owner else None),
            "elo_history": [{"elo": h.elo_after, "placement": h.placement,
                             "at": h.recorded_at.isoformat()} for h in history]}


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: str, db: SessionDep, user: UserDep) -> None:
    a = db.get(Agent, agent_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "agent not found")
    if a.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not your agent")
    a.status = "DELETED"
    db.commit()
    if a.submission_path:
        shutil.rmtree(a.submission_path, ignore_errors=True)
