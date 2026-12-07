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


def is_player_active(player: dict[str, Any]) -> bool:
    return not player.get("eliminated_battery") and not player.get("quit_battery")


def next_eligible_player(room: dict[str, Any], after_index: int = -1) -> int | None:
    players = room.get("players", [])
    total = len(players)
    if total == 0:
        return None
    for offset in range(1, total + 1):
        idx = (after_index + offset) % total
        if is_player_active(players[idx]):
            return idx
    return None


def all_players_joined(room: dict[str, Any]) -> bool:
    return all(p.get("joined") for p in room.get("players", []))


def check_target_reached(room: dict[str, Any]) -> bool:
    target = int(room.get("target_score", 15))
    for p in room.get("players", []):
        if int(p.get("score", 0)) >= target:
            return True
    return False


def advance_to_next_battery(room: dict[str, Any]) -> bool:
    played = set(room.get("played_batteries", []))
    current_bid = str(room.get("battery_id", ""))
    if current_bid:
        played.add(current_bid)
    room["played_batteries"] = list(played)

    if check_target_reached(room):
        room["finished"] = True
        return False

    all_batteries = load_batteries()
    room_level = room.get("level")
    if room_level in (1, 2, 3):
        all_batteries = [b for b in all_batteries if int(b.get("level", 1)) == int(room_level)]
    available = [b for b in all_batteries if str(b["id"]) not in played]
    if not available:
        # Tason patterit pelattu läpi mutta tavoitetta ei saavutettu -> aloitetaan kierros alusta
        played = {current_bid} if current_bid else set()
        room["played_batteries"] = list(played)
        available = [b for b in all_batteries if str(b["id"]) not in played]
    if not available:
        room["finished"] = True
        return False

    battery = random.choice(available)
    if room.get("test_mode"):
        test_battery = next((b for b in load_batteries() if str(b.get("id")) == "test-skenaariot"), None)
        if test_battery:
            battery = test_battery
    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)

    for p in room.get("players", []):
        p["battery_score"] = 0
        p["eliminated_battery"] = False
        p["quit_battery"] = False

    # Uusi patteri alkaa seuraavasta vuorossa olevasta pelaajasta
    prev_player = int(room.get("last_actor", room.get("current_player", 0)))
    total_players = len(room.get("players", []))
    start_player = (prev_player + 1) % total_players if total_players > 0 else 0

    room["battery_id"] = battery["id"]
    room["battery_name"] = battery["name"]
    room["question_order"] = question_order
    room["position"] = 0
    room["question_answers"] = []
    room["last_result"] = None
    room["player_results"] = {}
    room["battery_over_pending"] = False
    room["current_player"] = start_player
    return True


def room_state_signature(room: dict[str, Any], my_index: int | None) -> str:
    players = room.get("players", [])
    players_sig = ",".join(
        f"{p.get('joined')}:{p.get('eliminated_battery')}:{p.get('quit_battery')}:{p.get('score')}"
        for p in players
    )
    return (
        f"{room.get('battery_id')}|"
        f"{room.get('started')}|"
        f"{room.get('finished')}|"
        f"{room.get('battery_over_pending')}|"
        f"{room.get('position')}|"
        f"{room.get('current_player')}|"
        f"{len(room.get('question_answers', []))}|"
        f"{my_index}|"
        f"{players_sig}"
    )


@app.after_request
def inject_ui_and_polling(response):
    content_type = response.headers.get("Content-Type", "")
    if content_type.startswith("text/html") and "charset=" not in content_type.lower():
        response.headers["Content-Type"] = "text/html; charset=utf-8"

    if not content_type.startswith("text/html") or response.status_code != 200:
        return response

    html = response.get_data(as_text=True)

    # Poistetaan vanhat HTML-tiedostoissa olevat automaattipäivitykset
    html = re.sub(r'<meta[^>]*http-equiv=["\']?refresh["\']?[^>]*>', "", html, flags=re.IGNORECASE)

    path = request.path
    room = get_room()
    my_index = get_player_index(room) if room else None

    # Lisätään etusivulle pistetavoitteen valinta (15 tai 30 pistettä)
    if path == "/" and 'name="target_score"' not in html:
        target_widget = (
            '<div style="margin: 14px 0; padding: 12px; border: 1px solid #d0d7de; border-radius: 10px; background: #f8fafc;">'
            '<label for="target_score" style="display:block; font-weight:600; margin-bottom:6px;">'
            'Pistetavoite (lopettaa koko pelin):</label>'
            '<select id="target_score" name="target_score" style="padding:8px 12px; border-radius:8px; border:1px solid #cbd5e1; font-size:15px; width:100%; max-width:260px;">'
            '<option value="15" selected>15 pistettä</option>'
            '<option value="30">30 pistettä</option>'
            '</select></div>'
        )
        if "</form>" in html:
            html = html.replace("</form>", target_widget + "</form>", 1)

    # Varmistetaan väärän vastauksen ja pisteiden nollaantumisen selkeä ilmoitus tulosruudulla
    if path == "/reveal" and room and my_index is not None:
        player_results = room.get("player_results", {})
        my_res = player_results.get(str(my_index)) or room.get("last_result") or {}
        if my_res and not my_res.get("correct", True):
            lost = int(my_res.get("lost_points", 0))
            banner = (
                '<div style="margin:14px 0; padding:14px 16px; border-radius:10px; '
                'background:#fee2e2; border:2px solid #dc2626; color:#991b1b; font-weight:700; font-size:16px;">'
                f'Väärin! Kaikki pisteesi nollautuivat (-{lost} p) ja putosit tästä patterista.'
                '</div>'
            )
            if "<h1" in html:
                html = html.replace("</h1>", "</h1>" + banner, 1)

    # Päätetään tarvitaanko taustapollaus: EI KOSKAAN silloin kun pelaajalla on SINUN VUOROSI!
    should_poll = False
    if room and not room.get("finished"):
        if path == "/lobby" and not room.get("started"):
            should_poll = True
        elif path == "/play" and room.get("started"):
            if my_index is not None and int(room.get("current_player", 0)) != my_index:
                should_poll = True
        elif path == "/reveal" and room.get("started"):
            if room.get("battery_over_pending") or (my_index is not None and int(room.get("current_player", 0)) != my_index):
                should_poll = True

    if should_poll and room and "</body>" in html:
        sig = room_state_signature(room, my_index)
        poll_script = f"""
<script>
(function() {{
  const initialSig = {json.dumps(sig)};
  async function checkState() {{
    try {{
      const res = await fetch('/api/state', {{ cache: 'no-store' }});
      if (!res.ok) return;
      const data = await res.json();
      if (data.finished) {{
        window.location.href = '/result';
        return;
      }}
      if (data.started && window.location.pathname === '/lobby') {{
        window.location.href = '/play';
        return;
      }}
      if (data.started && data.battery_over_pending && !data.finished) {{
        if (window.location.pathname === '/reveal') {{
          window.location.href = '/next';
        }} else {{
          window.location.href = '/play';
        }}
        return;
      }}
      if (data.started && data.is_my_turn && !data.battery_over_pending) {{
        if (window.location.pathname !== '/play') {{
          window.location.href = '/play';
        }} else if (data.sig !== initialSig) {{
          window.location.reload();
        }}
        return;
      }}
      if (data.sig !== initialSig) {{
        window.location.reload();
      }}
    }} catch (e) {{}}
  }}
  setInterval(checkState, 1200);
}})();
</script>
"""
        html = html.replace("</body>", poll_script + "\n</body>")

    response.set_data(html)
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
        "started": bool(room.get("started")),
        "finished": bool(room.get("finished")),
        "battery_over_pending": bool(room.get("battery_over_pending")),
        "current_player": current_player,
        "is_my_turn": (my_index is not None and my_index == current_player),
        "sig": room_state_signature(room, my_index),
    })


@app.get("/")
def index():
    room = get_room()
    all_batteries = load_batteries()
    played = set(room.get("played_batteries", [])) if room else set()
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
    if not all_batteries:
        return redirect(url_for("index"))

    try:
        level = int(request.form.get("level", "1"))
    except ValueError:
        level = 1
    if level not in (1, 2, 3):
        level = 1

    test_mode = request.form.get("test_mode") == "1"
    test_battery = next((b for b in all_batteries if str(b.get("id")) == "test-skenaariot"), None)

    level_batteries = [b for b in all_batteries if int(b.get("level", 1)) == level]
    if not level_batteries:
        level_batteries = all_batteries
    battery = random.choice(level_batteries)
    if test_mode and test_battery:
        battery = test_battery
        level = int(test_battery.get("level", level))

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
        "level": level,
        "test_mode": bool(test_mode),
        "question_order": question_order,
        "position": 0,
        "players": players,
        "current_player": 0,
        "question_answers": [],
        "history": [],
        "played_batteries": [],
        "target_score": target_score,
        "player_results": {},
        "battery_over_pending": False,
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

    if session.get("room_code", "").upper() == room["code"]:
        idx = get_player_index(room)
        if idx is not None:
            return redirect(url_for("play" if room.get("started") else "lobby"))

    return render_template("join.html", room=room, code=room["code"], error=None)


@app.post("/join/<code>")
def join_room_post(code: str):
    room = load_room((code or "").upper())
    if not room:
        return render_template("join.html", room=None, code=(code or "").upper(), error="Huonetta ei löytynyt."), 404

    raw_name = (request.form.get("player_name") or "").strip()[:30]

    # Suoja tuplaklikkauksia ja huoneen luojan vahinkoklikkauksia vastaan
    if session.get("room_code", "").upper() == room["code"]:
        existing_idx = get_player_index(room)
        if existing_idx is not None:
            if raw_name and existing_idx != 0:
                room["players"][existing_idx]["name"] = raw_name
                save_room(room)
            return redirect(url_for("play" if room.get("started") else "lobby"))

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

    my_index = get_player_index(room)
    if room.get("battery_over_pending"):
        if my_index is not None and str(my_index) in room.get("player_results", {}):
            return redirect(url_for("reveal"))
        advance_to_next_battery(room)
        save_room(room)
        if room.get("finished"):
            return redirect(url_for("result"))
        battery = get_battery(room.get("battery_id", ""))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    if position >= len(order):
        advance_to_next_battery(room)
        save_room(room)
        if room.get("finished"):
            return redirect(url_for("result"))
        battery = get_battery(room.get("battery_id", ""))
        position = 0
        order = room.get("question_order", [])

    players = room.get("players", [])
    if not any(is_player_active(p) for p in players):
        advance_to_next_battery(room)
        save_room(room)
        if room.get("finished"):
            return redirect(url_for("result"))
        battery = get_battery(room.get("battery_id", ""))
        position = 0
        order = room.get("question_order", [])

    question = battery["questions"][order[position]]
    taken_options = sorted({
        idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])
    })
    if len(taken_options) >= len(question["options"]):
        room["position"] = position + 1
        room["question_answers"] = []
        if room["position"] >= len(order):
            advance_to_next_battery(room)
        save_room(room)
        return redirect(url_for("result" if room.get("finished") else "play"))

    current_player = int(room.get("current_player", 0))
    if current_player >= len(players) or not is_player_active(players[current_player]):
        nxt = next_eligible_player(room, after_index=current_player)
        if nxt is None:
            advance_to_next_battery(room)
            save_room(room)
            return redirect(url_for("result" if room.get("finished") else "play"))
        current_player = nxt
        room["current_player"] = current_player
        save_room(room)

    # Jos vain yksi aktiivinen pelaaja on jäljellä, varmista että vuoro on hänellä
    active_indexes = [i for i, p in enumerate(players) if is_player_active(p)]
    if len(active_indexes) == 1 and current_player != active_indexes[0]:
        current_player = active_indexes[0]
        room["current_player"] = current_player
        save_room(room)

    total = len(order)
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
        return redirect(url_for("play"))

    players = room.get("players", [])
    current_player = int(room.get("current_player", 0))
    my_index = get_player_index(room)
    if my_index is None or my_index != current_player:
        return redirect(url_for("play"))

    if not is_player_active(players[current_player]):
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

    lost_points = 0
    if is_correct:
        players[current_player]["score"] = int(players[current_player].get("score", 0)) + 1
        players[current_player]["battery_score"] = int(players[current_player].get("battery_score", 0)) + 1
    else:
        lost_points = int(players[current_player].get("score", 0))
        players[current_player]["score"] = 0
        players[current_player]["battery_score"] = 0
        players[current_player]["eliminated_battery"] = True
    players[current_player]["max_score"] = int(players[current_player].get("max_score", 0)) + 1

    result["perfect"] = is_correct
    result["points"] = 1 if is_correct else 0
    room["last_actor"] = current_player

    answer_entry = {
        "player_index": current_player,
        "player_name": players[current_player]["name"],
        "selected": selected,
        "result": result,
        "correct": is_correct,
        "eliminated_now": (not is_correct),
        "lost_points": lost_points,
    }
    answers = list(room.get("question_answers", []))
    answers.append(answer_entry)
    room["question_answers"] = answers

    res_payload = {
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
        "lost_points": lost_points,
        "for_player_index": current_player,
    }
    room["last_result"] = res_payload
    player_results = dict(room.get("player_results", {}))
    player_results[str(current_player)] = res_payload
    room["player_results"] = player_results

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

    # Tarkistetaan täyttyikö koko pelin pistetavoite (15 tai 30 pistettä)
    if check_target_reached(room):
        room["finished"] = True
        save_room(room)
        return redirect(url_for("reveal"))

    # Tarkistetaan loppuiko kysymyksen vaihtoehdot tai putosiko viimeinenkin pelaaja
    new_taken = {idx for ans in room.get("question_answers", []) for idx in ans.get("selected", [])}
    options_left = len(new_taken) < len(question["options"])
    nxt = next_eligible_player(room, after_index=current_player)

    if nxt is None:
        # Kukaan ei ole enää mukana tässä patterissa -> näytetään väärän vastauksen tulos ennen seuraavaa patteria
        room["battery_over_pending"] = True
    elif not options_left:
        # Kysymyksen kaikki vaihtoehdot käyty läpi -> siirrytään seuraavaan kysymykseen tai patteriin
        if position + 1 >= len(order):
            room["battery_over_pending"] = True
        else:
            room["position"] = position + 1
            room["question_answers"] = []
            # Uusi kysymys: kaikki patterissa mukana olevat (ei luovuttaneet) palaavat vuoroon
            for p in players:
                if not p.get("quit_battery"):
                    p["eliminated_battery"] = False
            nxt_q = next_eligible_player(room, after_index=current_player)
            room["current_player"] = nxt_q if nxt_q is not None else next_eligible_player(room, after_index=-1) or 0
    else:
        # Kysymyksessä on vielä vaihtoehtoja ja aktiivisia pelaajia -> vuoro siirtyy seuraavalle (myös sama pelaaja, jos muut putosivat)
        room["current_player"] = nxt

    save_room(room)
    return redirect(url_for("reveal"))


@app.get("/reveal")
def reveal():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))

    my_index = get_player_index(room)
    current_player = int(room.get("current_player", 0))

    # Jos vuoro on jo palautunut tälle pelaajalle eikä patteri ole päättymässä, mennään suoraan SINUN VUOROSI -ruutuun
    if (
            not room.get("finished")
            and not room.get("battery_over_pending")
            and my_index is not None
            and my_index == current_player
    ):
        return redirect(url_for("play"))

    player_results = room.get("player_results", {})
    last = (player_results.get(str(my_index)) if my_index is not None else None) or room.get("last_result")
    if not last:
        return redirect(url_for("play"))

    position = int(room.get("position", 0))
    order = room.get("question_order", [])
    total = len(order)
    players = room.get("players", [])

    same_question_remaining = (not room.get("battery_over_pending")) and any(is_player_active(p) for p in players)
    finished = bool(room.get("finished"))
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

    if room.get("battery_over_pending"):
        advance_to_next_battery(room)
        save_room(room)
        return redirect(url_for("result" if room.get("finished") else "play"))

    return redirect(url_for("play"))


@app.post("/quit-battery")
def quit_battery():
    room = get_room()
    if not room:
        return redirect(url_for("index"))
    my_index = get_player_index(room)
    players = room.get("players", [])
    if my_index is not None and 0 <= my_index < len(players):
        players[my_index]["quit_battery"] = True
        players[my_index]["battery_score"] = 0
        room["last_actor"] = my_index

    nxt = next_eligible_player(room, after_index=my_index if my_index is not None else -1)
    if nxt is None:
        advance_to_next_battery(room)
        save_room(room)
        return redirect(url_for("result" if room.get("finished") else "play"))

    if int(room.get("current_player", 0)) == my_index:
        room["current_player"] = nxt
    save_room(room)
    return redirect(url_for("play"))


@app.get("/result")
def result():
    room = get_room()
    battery = get_battery(room.get("battery_id", "")) if room else None
    if not room or not battery:
        return redirect(url_for("index"))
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
