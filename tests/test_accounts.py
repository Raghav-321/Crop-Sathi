from contextlib import closing
from backend import auth


def test_accounts(client, monkeypatch):
    assert client.get("/auth/admin").status_code == 403
    monkeypatch.setenv("CROP_ADMIN_ID", "1")
    assert "password" not in client.get("/auth/admin").text
    creds = dict(identifier="Test@example.org", password="test-password")
    assert client.post("/auth/register", json=creds).status_code == 201
    assert client.post("/auth/register", json=creds).status_code == 409
    with closing(auth.database()) as db:
        assert db.execute("SELECT password_hash FROM users WHERE id=2").fetchone()[0].startswith("$argon2id$")
    token = client.post("/auth/login",json=creds).json()["token"]
    headers = {"Authorization":"Bearer "+token}
    codes = {}
    monkeypatch.setattr(auth, "deliver", lambda name,purpose,code: codes.update({purpose:code}))
    contact = dict(identifier=creds["identifier"])
    for purpose, h in [("verify",headers),("reset",{"Authorization":""})]:
        assert client.post("/auth/send-code",headers=h,json=contact).status_code == 200
        data = dict(contact,code=codes[purpose],password="new-password")
        assert client.post("/auth/confirm",headers=h,json=data).status_code == 200
        assert client.post("/auth/confirm",headers=h,json=data).status_code == 400
    assert client.get("/states",headers=headers).status_code == 401
    assert client.post("/auth/login",json=creds).status_code == 401
    assert client.post("/auth/login",json=dict(creds,password="new-password")).json()["verified"]
    assert client.post("/auth/logout").status_code == 200
    assert client.get("/auth/admin").status_code == 401


def test_limit(client):
    assert client.post("/auth/login",json=dict(identifier="invalid",password="")).status_code == 422
    for _ in range(10):
        auth.limit("a@example.org","login")
    assert client.post("/auth/login",json=dict(identifier="a@example.org",password="")).status_code == 429
