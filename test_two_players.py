"""Test smart-peli with two virtual players."""
import json
import os
import tempfile
from pathlib import Path

import pytest
from app import app, DB_FILE, DATA_FILE, init_db, save_room, load_room, make_room_code


@pytest.fixture
def client():
    """Create a test client with temporary database."""
    app.config["TESTING"] = True
    app.secret_key = "test-secret-key"
    
    # Use temporary database
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_db = tmp.name
    
    original_db = os.environ.get("SMARTPELI_DB")
    os.environ["SMARTPELI_DB"] = tmp_db
    
    # Reinitialize DB with temporary file
    from app import DB_FILE as db_file_ref
    import app as app_module
    app_module.DB_FILE = Path(tmp_db)
    init_db()
    
    with app.test_client() as client:
        yield client
    
    # Cleanup
    if original_db:
        os.environ["SMARTPELI_DB"] = original_db
    else:
        os.environ.pop("SMARTPELI_DB", None)
    
    if os.path.exists(tmp_db):
        os.unlink(tmp_db)


def test_create_room_with_two_players(client):
    """Test creating a room with two players."""
    response = client.post("/create-room", data={
        "player_count": "2",
        "player_name_0": "Pelaaja 1",
        "player_name_1": "Pelaaja 2",
    })
    assert response.status_code == 302
    assert response.location.endswith("/lobby")
    
    # Check that room was created
    with client.session_transaction() as sess:
        room_code = sess.get("room_code")
        assert room_code is not None
        player_index = sess.get("player_index")
        assert player_index == 0
    
    # Load room and verify players
    with client.session_transaction() as sess:
        room_code = sess.get("room_code")
    room = load_room(room_code)
    assert room is not None
    assert len(room["players"]) == 2
    assert room["players"][0]["name"] == "Pelaaja 1"
    assert room["players"][1]["name"] == "Pelaaja 2"
    assert room["players"][0]["joined"] is True
    assert room["players"][1]["joined"] is False


def test_two_players_join_room(client):
    """Test two players joining the same room."""
    # Create room as player 1
    response = client.post("/create-room", data={
        "player_count": "2",
        "player_name_0": "Pelaaja 1",
        "player_name_1": "Pelaaja 2",
    })
    assert response.status_code == 302
    
    with client.session_transaction() as sess:
        room_code = sess.get("room_code")
    
    # Player 1 is already joined (host)
    room = load_room(room_code)
    assert room["players"][0]["joined"] is True
    assert room["players"][1]["joined"] is False
    
    # Simulate player 2 joining by clearing session and joining
    with client.session_transaction() as sess:
        sess.clear()
    
    response = client.post(f"/join/{room_code}", data={
        "player_name": "Pelaaja 2",
        "slot": "1",
    })
    assert response.status_code == 302
    assert response.location.endswith("/lobby")
    
    # Check that both players are joined
    room = load_room(room_code)
    assert room["players"][0]["joined"] is True
    assert room["players"][1]["joined"] is True
    assert room["players"][1]["name"] == "Pelaaja 2"


def test_two_players_can_start_game(client):
    """Test that two players can start a game together."""
    # Create room with two players
    response = client.post("/create-room", data={
        "player_count": "2",
        "player_name_0": "Pelaaja 1",
        "player_name_1": "Pelaaja 2",
    })
    assert response.status_code == 302
    
    with client.session_transaction() as sess:
        room_code = sess.get("room_code")
    
    # Join as player 2
    with client.session_transaction() as sess:
        sess.clear()
    
    response = client.post(f"/join/{room_code}", data={
        "player_name": "Pelaaja 2",
        "slot": "1",
    })
    assert response.status_code == 302
    
    # Start game as player 1 (host)
    with client.session_transaction() as sess:
        sess.clear()
        sess["room_code"] = room_code
        sess["player_index"] = 0
    
    response = client.post("/start-game")
    assert response.status_code == 302
    assert response.location.endswith("/play")
    
    # Check game state
    room = load_room(room_code)
    assert room["started"] is True
    assert room["finished"] is False
    assert room["current_player"] is not None


def test_turn_rotation_between_two_players(client):
    """Test that turns rotate correctly between two players."""
    # Create room with two players
    response = client.post("/create-room", data={
        "player_count": "2",
        "player_name_0": "Pelaaja 1",
        "player_name_1": "Pelaaja 2",
    })
    assert response.status_code == 302
    
    with client.session_transaction() as sess:
        room_code = sess.get("room_code")
    
    # Join as player 2
    with client.session_transaction() as sess:
        sess.clear()
    
    response = client.post(f"/join/{room_code}", data={
        "player_name": "Pelaaja 2",
        "slot": "1",
    })
    assert response.status_code == 302
    
    # Start game
    with client.session_transaction() as sess:
        sess.clear()
        sess["room_code"] = room_code
        sess["player_index"] = 0
    
    response = client.post("/start-game")
    assert response.status_code == 302
    
    room = load_room(room_code)
    first_player = room["current_player"]
    
    # First player answers (simulate correct answer)
    battery_id = room["battery_id"]
    from app import get_battery
    battery = get_battery(battery_id)
    if battery and battery["questions"]:
        question = battery["questions"][room["question_order"][0]]
        correct_option = next((i for i, opt in enumerate(question["options"]) if opt["correct"]), 0)
        
        response = client.post("/answer", data={"selected": str(correct_option)})
        assert response.status_code == 302
        
        # Check reveal page
        response = client.get("/reveal")
        assert response.status_code == 200
        
        # Move to next question
        response = client.get("/next")
        assert response.status_code == 302
        
        room = load_room(room_code)
        # Current player should have changed (unless game ended)
        if not room["finished"]:
            assert room["current_player"] != first_player or room["position"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
