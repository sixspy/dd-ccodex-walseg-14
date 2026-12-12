def _login(client):
    client.post("/api/auth/login", json={"login": "walseg01", "password": "walseg01"})


def test_journal_seed_rows(client):
    _login(client)
    res = client.get("/api/journal/recent")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 1
    assert any(row["action"] == "seed_segment" for row in items)


def test_slotbook_discover(client):
    _login(client)
    res = client.get("/api/slotbook/faults")
    items = res.json()["items"]
    assert len(items) == 15
    # walseg-14（quota_green）已按甲路径 hard_break 接线升格，其余切口仍为空桩
    wired = {item["slug"]: item["wired"] for item in items}
    assert wired["quota_green"] is True
    assert all(value is False for slug, value in wired.items() if slug != "quota_green")
    slugs = {item["slug"] for item in items}
    assert "torn_magic" in slugs
    assert "mix_read_quarantine" in slugs
