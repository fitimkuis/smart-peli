from __future__ import annotations

import json
import os
import random
import secrets
import sqlite3
import string
from pathlib import Path
from typing import Any

from flask import Flask, g, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "batteries.json"
DB_FILE = Path(os.environ.get("SMARTPELI_DB", str(BASE_DIR / "smartpeli.db")))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "smart-peli-dev-secret")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc: Any) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    conn = sqlite3.connect(DB_FILE)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS rooms (
            code TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


def save_room(room: dict[str, Any]) -> None:
    db = get_db()
    db.execute(
        "INSERT INTO rooms(code, data, updated_at) VALUES(?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(code) DO UPDATE SET data=excluded.data, updated_at=CURRENT_TIMESTAMP",
        (room["code"], json.dumps(room, ensure_ascii=False)),
    )
    db.commit()


def load_room(code: str) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute("SELECT data FROM rooms WHERE code = ?", (code.upper(),)).fetchone()
    if not row:
        return None
    return json.loads(row["data"])


def load_batteries() -> list[dict[str, Any]]:
    with DATA_FILE.open(encoding="utf-8") as handle:
        return json.load(handle)


def get_battery(battery_id: str) -> dict[str, Any] | None:
    for battery in load_batteries():
        if battery["id"] == battery_id:
            return battery
    return None


def make_room_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(80):
        code = "".join(secrets.choice(alphabet) for _ in range(5))
        if load_room(code) is None:
            return code
    raise RuntimeError("room code generation failed")


def get_room() -> dict[str, Any] | None:
    code = session.get("room_code")
    if not code:
        return None
    return load_room(code)


def get_player_index(room: dict[str, Any]) -> int | None:
    value = session.get("player_index")
    if not isinstance(value, int):
        return None
    if value < 0 or value >= len(room.get("players", [])):
        return None
    return value


def played_battery_ids() -> list[str]:
    played = session.get("played_batteries", [])
    if not isinstance(played, list):
        return []
    return [str(item) for item in played]


def mark_battery_played(battery_id: str) -> None:
    played = played_battery_ids()
    if battery_id and battery_id not in played:
        played.append(battery_id)
        session["played_batteries"] = played


def question_score(selected: list[int], options: list[dict[str, Any]]) -> dict[str, int | bool]:
    correct_indexes = {i for i, option in enumerate(options) if option["correct"]}
    selected_indexes = set(selected)
    hits = len(correct_indexes & selected_indexes)
    misses = len(selected_indexes - correct_indexes)
    missed_correct = len(correct_indexes - selected_indexes)
    total_correct = len(correct_indexes)
    perfect = misses == 0 and missed_correct == 0 and total_correct > 0
    points = 1 if perfect else 0
    return {
        "hits": hits,
        "misses": misses,
        "missed_correct": missed_correct,
        "total_correct": total_correct,
        "points": points,
        "max_points": 1,
        "perfect": perfect,
    }


def next_eligible_player(room: dict[str, Any], after_index: int = -1) -> int | None:
    """Palauttaa seuraavan mukana olevan pelaajan kiertäen vuoroa (Pelaaja 1 -> Pelaaja 2 -> Pelaaja 1...)."""
    players = room.get("players", [])
    total = len(players)
    if total == 0:
        return None

    for offset in range(1, total + 1):
        idx = (after_index + offset) % total
        player = players[idx]
        if player.get("eliminated_battery"):
            continue
        return idx
    return None


def all_players_joined(room: dict[str, Any]) -> bool:
    return all(p.get("joined") for p in room.get("players", []))


def start_next_battery_in_room(room: dict[str, Any]) -> bool:
    """Aloittaa seuraavan pelaamattoman patterin samoilla pelaajilla. Palauttaa False jos kaikki pelattu."""
    all_batteries = load_batteries()
    played = set(played_battery_ids())
    if room.get("battery_id"):
        played.add(str(room["battery_id"]))
        mark_battery_played(str(room["battery_id"]))

    available = [b for b in all_batteries if str(b["id"]) not in played]
    if not available:
        return False

    battery = random.choice(available)
    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)

    for p in room.get("players", []):
        p["eliminated_battery"] = False
        p["quit_battery"] = False
        p["score"] = 0
        p["max_score"] = 0

    room["battery_id"] = battery["id"]
    room["battery_name"] = battery["name"]
    room["question_order"] = question_order
    room["position"] = 0
    room["question_answers"] = []
    room["history"] = []
    room["last_result"] = None
    room["finished"] = False
    room["started"] = True
    room["current_player"] = 0
    return True


@app.after_request
def ensure_utf8_and_auto_refresh(response):
    content_type = response.headers.get("Content-Type", "")
    if content_type.startswith("text/html") and "charset=" not in content_type.lower():
        response.headers["Content-Type"] = "text/html; charset=utf-8"

    # Lisätään automaattinen 1.5 sekunnin taustapäivitys odottaville pelaajille,
    # jotta ruutu vaihtuu itsestään "SINUN VUOROSI" -näkymään heti kun vuoro siirtyy.
    if response.status_code == 200 and content_type.startswith("text/html"):
        html = response.get_data(as_text=True)
        if ("Odota vuoroasi" in html or "Odota seuraavaa vuoroa" in html) and "http-equiv=\"refresh\"" not in html:
            refresh_tag = '<meta http-equiv="refresh" content="2;url=/play">'
            if "</head>" in html:
                html = html.replace("</head>", f"  {refresh_tag}\n</head>", 1)
            else:
                html = refresh_tag + "\n" + html
            response.set_data(html)
    return response


@app.get("/")
def index():
    room = get_room()
    all_batteries = load_batteries()
    played = set(played_battery_ids())
    if room and not room.get("finished"):
        batteries = [b for b in all_batteries if b["id"] == room.get("battery_id")]
    else:
        batteries = [b for b in all_batteries if b["id"] not in played]
    return render_template(
        "index.html",
        batteries=batteries,
        room=room,
        player_index=get_player_index(room) if room else None,
        played_count=len(played),
        total_count=len(all_batteries),
    )


@app.post("/create-room")
def create_room():
    all_batteries = load_batteries()
    played = set(played_battery_ids())
    available = [b for b in all_batteries if b["id"] not in played]
    if not available:
        return redirect(url_for("index"))
    battery = random.choice(available)

    try:
        player_count = int(request.form.get("player_count", "2"))
    except ValueError:
        player_count = 2
    player_count = max(2, min(8, player_count))

    players = []
    for i in range(player_count):
        raw_name = (request.form.get(f"player_name_{i}") or "").strip()
        name = raw_name[:30] if raw_name else f"Pelaaja {i + 1}"
        players.append({
            "name": name,
            "score": 0,
            "max_score": 0,
            "eliminated_battery": False,
            "joined": False,
        })

    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)
    code = make_room_code()
    room = {
        "code": code,
        "battery_id": battery["id"],
        "battery_name": battery["name"],
        "question_order": question_order,
        "position": 0,
        "players": players,
        "current_player": 0,
        "question_answers": [],
        "history": [],
        "finished": False,
        "started": False,
    }

    session["room_code"] = code
    session["player_index"] = 0
    room["players"][0]["joined"] = True
    save_room(room)
    return redirect(url_for("lobby"))


@app.get("/join/<code>")
def join_room(code: str):
    room = load_room((code or "").upper())
    if not room:
        return render_template("join.html", room=None, code=(code or "").upper(), error="Huonetta ei löytynyt."), 404
    return render_template("join.html", room=room, code=room["code"], error=None)


@app.post("/join/<code>")
def join_room_post(code: str):
    room = load_room((code or "").upper())
    if not room:
        return render_template("join.html", room=None, code=(code or "").upper(), error="Huonetta ei löytynyt."), 404

    current_room_code = session.get("room_code")
    if current_room_code and current_room_code.upper() != room["code"]:
        session.pop("room_code", None)
        session.pop("player_index", None)

    raw_name = (request.form.get("player_name") or "").strip()[:30]
    slot = request.form.get("slot")
    player_index = None

    if slot is not None and slot != "":
        try:
            idx = int(slot)
        except ValueError:
            idx = -1
        if 0 <= idx < len(room["players"]) and not room["players"][idx]["joined"]:
            player_index = idx
    if player_index is None:
        for i, p in enumerate(room["players"]):
            if not p.get("joined"):
                player_index = i
                break

    if player_index is None:
        return render_template("join.html", room=room, code=room["code"], error="Huone on täynnä."), 400

    if raw_name:
        room["players"][player_index]["name"] = raw_name
    room["players"][player_index]["joined"] = True
    session["room_code"] = room["code"]
    session["player_index"] = player_index
    save_room(room)
    return redirect(url_for("lobby"))


@app.get("/lobby")
def lobby():
    room = get_room()
    if not room:
        return redirect(url_for("index"))
    if room.get("started"):
        return redirect(url_for("play"))
    return render_template(
        "lobby.html",
        room=room,
        player_index=get_player_index(room),
        join_url=url_for("join_room", code=room["code"], _external=True),
    )


@app.post("/start-game")
def start_game():
    room = get_room()
    if not room:
        return redirect(url_for("index"))
    player_index = get_player_index(room)
    if player_index != 0:
        return redirect(url_for("lobby"))
    if not all_players_joined(room):
        for p in room["players"]:
            p["joined"] = True
    room["started"] = True
    room["finished"] = False
    room["current_player"] = 0
    nxt = next_eligible_player(room, after_index=-1)
    if nxt is not None:
        room["current_player"] = nxt
    save_room(room)
    return redirect(url_for("play"))


@app.get("/play")
def play():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
    if not room.get("started"):
        return redirect(url_for("lobby"))
    if room.get("finished"):
        return redirect(url_for("result"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    if position >= len(order):
        mark_battery_played(str(room.get("battery_id", "")))
        if start_next_battery_in_room(room):
            save_room(room)
            return redirect(url_for("play"))
        room["finished"] = True
        save_room(room)
        return redirect(url_for("result"))

    players = room.get("players", [])
    if players and not any(not p.get("eliminated_battery") for p in players):
        mark_battery_played(str(room.get("battery_id", "")))
        if start_next_battery_in_room(room):
            save_room(room)
            return redirect(url_for("play"))
        room["finished"] = True
        save_room(room)
        return redirect(url_for("result"))

    question = battery["questions"][order[position]]
    taken_options = sorted({
        idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])
    })

    # Jos kaikki kysymyksen vastausvaihtoehdot on jo käyty läpi, siirrytään automaattisesti seuraavaan kysymykseen
    if len(taken_options) >= len(question["options"]):
        room["position"] = position + 1
        room["question_answers"] = []
        if room["position"] >= len(order):
            mark_battery_played(str(room.get("battery_id", "")))
            if start_next_battery_in_room(room):
                save_room(room)
                return redirect(url_for("play"))
            room["finished"] = True
            save_room(room)
            return redirect(url_for("result"))
        save_room(room)
        return redirect(url_for("play"))

    current_player = int(room.get("current_player", 0))
    if current_player >= len(players) or players[current_player].get("eliminated_battery"):
        nxt = next_eligible_player(room, after_index=current_player)
        if nxt is None:
            mark_battery_played(str(room.get("battery_id", "")))
            if start_next_battery_in_room(room):
                save_room(room)
                return redirect(url_for("play"))
            room["finished"] = True
            save_room(room)
            return redirect(url_for("result"))
        current_player = nxt
        room["current_player"] = current_player
        save_room(room)

    total = len(order)
    my_index = get_player_index(room)
    return render_template(
        "play.html",
        battery=battery,
        question=question,
        position=position + 1,
        total=total,
        players=players,
        current_player=current_player,
        question_answers=room.get("question_answers", []),
        taken_options=taken_options,
        room=room,
        my_index=my_index,
        is_my_turn=(my_index == current_player),
        score=players[my_index]["score"] if my_index is not None else 0,
        max_score=players[my_index]["max_score"] if my_index is not None else 0,
    )


@app.post("/answer")
def answer():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery or room.get("finished"):
        return redirect(url_for("index"))
    if not room.get("started"):
        return redirect(url_for("lobby"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    if position >= len(order):
        return redirect(url_for("result"))

    players = room.get("players", [])
    current_player = int(room.get("current_player", 0))
    my_index = get_player_index(room)
    if my_index is None or my_index != current_player:
        return redirect(url_for("play"))

    if players[current_player].get("eliminated_battery"):
        return redirect(url_for("play"))

    question = battery["questions"][order[position]]
    selected = []
    for value in request.form.getlist("selected"):
        try:
            index = int(value)
        except ValueError:
            continue
        if 0 <= index < len(question["options"]):
            selected.append(index)
    selected = sorted(set(selected))

    if not selected:
        return redirect(url_for("play"))

    taken_options = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    if any(idx in taken_options for idx in selected):
        return redirect(url_for("play"))

    result = question_score(selected, question["options"])
    correct_indexes = {i for i, option in enumerate(question["options"]) if option["correct"]}
    is_correct = len(selected) == 1 and selected[0] in correct_indexes

    if is_correct:
        players[current_player]["score"] = int(players[current_player].get("score", 0)) + 1
    else:
        players[current_player]["score"] = 0
        players[current_player]["eliminated_battery"] = True
    players[current_player]["max_score"] = int(players[current_player].get("max_score", 0)) + 1

    result["perfect"] = is_correct
    result["points"] = 1 if is_correct else 0

    answer_entry = {
        "player_index": current_player,
        "player_name": players[current_player]["name"],
        "selected": selected,
        "result": result,
        "correct": is_correct,
        "eliminated_now": (not is_correct),
    }
    answers = list(room.get("question_answers", []))
    answers.append(answer_entry)
    room["question_answers"] = answers

    room["last_result"] = {
        "prompt": question["prompt"],
        "options": question["options"],
        "explanation": question.get("explanation", ""),
        "answer": answer_entry,
        "answers": [answer_entry],
        "selected": selected,
        "result": result,
        "player_name": players[current_player]["name"],
        "correct": is_correct,
        "eliminated_now": (not is_correct),
        "for_player_index": current_player,
    }

    history = list(room.get("history", []))
    history.append({
        "prompt": question["prompt"],
        "options": question["options"],
        "explanation": question.get("explanation", ""),
        "answers": [answer_entry],
        "selected": selected,
        "result": result,
        "player_name": players[current_player]["name"],
        "player_index": current_player,
    })
    room["history"] = history

    # Siirretään vuoro heti seuraavalle mukana olevalle pelaajalle (Pelaaja 1 -> Pelaaja 2 -> Pelaaja 1...),
    # jotta odottavan pelaajan ruutu vaihtuu automaattisesti "SINUN VUOROSI" -tilaan!
    new_taken = taken_options | set(selected)
    options_left = len(new_taken) < len(question["options"])
    nxt = next_eligible_player(room, after_index=current_player)

    if nxt is not None and options_left:
        room["current_player"] = nxt
    elif nxt is not None and not options_left:
        # Kysymyksen kaikki vaihtoehdot käytettiin loppuun -> siirrytään seuraavaan kysymykseen ja seuraavaan pelaajaan
        room["position"] = position + 1
        room["question_answers"] = []
        room["current_player"] = nxt
        if room["position"] >= len(order):
            mark_battery_played(str(room.get("battery_id", "")))
            if not start_next_battery_in_room(room):
                room["finished"] = True
    else:
        # Kukaan pelaaja ei ole enää mukana tässä patterissa -> vaihdetaan seuraavaan patteriin
        mark_battery_played(str(room.get("battery_id", "")))
        if not start_next_battery_in_room(room):
            room["finished"] = True

    save_room(room)
    return redirect(url_for("reveal"))


@app.get("/reveal")
def reveal():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))

    last = room.get("last_result")
    if not last:
        return redirect(url_for("play"))

    my_index = get_player_index(room)
    can_see_answer = (my_index == last.get("for_player_index"))

    # Jos tämä ei ole vastannut pelaaja (eli ruudulla on seuraava vuorossa oleva pelaaja),
    # ohjataan hänet suoraan pelinäkymään ("SINUN VUOROSI")!
    if not can_see_answer:
        if room.get("finished"):
            return redirect(url_for("result"))
        return redirect(url_for("play"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    total = len(order)
    players = room.get("players", [])
    any_eligible_left = any(not p.get("eliminated_battery") for p in players) if players else True
    finished = bool(room.get("finished")) or (not any_eligible_left)
    same_question_remaining = len(room.get("question_answers", [])) > 0

    taken_options = sorted({idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])})
    return render_template(
        "reveal.html",
        battery=battery,
        last=last,
        position=position,
        total=total,
        players=players,
        room=room,
        my_index=my_index,
        can_see_answer=can_see_answer,
        finished=finished,
        same_question_remaining=same_question_remaining,
        taken_options=taken_options,
        score=players[my_index]["score"] if my_index is not None else 0,
        max_score=players[my_index]["max_score"] if my_index is not None else 0,
    )


@app.get("/next")
def next_question():
    room = get_room()
    if not room:
        return redirect(url_for("index"))
    if room.get("finished"):
        return redirect(url_for("result"))
    return redirect(url_for("play"))


@app.post("/quit-battery")
def quit_battery():
    room = get_room()
    if not room:
        return redirect(url_for("index"))
    my_index = get_player_index(room)
    players = room.get("players", [])
    if my_index is not None and 0 <= my_index < len(players):
        players[my_index]["eliminated_battery"] = True
        players[my_index]["quit_battery"] = True
        if int(room.get("current_player", 0)) == my_index:
            nxt = next_eligible_player(room, after_index=my_index)
            if nxt is not None:
                room["current_player"] = nxt

    # Jos kaikki pelaajat ovat lopettaneet tai pudonneet tässä patterissa, siirrytään seuraavaan patteriin
    if not any(not p.get("eliminated_battery") for p in players):
        mark_battery_played(str(room.get("battery_id", "")))
        if start_next_battery_in_room(room):
            save_room(room)
            return redirect(url_for("play"))
        room["finished"] = True
        save_room(room)
        return redirect(url_for("result"))

    save_room(room)
    return redirect(url_for("play"))


@app.get("/result")
def result():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
    if not any(not p.get("eliminated_battery") for p in room.get("players", [])):
        mark_battery_played(str(room.get("battery_id", "")))
        if start_next_battery_in_room(room):
            save_room(room)
            return redirect(url_for("play"))
        room["finished"] = True
        save_room(room)
    if room.get("finished"):
        mark_battery_played(str(room.get("battery_id", "")))
    return render_template("result.html", battery=battery, room=room, game=room, my_index=get_player_index(room))


@app.post("/reset")
def reset():
    session.pop("room_code", None)
    session.pop("player_index", None)
    return redirect(url_for("index"))


@app.post("/reset-played")
def reset_played():
    session.pop("played_batteries", None)
    session.pop("room_code", None)
    session.pop("player_index", None)
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")
