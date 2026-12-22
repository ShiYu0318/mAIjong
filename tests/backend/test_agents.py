import io
import json
import time
import warnings
import zipfile
from pathlib import Path

from maijong_sdk.cli import pack

from tests.backend.conftest import auth, register

EXAMPLES = Path(__file__).resolve().parents[2] / "sdk" / "examples"


def test_submit_validate_list_delete(client, tmp_path, monkeypatch):
    monkeypatch.setattr("backend.routers.agents.agents_dir", lambda: tmp_path / "agents")
    token, _ = register(client)
    z = pack(f"{EXAMPLES / 'greedy_agent.py'}:MyGreedyAgent", None, "Greedy", "demo", None,
             tmp_path / "s.zip")
    files = {"file": ("submission.zip", z.read_bytes(), "application/zip")}
    assert client.post("/api/v1/agents/submit", files=files).status_code == 401
    r = client.post("/api/v1/agents/submit", files=files, headers=auth(token))
    assert r.status_code == 201, r.text
    agent = r.json()
    assert agent["status"] == "PENDING" and agent["version"] == 1
    deadline = time.time() + 120
    while time.time() < deadline:
        a = client.get(f"/api/v1/agents/{agent['id']}").json()
        if a["status"] != "PENDING":
            break
        time.sleep(0.5)
    assert a["status"] == "ACTIVE", a["validation"]
    assert any(x["id"] == agent["id"] for x in client.get("/api/v1/agents").json())
    again = client.post("/api/v1/agents/submit", files=files, headers=auth(token)).json()
    assert again["version"] == 2
    other, _ = register(client, "bob")
    assert client.delete(f"/api/v1/agents/{agent['id']}", headers=auth(other)).status_code == 403
    assert client.delete(f"/api/v1/agents/{agent['id']}", headers=auth(token)).status_code == 204


def test_bad_zip(client):
    token, _ = register(client)
    files = {"file": ("x.zip", b"not a zip", "application/zip")}
    assert client.post("/api/v1/agents/submit", files=files, headers=auth(token)).status_code == 422


def _submission(files, compression=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        for name, data in files:
            z.writestr(name, data)
    return buf.getvalue()


AGENT = ("agent.py", "class A: pass")
MANIFEST = ("manifest.json", json.dumps({"agent_class": "A", "name": "a"}))


def test_malformed_submissions_are_refused(client, tmp_path, monkeypatch):
    """#10: every broken or hostile package is a clean 4xx and leaves nothing on disk."""
    from backend.routers import agents

    root = tmp_path / "agents"
    monkeypatch.setattr(agents, "agents_dir", lambda: root)
    monkeypatch.setattr(agents, "MAX_ZIP_BYTES", 3_000_000)
    token, _ = register(client)
    good = _submission([AGENT, MANIFEST])
    encrypted = bytearray(good)
    encrypted[good.index(b"PK\x01\x02") + 8] |= 1  # flag bit 0 of the first central entry
    bomb = _submission([AGENT, MANIFEST, ("model.pt", bytes(4_000_000))])
    lying = bomb.replace((4_000_000).to_bytes(4, "little"), (1000).to_bytes(4, "little"))
    assert len(bomb) < 10_000 and lying != bomb
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # zipfile warns about the repeated name
        twice = _submission([AGENT, AGENT, MANIFEST])
    cases = {
        "array manifest": (_submission([AGENT, ("manifest.json", "[1]")]), 422),
        "null manifest": (_submission([AGENT, ("manifest.json", "null")]), 422),
        "deep manifest": (_submission([AGENT, ("manifest.json", "[" * 200_000)]), 422),
        "manifest name": (_submission([AGENT, ("manifest.json",
                                               '{"agent_class": "A", "name": ["x"]}')]), 422),
        "surrogate": (_submission([AGENT, ("manifest.json",
                                           '{"agent_class": "A", "name": "\\ud800"}')]), 422),
        "latin-1 requirements": (_submission([AGENT, MANIFEST,
                                              ("requirements.txt", b"numpy # caf\xe9")]), 422),
        "large manifest": (_submission([AGENT, ("manifest.json", " " * 2_000_000)]), 422),
        "encrypted": (bytes(encrypted), 422),
        "bzip2": (_submission([AGENT, MANIFEST], zipfile.ZIP_BZIP2), 422),
        "same name twice": (twice, 422),
        "bomb": (bomb, 413),
        "bomb with a false size": (lying, 422),
        "large upload": (bytes(3_000_001), 413),
    }
    for name, (raw, code) in cases.items():
        r = client.post("/api/v1/agents/submit", headers=auth(token),
                        files={"file": ("s.zip", raw, "application/zip")})
        assert r.status_code == code, (name, r.status_code, r.text)
        assert not root.exists() or not list(root.iterdir()), name


def test_unpacking_counts_what_it_really_writes(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException

    from backend.routers import agents

    monkeypatch.setattr(agents, "MAX_ZIP_BYTES", 1000)
    z = zipfile.ZipFile(io.BytesIO(_submission([("agent.py", bytes(600)),
                                                ("model.pt", bytes(600))])))
    with pytest.raises(HTTPException) as e:
        agents._unpack(z, tmp_path)
    assert e.value.status_code == 413


def test_a_manifest_cannot_claim_platform_fields(client, tmp_path, monkeypatch):
    """A "house" agent runs inside the server, so an uploaded manifest must not become one."""
    from backend.db import session_factory
    from backend.models import Agent
    from backend.routers import agents

    monkeypatch.setattr(agents, "agents_dir", lambda: tmp_path / "agents")
    monkeypatch.setattr(agents, "_validate_later", lambda *a: None)
    token, _ = register(client)
    raw = _submission([AGENT, ("manifest.json", json.dumps({
        "agent_class": "A", "name": "a", "house": "dqn:model.pt", "validation": {"passed": True},
        "description": "d"}))])
    r = client.post("/api/v1/agents/submit", headers=auth(token),
                    files={"file": ("s.zip", raw, "application/zip")})
    assert r.status_code == 201 and r.json()["validation"] is None
    with session_factory()() as db:
        row = db.get(Agent, r.json()["id"])
        assert row.manifest == {"agent_class": "A", "name": "a", "description": "d"}
