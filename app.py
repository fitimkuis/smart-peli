from __future__ import annotations

import json
import os
import random
import re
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
    room["version"] = int(room.get("version", 0)) + 1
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


def active_players(room: dict[str, Any]) -> list[int]:
    return [
        i
        for i, p in enumerate(room.get("players", []))
        if not p.get("eliminated_battery") and not p.get("quit_battery")
    ]


def next_eligible_player(room: dict[str, Any], after_index: int = -1) -> int | None:
    players = room.get("players", [])
    total = len(players)
    if total == 0:
        return None
    for offset in range(1, total + 1):
        idx = (after_index + offset) % total
        p = players[idx]
        if p.get("eliminated_battery") or p.get("quit_battery"):
            continue
        return idx
    return None


def all_players_joined(room: dict[str, Any]) -> bool:
    return all(p.get("joined") for p in room.get("players", []))


def check_target_reached(room: dict[str, Any]) -> bool:
    target = int(room.get("target_score", 15))
    return any(int(p.get("score", 0)) >= target for p in room.get("players", []))


def advance_to_next_battery(room: dict[str, Any]) -> bool:
    played = set(str(x) for x in room.get("played_batteries", []))
    current_id = str(room.get("battery_id", ""))
    if current_id:
        played.add(current_id)
    room["played_batteries"] = sorted(played)

    all_b = load_batteries()
    available = [b for b in all_b if str(b["id"]) not in played]
    if not available:
        room["finished"] = True
        return False

    battery = random.choice(available)
    q_order = list(range(len(battery["questions"])))
    random.shuffle(q_order)

    for p in room.get("players", []):
        p["eliminated_battery"] = False
        p["quit_battery"] = False
        p["battery_score"] = 0

    room["battery_id"] = battery["id"]
    room["battery_name"] = battery["name"]
    room["question_order"] = q_order
    room["position"] = 0
    room["question_answers"] = []
    room["last_result"] = None
    room["player_last_results"] = {}
    room["current_player"] = 0
    return True


def advance_question_or_battery(room: dict[str, Any], battery: dict[str, Any]) -> bool:
    changed = False
    if check_target_reached(room):
        if not room.get("finished"):
            room["finished"] = True
            changed = True
        return changed

    if not active_players(room):
        advance_to_next_battery(room)
        return True

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    question = battery["questions"][order[position]] if position < len(order) else None
    taken = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    options_left = question is not None and len(taken) < len(question["options"])

    if not options_left:
        next_pos = position + 1
        if next_pos >= len(order):
            advance_to_next_battery(room)
            return True
        room["position"] = next_pos
        room["question_answers"] = []
        room["player_last_results"] = {}
        nxt = next_eligible_player(room, after_index=-1)
        if nxt is None:
            advance_to_next_battery(room)
            return True
        room["current_player"] = nxt
        return True

    cur = int(room.get("current_player", 0))
    players = room.get("players", [])
    if cur < 0 or cur >= len(players) or players[cur].get("eliminated_battery") or players[cur].get("quit_battery"):
        nxt = next_eligible_player(room, after_index=cur)
        if nxt is None:
            advance_to_next_battery(room)
            return True
        room["current_player"] = nxt
        changed = True

    return changed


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


def strip_all_auto_refresh(html: str) -> str:
    html = re.sub(r"<meta[^>]*http-equiv=[^>]*refresh[^>]*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"setInterval\s*\([^)]*reload[^)]*\)", "void(0)", html, flags=re.IGNORECASE)
    html = re.sub(r"setTimeout\s*\([^)]*reload[^)]*\)", "void(0)", html, flags=re.IGNORECASE)
    return html


@app.after_request
def after_request_handler(response):
    content_type = response.headers.get("Content-Type", "")
    if not content_type.startswith("text/html"):
        return response
    if "charset=" not in content_type.lower():
        response.headers["Content-Type"] = "text/html; charset=utf-8"

    html = response.get_data(as_text=True)
    html = strip_all_auto_refresh(html)

    path = request.path
    if path == "/":
        target_html = (
            '<div style="margin-top:12px;margin-bottom:12px;">'
            '<label for="target_score" style="display:block;font-weight:600;margin-bottom:4px;">'
            'Pistetavoite (lopettaa koko pelin):</label>'
            '<select id="target_score" name="target_score" '
            'style="width:100%;padding:8px;border-radius:8px;border:1px solid #ccc;">'
            '<option value="15" selected>15 pistettä</option>'
            '<option value="30">30 pistettä</option>'
            '</select></div>'
        )
        if 'name="player_count"' in html and 'name="target_score"' not in html:
            html = html.replace("</form>", target_html + "</form>", 1)

    room = get_room()
    my_index = get_player_index(room) if room else None
    should_poll = False
    if room and my_index is not None:
        if path == "/lobby" and not room.get("started"):
            should_poll = True
        elif path == "/play" and room.get("started") and not room.get("finished"):
            if int(room.get("current_player", 0)) != my_index:
                should_poll = True
        elif path == "/reveal" and room.get("started") and not room.get("finished"):
            if int(room.get("current_player", 0)) != my_index:
                should_poll = True

    if should_poll and "</body>" in html:
        ver = int(room.get("version", 0))
        poll_js = (
            "<script>"
            "(function(){"
            f"var initVer={ver};"
            "function check(){"
            "fetch('/api/state',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){"
            "if(!d||!d.ok)return;"
            "if(d.redirect && window.location.pathname!==d.redirect){window.location.href=d.redirect;return;}"
            "if(d.version!==initVer){window.location.reload();}"
            "}).catch(function(){});"
            "}"
            "setInterval(check,1500);"
            "})();"
            "</script>"
        )
        html = html.replace("</body>", poll_js + "\n</body>", 1)

    response.set_data(html)
    return response


@app.get("/api/state")
def api_state():
    room = get_room()
    if not room:
        return jsonify({"ok": False})
    my_index = get_player_index(room)
    if my_index is None:
        return jsonify({"ok": False})

    redir = None
    if room.get("finished"):
        redir = "/result"
    elif not room.get("started"):
        redir = "/lobby"
    elif int(room.get("current_player", 0)) == my_index:
        redir = "/play"

    return jsonify({
        "ok": True,
        "version": int(room.get("version", 0)),
        "current_player": int(room.get("current_player", 0)),
        "my_index": my_index,
        "redirect": redir,
    })


@app.get("/")
def index():
    room = get_room()
    all_batteries = load_batteries()
    played = set(str(x) for x in room.get("played_batteries", [])) if room else set()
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
    battery = random.choice(all_batteries)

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
            "battery_score": 0,
            "max_score": 0,
            "eliminated_battery": False,
            "quit_battery": False,
            "joined": False,
        })

    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)
    code = make_room_code()
    room = {
        "code": code,
        "battery_id": battery["id"],
        "battery_name": battery["name"],
        "played_batteries": [],
        "target_score": target_score,
        "question_order": question_order,
        "position": 0,
        "players": players,
        "current_player": 0,
        "question_answers": [],
        "history": [],
        "player_last_results": {},
        "finished": False,
        "started": False,
        "version": 1,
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
    if session.get("room_code") == room["code"] and get_player_index(room) is not None:
        return redirect(url_for("lobby"))
    return render_template("join.html", room=room, code=room["code"], error=None)


@app.post("/join/<code>")
def join_room_post(code: str):
    room = load_room((code or "").upper())
    if not room:
        return render_template("join.html", room=None, code=(code or "").upper(), error="Huonetta ei löytynyt."), 404

    raw_name = (request.form.get("player_name") or "").strip()[:30]

    if session.get("room_code") == room["code"]:
        existing_idx = get_player_index(room)
        if existing_idx is not None:
            if raw_name:
                room["players"][existing_idx]["name"] = raw_name
            room["players"][existing_idx]["joined"] = True
            save_room(room)
            return redirect(url_for("lobby"))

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

    changed = advance_question_or_battery(room, battery)
    if changed:
        save_room(room)
    if room.get("finished"):
        return redirect(url_for("result"))

    battery = get_battery(room.get("battery_id", ""))
    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    players = room.get("players", [])
    current_player = int(room.get("current_player", 0))
    my_index = get_player_index(room)

    question = battery["questions"][order[position]]
    total = len(order)
    taken_options = sorted({
        idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])
    })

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
        advance_to_next_battery(room)
        save_room(room)
        return redirect(url_for("result") if room.get("finished") else url_for("play"))

    players = room.get("players", [])
    current_player = int(room.get("current_player", 0))
    my_index = get_player_index(room)
    if my_index is None or my_index != current_player:
        return redirect(url_for("play"))

    if players[current_player].get("eliminated_battery") or players[current_player].get("quit_battery"):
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

    if len(selected) != 1:
        return redirect(url_for("play"))

    taken_options = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    if any(idx in taken_options for idx in selected):
        return redirect(url_for("play"))

    result_data = question_score(selected, question["options"])
    correct_indexes = {i for i, option in enumerate(question["options"]) if option["correct"]}
    is_correct = selected[0] in correct_indexes

    if is_correct:
        players[current_player]["score"] = int(players[current_player].get("score", 0)) + 1
        players[current_player]["battery_score"] = int(players[current_player].get("battery_score", 0)) + 1
    else:
        bat_pts = int(players[current_player].get("battery_score", 0))
        players[current_player]["score"] = max(0, int(players[current_player].get("score", 0)) - bat_pts)
        players[current_player]["battery_score"] = 0
        players[current_player]["eliminated_battery"] = True

    players[current_player]["max_score"] = int(players[current_player].get("max_score", 0)) + 1

    result_data["perfect"] = is_correct
    result_data["points"] = 1 if is_correct else 0

    answer_entry = {
        "player_index": current_player,
        "player_name": players[current_player]["name"],
        "selected": selected,
        "result": result_data,
        "correct": is_correct,
        "eliminated_now": (not is_correct),
    }
    answers = list(room.get("question_answers", []))
    answers.append(answer_entry)
    room["question_answers"] = answers

    last_res = {
        "prompt": question["prompt"],
        "options": question["options"],
        "explanation": question.get("explanation", ""),
        "answer": answer_entry,
        "answers": [answer_entry],
        "selected": selected,
        "result": result_data,
        "player_name": players[current_player]["name"],
        "correct": is_correct,
        "eliminated_now": (not is_correct),
        "for_player_index": current_player,
    }
    room["last_result"] = last_res
    plr_results = dict(room.get("player_last_results", {}))
    plr_results[str(current_player)] = last_res
    room["player_last_results"] = plr_results

    history = list(room.get("history", []))
    history.append({
        "prompt": question["prompt"],
        "options": question["options"],
        "explanation": question.get("explanation", ""),
        "answers": [answer_entry],
        "selected": selected,
        "result": result_data,
        "player_name": players[current_player]["name"],
        "player_index": current_player,
    })
    room["history"] = history

    if check_target_reached(room):
        room["finished"] = True
        save_room(room)
        return redirect(url_for("result"))

    nxt = next_eligible_player(room, after_index=current_player)
    if nxt is not None:
        room["current_player"] = nxt

    advance_question_or_battery(room, battery)
    save_room(room)

    if room.get("finished"):
        return redirect(url_for("result"))
    if int(room.get("current_player", 0)) == my_index:
        return redirect(url_for("play"))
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
    if my_index is not None and int(room.get("current_player", 0)) == my_index:
        return redirect(url_for("play"))

    plr_results = room.get("player_last_results", {})
    last = plr_results.get(str(my_index)) if my_index is not None else None
    if not last:
        last = room.get("last_result")
    if not last:
        return redirect(url_for("play"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    total = len(order)
    players = room.get("players", [])
    can_see_answer = (my_index == last.get("for_player_index"))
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
        finished=False,
        same_question_remaining=True,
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
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room:
        return redirect(url_for("index"))

    my_index = get_player_index(room)
    players = room.get("players", [])
    if my_index is not None and 0 <= my_index < len(players):
        players[my_index]["eliminated_battery"] = True
        players[my_index]["quit_battery"] = True

    if battery:
        advance_question_or_battery(room, battery)
    else:
        advance_to_next_battery(room)

    save_room(room)
    if room.get("finished"):
        return redirect(url_for("result"))
    if my_index is not None and int(room.get("current_player", 0)) == my_index:
        return redirect(url_for("play"))
    return redirect(url_for("reveal"))


@app.get("/result")
def result():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
    if not room.get("finished"):
        return redirect(url_for("play"))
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
