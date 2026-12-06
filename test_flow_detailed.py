"""Test specific turn progression for 2 players."""
import json
import os
import tempfile
from pathlib import Path
import pytest
from app import app, init_db, load_room, get_battery


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.secret_key = "test-secret"

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_db = tmp.name

    original_db = os.environ.get("SMARTPELI_DB")
    os.environ["SMARTPELI_DB"] = tmp_db

    import app as app_module
    app_module.DB_FILE = Path(tmp_db)
    init_db()

    with app.test_client() as client:
        yield client

    if original_db:
        os.environ["SMARTPELI_DB"] = original_db
    else:
        os.environ.pop("SMARTPELI_DB", None)

    if os.path.exists(tmp_db):
        os.unlink(tmp_db)


def test_two_players_turn_flow(client):
    """Test that player 1 starts, player 2 responds, and it does not loop back to player 1 on the same question."""
    # 1. Create room
    res = client.post("/create-room", data={
        "player_count": "2",
        "player_name_0": "Pelaaja 1",
        "player_name_1": "Pelaaja 2",
    })
    assert res.status_code == 302

    with client.session_transaction() as sess:
        room_code = sess.get("room_code")

    # Join as player 2
    with client.session_transaction() as sess:
        sess.clear()

    res = client.post(f"/join/{room_code}", data={"player_name": "Pelaaja 2", "slot": "1"})
    assert res.status_code == 302

    # Start game as player 1
    with client.session_transaction() as sess:
        sess.clear()
        sess["room_code"] = room_code
        sess["player_index"] = 0

    res = client.post("/start-game")
    assert res.status_code == 302

    room = load_room(room_code)
    assert room["started"] is True
    assert room["current_player"] == 0  # Pelaaja 1 aloittaa

    # Pelaaja 1 vastaa
    battery = get_battery(room["battery_id"])
    question = battery["questions"][room["question_order"][0]]
    correct_idx = next(i for i, opt in enumerate(question["options"]) if opt["correct"])

    res = client.post("/answer", data={"selected": str(correct_idx)})
    assert res.status_code == 302

    # Tarkistetaan reveal ja sama_question_remaining
    # Simuloidaan pyyntö reveal-sivulle tai tarkistetaan suoraan logiikka next_eligible_player
    from app import next_eligible_player
    room = load_room(room_code)
    # Pelaaja 1 on vastannut, current_player on 0
    nxt_same = next_eligible_player(room, after_index=room["current_player"])
    assert nxt_same == 1  # Vuoro siirtyy pelaajalle 2

    # Kirjaudutaan pelaajaksi 2 ja vastataan myös
    with client.session_transaction() as sess:
        sess.clear()
        sess["room_code"] = room_code
        sess["player_index"] = 1

    room["current_player"] = 1
    save_room(room)

    res = client.post("/answer", data={"selected": str(correct_idx)})
    assert res.status_code == 302

    room = load_room(room_code)
    # Nyt molemmat (pelaaja 1 ja pelaaja 2) ovat vastanneet tähän kysymykseen.
    # next_eligible_player pitäisi palauttaa None samalle kysymykselle.
    nxt_same = next_eligible_player(room, after_index=room["current_player"])
    assert nxt_same is None
