import time

from .conftest import token_from_outbox

PW = "CorrectHorse9!"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def login(client, email, password=PW):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return auth(r.json()["token"])


def wait_idle(client, headers, pid):
    for _ in range(200):
        d = client.get(f"/api/projects/{pid}", headers=headers).json()
        assert d["job"]["status"] != "error", d["job"]["error"]
        if d["job"]["status"] == "idle":
            return d
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_01_accounts_and_privacy(client):
    # the first administrator gets a setup link and chooses their own password
    r = client.post("/api/auth/set-password", json={"token": token_from_outbox("admin@example.com"), "password": PW})
    assert r.status_code == 200
    assert client.post("/api/auth/set-password", json={"token": token_from_outbox("admin@example.com"), "password": PW}).status_code == 400  # one use only
    admin = login(client, "admin@example.com")

    assert client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrong"}).status_code == 401

    # admin creates two accounts; they set their own passwords
    for who in ("ann@example.com", "bob@example.com"):
        r = client.post("/api/admin/users", json={"email": who, "name": who.split("@")[0].title()}, headers=admin)
        assert r.status_code == 200 and r.json()["password_set"] is False
        assert client.post("/api/auth/login", json={"email": who, "password": PW}).status_code == 401
        client.post("/api/auth/set-password", json={"token": token_from_outbox(who), "password": PW})
    ann = login(client, "ann@example.com")

    # people cannot use admin routes; the admin cannot read other people's projects
    assert client.get("/api/admin/users", headers=ann).status_code == 403
    pid = client.post("/api/projects", json={}, headers=ann).json()["id"]
    assert client.get(f"/api/projects/{pid}", headers=admin).status_code == 404
    assert client.get("/api/projects", headers=admin).json() == []

    # forgot password: same answer for everyone, and the link works
    assert client.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json()["ok"]
    client.post("/api/auth/forgot", json={"email": "ann@example.com"})
    client.post("/api/auth/set-password", json={"token": token_from_outbox("ann@example.com"), "password": "NewPassword77!"})
    login(client, "ann@example.com", "NewPassword77!")

    # deactivation blocks sign-in and existing sessions
    bob = login(client, "bob@example.com")
    bob_id = next(u["id"] for u in client.get("/api/admin/users", headers=admin).json() if u["email"] == "bob@example.com")
    client.post(f"/api/admin/users/{bob_id}/deactivate", headers=admin)
    assert client.post("/api/auth/login", json={"email": "bob@example.com", "password": PW}).status_code == 403
    assert client.get("/api/auth/me", headers=bob).status_code == 401
    client.post(f"/api/admin/users/{bob_id}/activate", headers=admin)


def test_02_planning_flow_documents_versions_sharing(client):
    ann = login(client, "ann@example.com", "NewPassword77!")
    p = client.post("/api/projects", json={"title": "Clinic bookings"}, headers=ann).json()
    pid = p["id"]
    assert p["title"] == "Clinic bookings" and p["research_competitors"] is False  # off by default
    base = f"/api/projects/{pid}"

    # cannot chat before researching
    assert client.post(f"{base}/messages", json={"content": "hi"}, headers=ann).status_code == 400
    assert client.post(f"{base}/research", headers=ann).status_code == 400  # no idea yet

    idea = "A clinic app: the receptionist can book appointments and reschedule appointments. Patients get an SMS reminder. No online payments in the first version."
    client.post(f"{base}/idea", json={"idea": idea}, headers=ann)
    client.post(f"{base}/research", headers=ann)
    d = wait_idle(client, ann, pid)
    assert d["stage"] == "discuss" and "Feasibility" in d["research"] and d["messages"][-1]["role"] == "assistant"
    assert "Similar products" not in d["research"] and "did not look at competitors" in d["messages"][-1]["content"]
    assert d["title"] == "Clinic bookings"  # the name the user chose is never replaced by the idea

    client.post(f"{base}/messages", json={"content": "The receptionist books and reschedules appointments."}, headers=ann)
    d = wait_idle(client, ann, pid)
    assert [m["role"] for m in d["messages"][-2:]] == ["user", "assistant"]

    client.post(f"{base}/align/start", headers=ann)
    d = wait_idle(client, ann, pid)
    assert d["stage"] == "align" and "## Open points" in d["summary"]
    client.post(f"{base}/align/confirm", json={"summary": d["summary"]}, headers=ann)
    client.post(f"{base}/features/frame", json={"replace": True}, headers=ann)
    d = wait_idle(client, ann, pid)

    names = [f["name"] for f in d["features"]]
    assert "Book appointment" in names and "SMS reminder" in names
    assert "Payment Gateway" not in names, "the user excluded online payments"
    assert "Social media sharing" not in names, "not grounded in anything the user or research said"
    assert "Feature name" not in names, "a placeholder row echoed by the model must never become a feature"
    assert all(f["module"] != "Core features" for f in d["features"])
    codes = [f["code"] for f in d["features"]]
    assert codes == sorted(codes) and len(set(codes)) == len(codes)
    by = {f["name"]: f for f in d["features"]}
    assert by["Book appointment"]["source"] == "user" and by["SMS reminder"]["source"] == "user"

    # the user can edit and remove features; IDs stay stable
    first = d["features"][0]
    client.patch(f"{base}/features/{first['id']}", json={"name": "Book an appointment"}, headers=ann)
    client.post(f"{base}/features", json={"module": "Reports", "name": "Weekly report", "source": "ai"}, headers=ann)
    d = client.post(f"{base}/features/confirm", headers=ann).json()
    d = wait_idle(client, ann, pid)
    assert d["stage"] == "documents" and d["db_proposal"] == "sqlite" and d["db_choice"] == "sqlite"

    assert client.post(f"{base}/deploy/generate", headers=ann).status_code == 400  # documents first
    client.post(f"{base}/documents/generate", json={}, headers=ann)
    d = wait_idle(client, ann, pid)
    assert {x["kind"] for x in d["documents"]} == {"PROJECT", "PRD", "TECHNICAL", "TESTING", "AI"}

    prd = client.get(f"{base}/documents/PRD", headers=ann).json()["content"]
    assert "R01" in prd and "`[User]`" in prd and "`[AI]`" in prd and "Receptionist" in prd
    testing = client.get(f"{base}/documents/TESTING", headers=ann).json()["content"]
    assert testing.count("-T1 ") >= 3  # every requirement has scenarios
    tech = client.get(f"{base}/documents/TECHNICAL", headers=ann).json()["content"]
    assert "SQLite" in tech and "uvicorn app.main:app" in tech
    assert "docs/PRD.md" in client.get(f"{base}/documents/AI", headers=ann).json()["content"]

    # hand edit makes a version and is protected from silent overwrite
    edited = prd + "\n\nMy own note."
    r = client.put(f"{base}/documents/PRD", json={"content": edited}, headers=ann).json()
    assert r["version"] == 2 and r["hand_edited"] and [v["reason"] for v in r["versions"]] == ["edited", "generated"]
    r = client.post(f"{base}/documents/generate", json={"kinds": ["PRD"]}, headers=ann)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "hand_edited"
    client.post(f"{base}/documents/generate", json={"kinds": ["PRD"], "overwrite_edited": True}, headers=ann)
    wait_idle(client, ann, pid)
    r = client.get(f"{base}/documents/PRD", headers=ann).json()
    assert r["version"] == 3 and "My own note." not in r["content"]
    restored = client.post(f"{base}/documents/PRD/restore", json={"version": 2}, headers=ann).json()
    assert "My own note." in restored["content"] and restored["version"] == 4

    # changing features makes documents out of date; regenerating the stale ones fixes it
    f_id = client.get(base, headers=ann).json()["features"][1]["id"]
    d = client.delete(f"{base}/features/{f_id}", headers=ann).json()
    assert {x["kind"] for x in d["documents"] if x["outdated"]} == {"PROJECT", "PRD", "TECHNICAL", "TESTING", "AI"}
    d = client.post(f"{base}/documents/generate", json={"only_outdated": True, "overwrite_edited": True}, headers=ann)
    assert d.status_code == 200
    d = wait_idle(client, ann, pid)
    assert not any(x["outdated"] for x in d["documents"])

    # stack change touches only TECHNICAL and AI
    d = client.patch(base, json={"stack_notes": "Use Redis for queues."}, headers=ann).json()
    assert {x["kind"] for x in d["documents"] if x["outdated"]} == {"TECHNICAL", "AI"}

    # deploy script asks for what it cannot guess, then is written
    r = client.post(f"{base}/deploy/generate", headers=ann)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "missing"
    cfg = {"project_dir": "/srv/clinic", "repo_url": "git@github.com:p/clinic.git", "branch": "main", "service_name": "clinic-api",
           "health_url": "http://127.0.0.1:8000/health", "db_file": "/var/lib/clinic/app.db"}
    client.put(f"{base}/deploy-config", json={"config": cfg}, headers=ann)
    d = client.post(f"{base}/deploy/generate", headers=ann).json()
    assert d["stage"] == "deploy"
    script = client.get(f"{base}/documents/DEPLOY", headers=ann).json()["content"]
    assert script.startswith("#!/usr/bin/env bash") and "clinic-api" in script

    # zip export
    z = client.get(f"{base}/export", headers=ann)
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip" and len(z.content) > 500
    import io, zipfile
    assert "deploy.sh" in zipfile.ZipFile(io.BytesIO(z.content)).namelist()

    # changing the database makes the script stale; a stale script is never bundled
    client.patch(base, json={"db_choice": "postgres"}, headers=ann)
    docs = {x["kind"]: x for x in client.get(base, headers=ann).json()["documents"]}
    assert docs["DEPLOY"]["outdated"] is True
    z = client.get(f"{base}/export", headers=ann)
    assert "deploy.sh" not in zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    client.post(f"{base}/deploy/generate", headers=ann)  # regenerating clears the warning
    docs = {x["kind"]: x for x in client.get(base, headers=ann).json()["documents"]}
    assert docs["DEPLOY"]["outdated"] is False
    client.patch(base, json={"db_choice": "sqlite"}, headers=ann)
    client.post(f"{base}/deploy/generate", headers=ann)

    # sharing makes an independent copy with a label
    ann_copy_count = len(client.get("/api/projects", headers=ann).json())
    assert client.post(f"{base}/share", json={"email": "ann@example.com"}, headers=ann).status_code == 400
    assert client.post(f"{base}/share", json={"email": "ghost@example.com"}, headers=ann).status_code == 404
    assert client.post(f"{base}/share", json={"email": "bob@example.com"}, headers=ann).status_code == 200
    bob = login(client, "bob@example.com")
    bobs = client.get("/api/projects", headers=bob).json()
    assert len(bobs) == 1 and bobs[0]["copied_from"] == "Ann"
    bp = client.get(f"/api/projects/{bobs[0]['id']}", headers=bob).json()
    assert len(bp["documents"]) == 6 and len(bp["features"]) == len(client.get(base, headers=ann).json()["features"])
    assert client.get(f"/api/projects/{bobs[0]['id']}/documents/PRD", headers=bob).json()["version"] == 5  # v1 generated, v2 edited, v3 regenerated, v4 restored, v5 regenerated after the feature change
    # Bob's changes never reach Ann's project
    client.put(f"/api/projects/{bobs[0]['id']}/documents/PRD", json={"content": "Bob only"}, headers=bob)
    client.patch(f"/api/projects/{bobs[0]['id']}", json={"title": "Bob's version"}, headers=bob)
    assert client.get(f"{base}/documents/PRD", headers=ann).json()["content"] != "Bob only"
    assert client.get(base, headers=ann).json()["title"] != "Bob's version"
    assert len(client.get("/api/projects", headers=ann).json()) == ann_copy_count
    assert client.get(base, headers=bob).status_code == 404  # still private to Ann


def test_03_competitor_research_switch(client):
    ann = login(client, "ann@example.com", "NewPassword77!")
    p = client.post("/api/projects", json={"title": "Market scan", "research_competitors": True}, headers=ann).json()
    base = f"/api/projects/{p['id']}"
    assert p["research_competitors"] is True
    d = client.patch(base, json={"research_competitors": False}, headers=ann).json()
    assert d["research_competitors"] is False
    client.patch(base, json={"research_competitors": True}, headers=ann)
    client.post(f"{base}/idea", json={"idea": "A public price comparison site for second-hand laptops in India."}, headers=ann)
    client.post(f"{base}/research", headers=ann)
    d = wait_idle(client, ann, p["id"])
    assert "Similar products and competitors" in d["research"]
    assert "did not look at competitors" not in d["messages"][-1]["content"]


def test_04_requirement_codes_are_never_reused(client):
    ann = login(client, "ann@example.com", "NewPassword77!")
    p = client.post("/api/projects", json={"title": "Codes"}, headers=ann).json()
    pid = p["id"]
    base = f"/api/projects/{pid}"
    client.post(f"{base}/idea", json={"idea": "A librarian records loans and marks returns in a small library."}, headers=ann)
    client.post(f"{base}/research", headers=ann)
    wait_idle(client, ann, pid)
    client.post(f"{base}/messages", json={"content": "The librarian records loans."}, headers=ann)
    wait_idle(client, ann, pid)
    client.post(f"{base}/align/start", headers=ann)
    d = wait_idle(client, ann, pid)
    client.post(f"{base}/align/confirm", json={"summary": d["summary"]}, headers=ann)
    client.post(f"{base}/features/frame", json={"replace": True}, headers=ann)
    d = wait_idle(client, ann, pid)
    codes = [f["code"] for f in d["features"]]
    assert codes[0] == "R01"
    top = d["features"][-1]
    client.delete(f"{base}/features/{top['id']}", headers=ann)  # remove the highest code
    d = client.post(f"{base}/features", json={"module": "Loans", "name": "Register returns"}, headers=ann).json()
    new = d["features"][-1]["code"]
    assert new != top["code"] and new not in codes, "a retired code must never identify different work"
    # a copy keeps the high-water mark
    client.post("/api/admin/users", json={"email": "codes@example.com", "name": "Codes"}, headers=login(client, "admin@example.com"))
    client.post(f"{base}/share", json={"email": "codes@example.com"}, headers=ann)
    from .conftest import token_from_outbox
    client.post("/api/auth/set-password", json={"token": token_from_outbox("codes@example.com"), "password": PW})
    other = login(client, "codes@example.com")
    cid = client.get("/api/projects", headers=other).json()[0]["id"]
    d = client.post(f"/api/projects/{cid}/features", json={"module": "Loans", "name": "Another"}, headers=other).json()
    assert d["features"][-1]["code"] not in codes + [new, top["code"]]


def test_05_suggested_reply(client):
    ann = login(client, "ann@example.com", "NewPassword77!")
    pid = client.post("/api/projects", json={"title": "Suggest"}, headers=ann).json()["id"]
    base = f"/api/projects/{pid}"
    assert client.get(f"{base}/suggestion", headers=ann).json()["status"] == "none"
    client.post(f"{base}/idea", json={"idea": "A receptionist books clinic appointments and reschedules them."}, headers=ann)
    client.post(f"{base}/research", headers=ann)
    d = wait_idle(client, ann, pid)
    assert d["messages"][-1]["role"] == "assistant"

    # a suggestion is written for the AI's last message, tidied, and offered once
    client.post(f"{base}/suggestion", headers=ann)
    for _ in range(100):
        s = client.get(f"{base}/suggestion", headers=ann).json()
        if s["status"] != "working":
            break
        time.sleep(0.05)
    assert s["status"] == "ready" and "We have a receptionist" in s["text"] and "We would reschedule" in s["text"] and s["proposal"] is True and s["message_id"] == d["messages"][-1]["id"]

    # sending cancels/clears it; an unedited suggestion is not counted as the user's own words
    client.post(f"{base}/messages", json={"content": s["text"], "suggested": True}, headers=ann)
    assert client.get(f"{base}/suggestion", headers=ann).json()["status"] == "none"
    wait_idle(client, ann, pid)
    from app.db import SessionLocal
    from app.models import Project
    from app.services.planner import user_text
    with SessionLocal() as db:
        text = user_text(db.get(Project, pid))
    assert "We have a receptionist" not in text and "receptionist books clinic" in text
    # nothing to suggest while the last message is the user's... or once the AI has answered again
    assert client.post(f"{base}/suggestion", headers=ann).json()["status"] in ("working", "none")
