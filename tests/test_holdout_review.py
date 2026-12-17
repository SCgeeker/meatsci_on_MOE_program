"""盲評網頁伺服器的測試（虛構資料，只連本機）。"""
import csv
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))
import holdout_review as hr  # noqa: E402

COLS = ["no", "pdf", "has_inferential", "test_named", "evidence_page", "note"]


@pytest.fixture
def srv(tmp_path):
    with (tmp_path / "holdout_blind.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerows([COLS, *[[i, f"{i:02d}.pdf", "", "", "", ""] for i in (1, 2, 3)]])
    (tmp_path / "holdout_key.csv").write_text("SECRET", encoding="utf-8")
    (tmp_path / "pdfs_holdout_blind").mkdir()
    (tmp_path / "pdfs_holdout_blind" / "01.pdf").write_bytes(b"%PDF-x")
    s = hr.make_server(tmp_path, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    s.server_close()


def call(url, body=None, **headers):
    h = {"Content-Type": "application/json", **headers}
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def rows(d):
    return list(csv.DictReader((d / "holdout_blind.csv").open(encoding="utf-8-sig")))


ANS = {"no": "2", "has_inferential": "有", "test_named": "寫明", "evidence_page": "12, 14", "note": "檢定在表格,\n只看到圖"}


def test_save_updates_only_that_row(srv):
    d, u = srv
    assert call(u + "/api/save", ANS)[0] == 200
    r = rows(d)
    assert {k: r[1][k] for k in ANS} == ANS
    assert r[1]["pdf"] == "02.pdf" and list(r[0]) == COLS
    assert all(r[i][c] == "" for i in (0, 2) for c in COLS[2:])
    assert json.loads(call(u + "/api/rows")[1])[1]["note"] == ANS["note"]


@pytest.mark.parametrize("bad", [
    {"no": "99"}, {"has_inferential": "inferential"}, {"test_named": "x"}, {"pdf": "x.pdf"},
    {"has_inferential": "沒有", "test_named": "寫明"},
])
def test_invalid_answers_are_rejected_and_nothing_written(srv, bad):
    d, u = srv
    before = (d / "holdout_blind.csv").read_bytes()
    assert call(u + "/api/save", {**ANS, **bad})[0] == 400
    assert (d / "holdout_blind.csv").read_bytes() == before


def test_write_failure_is_reported(srv, monkeypatch):
    d, u = srv
    monkeypatch.setattr(hr.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("locked")))
    code, body = call(u + "/api/save", ANS)
    assert code == 500 and "Excel" in json.loads(body)["error"]
    assert rows(d)[1]["has_inferential"] == ""


def test_only_blind_pdfs_are_served(srv):
    _, u = srv
    assert call(u + "/pdf/01.pdf") == (200, b"%PDF-x")
    for p in ("/holdout_key.csv", "/data/holdout_key.csv", "/pdf/../holdout_key.csv", "/pdf/%2e%2e/holdout_key.csv",
              "/pdf/holdout_key.csv", "/pdf/99.pdf"):
        code, body = call(u + p)
        assert code == 404 and b"SECRET" not in body, p


def test_other_origins_are_refused(srv):
    d, u = srv
    assert call(u + "/api/rows", Host="evil.example")[0] == 403
    assert call(u + "/api/save", ANS, Origin="http://evil.example")[0] == 403
    assert rows(d)[1]["has_inferential"] == ""


def test_backup_is_made_once_per_start(srv):
    d, _ = srv
    assert len(list(d.glob("holdout_blind_backup_*.csv"))) == 1


def test_page_is_served_without_labels(srv):
    _, u = srv
    code, body = call(u + "/")
    assert code == 200
    assert not any(w in body.decode() for w in ("holdout_key", "method_label", "stratum", "descriptive"))
