"""Every field Edda shows can be written into an m4a file, read back and undone."""
import pytest

from edda.library import FIELDS

M4A = "Artist B/Mixed Bag/a.m4a"
ALBUM = "Artist B/Mixed Bag"


def value(field):
    fixed = {"compilation": "1", "tracknumber": "3", "discnumber": "3", "rating": "4", "bpm": "120"}
    return fixed.get(field, "2001-02-03" if "date" in field else "abc")


@pytest.mark.parametrize("field", FIELDS)
def test_a_field_is_written_and_undone(client, field):
    def read():
        return next(t for t in client.get("/api/album", params={"path": ALBUM}).json()["tracks"] if t["file"] == M4A)["tags"].get(field, "")
    before = read()
    r = client.post("/api/save", json={"album": ALBUM, "changes": [{"file": M4A, "tags": {field: value(field)}}]}).json()
    assert not r["errors"], r
    assert read().startswith(value(field))
    assert client.post(f"/api/undo/{r['history_id']}").status_code == 200
    assert read() == before
