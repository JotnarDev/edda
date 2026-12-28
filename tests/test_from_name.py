"""Tagging from the file name, with a template like the one Organize uses."""
import pytest

from conftest import MUSIC, reindex, tags_of
from edda.formats import open_file

ALBUM = "Sleep/Dopesmoker (2003)"


def make(*names):
    import shutil

    from conftest import FIXTURES
    for name in names:
        f = MUSIC / ALBUM / name
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / "silence.mp3", f)
    reindex()


def run(client, template, only_empty=True, kind="apply"):
    ops = {"from_name": {"template": template, "only_empty": only_empty}}
    return client.post(f"/api/batch/{kind}", json={"albums": [ALBUM], "ops": ops})


def get(name):
    return {k: "; ".join(v) for k, v in tags_of(f"{ALBUM}/{name}").items()}


def test_tags_come_from_the_folders_and_the_name_and_undo(client):
    make("01 - Dopesmoker.mp3", "02 - Sonic Titan.mp3")
    res = run(client, "{albumartist}/{album} ({year})/{track} - {title}").json()
    assert get("02 - Sonic Titan.mp3") == {"albumartist": "Sleep", "album": "Dopesmoker", "date": "2003",
                                           "tracknumber": "2", "title": "Sonic Titan"}
    assert client.post(f"/api/undo/{res['done'][0]['history_id']}").status_code == 200
    assert get("02 - Sonic Titan.mp3") == {}


def test_only_the_file_name_and_optional_parts(client):
    make("1-03 Holy Mountain.mp3", "04 Aquarian.mp3")
    run(client, "[{disc}-]{track} {title}")
    assert get("1-03 Holy Mountain.mp3") == {"discnumber": "1", "tracknumber": "3", "title": "Holy Mountain"}
    assert get("04 Aquarian.mp3") == {"tracknumber": "4", "title": "Aquarian"}


def test_tags_already_there_are_kept_unless_asked(client):
    make("01 - From Name.mp3")
    m = open_file(MUSIC / ALBUM / "01 - From Name.mp3")
    if m.tags is None:
        m.add_tags()
    m.tags["title"] = "Mine"
    m.save()
    reindex()
    run(client, "{track} - {title}")
    assert get("01 - From Name.mp3") == {"title": "Mine", "tracknumber": "1"}
    run(client, "{track} - {title}", only_empty=False)
    assert get("01 - From Name.mp3")["title"] == "From Name"


def test_names_that_do_not_match_are_reported_and_left(client):
    make("01 - Yes.mp3", "no number.mp3")
    plan = run(client, "{track} - {title}", kind="preview").json()["plans"][0]
    assert [f["name"] for f in plan["files"]] == ["01 - Yes.mp3"] and "1 file name" in plan["warning"]


def test_disc_folders_are_part_of_the_path(client):
    make("CD1/01 - Intro.mp3", "CD2/05 - Deep.mp3")  # one album in two disc folders
    run(client, "{album}/CD{disc}/{track} - {title}")
    assert get("CD2/05 - Deep.mp3")["discnumber"] == "2"
    assert get("CD2/05 - Deep.mp3")["album"] == "Dopesmoker (2003)"


@pytest.mark.parametrize("template", ["", "no fields", "{nope} - {title}", "{artist}{title}", "[{disc}-{title}"])
def test_a_template_that_cannot_be_read_is_refused(client, template):
    make("01 - A.mp3")
    assert run(client, template, kind="preview").status_code == 400
