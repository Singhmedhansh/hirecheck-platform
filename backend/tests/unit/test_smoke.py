def test_health(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"

def test_register_login_me(client):
    r = client.post("/api/v1/auth/register", json={"name": "A B", "email": "a@example.com", "password": "Sturdy-Pass-123"})
    assert r.status_code == 201
    assert client.get("/api/v1/auth/me").json()["email"] == "a@example.com"
