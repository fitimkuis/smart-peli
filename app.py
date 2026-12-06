from __future__ import annotations

import json
import os
import random
import secrets
import sqlite3
import string
from pathlib import Path
from typing import Any

from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for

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


def played_battery_ids(room: dict[str, Any] | None = None) -> list[str]:
    played = session.get("played_batteries", [])
    res = [str(item) for item in played] if isinstance(played, list) else []
    if room and isinstance(room.get("played_batteries"), list):
        for b in room["played_batteries"]:
            if str(b) not in res:
                res.append(str(b))
    return res


def mark_battery_played(battery_id: str, room: dict[str, Any] | None = None) -> None:
    played = played_battery_ids(room)
    if battery_id and battery_id not in played:
        played.append(battery_id)
        session["played_batteries"] = played
    if room is not None:
        r_played = room.get("played_batteries", [])
        if not isinstance(r_played, list):
            r_played = []
        if battery_id and battery_id not in r_played:
            r_played.append(battery_id)
        room["played_batteries"] = r_played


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


def compute_room_state_token(room: dict[str, Any]) -> str:
    return (
        f"{room.get('code')}:{room.get('started')}:{room.get('finished')}:"
        f"{room.get('battery_id')}:{room.get('position')}:{room.get('current_player')}:"
        f"{len(room.get('question_answers', []))}:{sum(1 for p in room.get('players', []) if p.get('joined'))}"
    )


def advance_to_next_battery_or_finish(room: dict[str, Any]) -> bool:
    target = int(room.get("target_score", 15))
    players = room.get("players", [])
    if any(int(p.get("score", 0)) >= target for p in players):
        room["finished"] = True
        mark_battery_played(str(room.get("battery_id", "")), room)
        return False

    mark_battery_played(str(room.get("battery_id", "")), room)
    all_batteries = load_batteries()
    played = set(played_battery_ids(room))
    available = [b for b in all_batteries if b["id"] not in played]
    if not available:
        room["finished"] = True
        return False

    battery = random.choice(available)
    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)

    for p in players:
        p["eliminated_battery"] = False
        p["quit_battery"] = False

    room["battery_id"] = battery["id"]
    room["battery_name"] = battery["name"]
    room["question_order"] = question_order
    room["position"] = 0
    room["question_answers"] = []
    room["last_result"] = None
    room["current_player"] = 0
    room["finished"] = False
    return True


@app.after_request
def ensure_utf8_charset(response):
    content_type = response.headers.get("Content-Type", "")
    if content_type.startswith("text/html") and "charset=" not in content_type.lower():
        response.headers["Content-Type"] = "text/html; charset=utf-8"

    if content_type.startswith("text/html") and response.status_code == 200:
        try:
            html = response.get_data(as_text=True)
            if request.path == "/":
                target_block = (
                    '<div style="margin: 14px 0;">'
                    '<label for="target_score" style="display:block;font-weight:600;margin-bottom:6px;">'
                    'Pistetavoite (lopettaa koko pelin):</label>'
                    '<select id="target_score" name="target_score" '
                    'style="padding:8px 12px;border-radius:8px;border:1px solid #cbd5e1;font-size:1rem;width:100%;max-width:260px;">'
                    '<option value="15" selected>15 pistettä</option>'
                    '<option value="30">30 pistettä</option>'
                    '</select></div>'
                )
                if 'action="/create-room"' in html and 'name="target_score"' not in html:
                    idx = html.find('action="/create-room"')
                    btn_idx = html.find("<button", idx)
                    if btn_idx != -1:
                        html = html[:btn_idx] + target_block + html[btn_idx:]
                        response.set_data(html)
            elif request.path in ("/lobby", "/play", "/reveal"):
                room = get_room()
                if room and "</body>" in html and "smartpeli-poller" not in html:
                    initial_state = compute_room_state_token(room)
                    poll_script = (
                        f'<script id="smartpeli-poller" data-state="{initial_state}">'
                        "(function(){"
                        "var el=document.getElementById('smartpeli-poller');"
                        "var initialState=el?el.getAttribute('data-state'):'';"
                        "function checkState(){"
                        "fetch('/api/state',{cache:'no-store'})"
                        ".then(function(r){return r.json();})"
                        ".then(function(d){"
                        "if(!d||!d.ok)return;"
                        "if(d.finished&&window.location.pathname!=='/result'){window.location.replace('/result');return;}"
                        "if(d.started&&window.location.pathname==='/lobby'){window.location.replace('/play');return;}"
                        "if(d.is_my_turn&&window.location.pathname!=='/play'){window.location.replace('/play');return;}"
                        "if(d.state!==initialState){window.location.reload();}"
                        "}).catch(function(){});"
                        "}"
                        "setTimeout(checkState,250);"
                        "setInterval(checkState,800);"
                        "})();"
                        "</script>"
                    )
                    html = html.replace("</body>", poll_script + "\n</body>")
                    response.set_data(html)
        except Exception:
            pass
    return response


@app.get("/api/state")
def api_state():
    room = get_room()
    if not room:
        return jsonify({"ok": False})
    my_index = get_player_index(room)
    current_player = int(room.get("current_player", 0))
    return jsonify({
        "ok": True,
        "state": compute_room_state_token(room),
        "started": bool(room.get("started")),
        "finished": bool(room.get("finished")),
        "current_player": current_player,
        "my_index": my_index,
        "is_my_turn": (my_index is not None and my_index == current_player and bool(room.get("started")) and not bool(room.get("finished"))),
    })


@app.get("/")
def index():
    room = get_room()
    all_batteries = load_batteries()
    played = set(played_battery_ids(room))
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
        session.pop("played_batteries", None)
        available = all_batteries
    if not available:
        return redirect(url_for("index"))
    battery = random.choice(available)

    try:
        player_count = int(request.form.get("player_count", "2"))
    except ValueError:
        player_count = 2
    player_count = max(2, min(8, player_count))

    try:
        target_score = int(request.form.get("target_score", "15"))
    except ValueError:
        target_score = 15
    if target_score not in (15, 30):
        target_score = 15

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
        "target_score": target_score,
        "played_batteries": [],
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

    # Jos pelaaja on jo samalla selaimella tässä huoneessa, ohjataan suoraan aulaan/peliin
    current_room_code = (session.get("room_code") or "").upper()
    existing_idx = get_player_index(room)
    if current_room_code == room["code"] and existing_idx is not None:
        if room.get("started"):
            return redirect(url_for("play"))
        return redirect(url_for("lobby"))

    return render_template("join.html", room=room, code=room["code"], error=None)


@app.post("/join/<code>")
def join_room_post(code: str):
    room = load_room((code or "").upper())
    if not room:
        return render_template("join.html", room=None, code=(code or "").upper(), error="Huonetta ei löytynyt."), 404

    current_room_code = (session.get("room_code") or "").upper()
    raw_name = (request.form.get("player_name") or "").strip()[:30]

    # Jos sama selain on jo liittynyt tähän huoneeseen (esim. tuplaklikkaus mobiililla tai huoneen luoja)
    if current_room_code == room["code"]:
        existing_idx = get_player_index(room)
        if existing_idx is not None:
            if raw_name and existing_idx != 0:
                room["players"][existing_idx]["name"] = raw_name
            room["players"][existing_idx]["joined"] = True
            save_room(room)
            if room.get("started"):
                return redirect(url_for("play"))
            return redirect(url_for("lobby"))
    elif current_room_code:
        session.pop("room_code", None)
        session.pop("player_index", None)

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
    if room.get("started"):
        return redirect(url_for("play"))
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

    target = int(room.get("target_score", 15))
    players = room.get("players", [])
    if any(int(p.get("score", 0)) >= target for p in players):
        room["finished"] = True
        mark_battery_played(str(room.get("battery_id", "")), room)
        save_room(room)
        return redirect(url_for("result"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    if position >= len(order) or not any(not p.get("eliminated_battery") for p in players):
        if advance_to_next_battery_or_finish(room):
            save_room(room)
            return redirect(url_for("play"))
        save_room(room)
        return redirect(url_for("result"))

    current_player = int(room.get("current_player", 0))
    if current_player >= len(players) or players[current_player].get("eliminated_battery"):
        nxt = next_eligible_player(room, after_index=current_player)
        if nxt is None:
            if advance_to_next_battery_or_finish(room):
                save_room(room)
                return redirect(url_for("play"))
            save_room(room)
            return redirect(url_for("result"))
        current_player = nxt
        room["current_player"] = current_player
        save_room(room)

    question = battery["questions"][order[position]]
    taken_options = sorted({
        idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])
    })
    if len(taken_options) >= len(question["options"]):
        room["position"] = position + 1
        room["question_answers"] = []
        if int(room.get("position", 0)) >= len(order):
            advance_to_next_battery_or_finish(room)
        save_room(room)
        if room.get("finished"):
            return redirect(url_for("result"))
        return redirect(url_for("play"))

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
        if advance_to_next_battery_or_finish(room):
            save_room(room)
            return redirect(url_for("play"))
        save_room(room)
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

    taken_options = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    if not selected or any(idx in taken_options for idx in selected):
        return redirect(url_for("play"))

    result = question_score(selected, question["options"])
    correct_indexes = {i for i, option in enumerate(question["options"]) if option["correct"]}
    is_correct = len(selected) == 1 and selected[0] in correct_indexes

    if is_correct:
        players[current_player]["score"] = int(players[current_player].get("score", 0)) + 1
    else:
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

    target = int(room.get("target_score", 15))
    if any(int(p.get("score", 0)) >= target for p in players):
        room["finished"] = True
        mark_battery_played(str(room.get("battery_id", "")), room)
        save_room(room)
        return redirect(url_for("result"))

    all_taken = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    options_left = len(all_taken) < len(question["options"])
    nxt = next_eligible_player(room, after_index=current_player)

    if nxt is None:
        if advance_to_next_battery_or_finish(room):
            save_room(room)
            return redirect(url_for("play"))
        save_room(room)
        return redirect(url_for("result"))

    if options_left:
        room["current_player"] = nxt
    else:
        room["position"] = position + 1
        room["question_answers"] = []
        room["current_player"] = nxt
        if int(room.get("position", 0)) >= len(order):
            if advance_to_next_battery_or_finish(room):
                save_room(room)
                return redirect(url_for("play"))
            save_room(room)
            return redirect(url_for("result"))

    save_room(room)
    return redirect(url_for("reveal"))


@app.get("/reveal")
def reveal():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
    if room.get("finished"):
        return redirect(url_for("result"))

    my_index = get_player_index(room)
    current_player = int(room.get("current_player", 0))
    players = room.get("players", [])

    if my_index is not None and my_index == current_player and not players[my_index].get("eliminated_battery"):
        return redirect(url_for("play"))

    last = room.get("last_result")
    if not last:
        return redirect(url_for("play"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    total = len(order)

    question = battery["questions"][order[position]] if position < len(order) else None
    taken = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    options_left = bool(question and len(taken) < len(question["options"]))
    any_eligible_left = any(not p.get("eliminated_battery") for p in players) if players else False
    same_question_remaining = options_left and any_eligible_left

    can_see_answer = (my_index == last.get("for_player_index"))
    taken_options = sorted(taken)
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
        finished=False,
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

    my_index = get_player_index(room)
    current_player = int(room.get("current_player", 0))
    if my_index is not None and my_index == current_player:
        return redirect(url_for("play"))

    return redirect(url_for("reveal"))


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

    if not any(not p.get("eliminated_battery") for p in players):
        if advance_to_next_battery_or_finish(room):
            save_room(room)
            return redirect(url_for("play"))
        save_room(room)
        return redirect(url_for("result"))

    current_player = int(room.get("current_player", 0))
    if current_player == my_index:
        nxt = next_eligible_player(room, after_index=current_player)
        if nxt is not None:
            room["current_player"] = nxt
    save_room(room)
    return redirect(url_for("play"))


@app.get("/result")
def result():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
    if room.get("finished"):
        mark_battery_played(str(room.get("battery_id", "")), room)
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
