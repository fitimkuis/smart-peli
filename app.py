from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from flask import Flask, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "batteries.json"

app = Flask(__name__)
# Opetuskäyttöön/local demo: vaihda tuotannossa ympäristömuuttujaksi.
app.secret_key = "smart-peli-dev-secret"


def load_batteries() -> list[dict[str, Any]]:
    with DATA_FILE.open(encoding="utf-8") as handle:
        return json.load(handle)


def get_battery(battery_id: str) -> dict[str, Any] | None:
    for battery in load_batteries():
        if battery["id"] == battery_id:
            return battery
    return None


def ensure_game() -> dict[str, Any]:
    game = session.get("game")
    if not isinstance(game, dict):
        game = {}
    # Yhteensopivuus: vanha yhden pelaajan peli.
    if game and "players" not in game:
        game["players"] = [
            {
                "name": "Pelaaja 1",
                "score": int(game.get("score", 0)),
                "max_score": int(game.get("max_score", 0)),
            }
        ]
        game["current_player"] = 0
        game["question_answers"] = []
    return game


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


def question_score(selected: list[int], options: list[dict[str, Any]]) -> dict[str, int]:
    correct_indexes = {i for i, option in enumerate(options) if option["correct"]}
    selected_indexes = set(selected)
    hits = len(correct_indexes & selected_indexes)
    misses = len(selected_indexes - correct_indexes)
    missed_correct = len(correct_indexes - selected_indexes)
    total_correct = len(correct_indexes)
    # Pisteet: osuma +1, väärä valinta -1, minimi 0.
    points = max(0, hits - misses)
    return {
        "hits": hits,
        "misses": misses,
        "missed_correct": missed_correct,
        "total_correct": total_correct,
        "points": points,
        "max_points": total_correct,
    }


@app.get("/")
def index():
    game = session.get("game")
    all_batteries = load_batteries()
    played = set(played_battery_ids())

    # Kun peli on kesken, näytä vain pelattava patteri.
    if isinstance(game, dict) and game.get("battery_id") and not game.get("finished"):
        batteries = [b for b in all_batteries if b["id"] == game.get("battery_id")]
    else:
        batteries = [b for b in all_batteries if b["id"] not in played]

    return render_template(
        "index.html",
        batteries=batteries,
        game=game,
        played_count=len(played),
        total_count=len(all_batteries),
    )


@app.post("/start")
def start_game():
    battery_id = (request.form.get("battery_id") or "").strip()
    all_batteries = load_batteries()
    played = set(played_battery_ids())
    available = [b for b in all_batteries if b["id"] not in played]

    battery = None
    if battery_id:
        battery = next((b for b in available if b["id"] == battery_id), None)
    if battery is None:
        if not available:
            return redirect(url_for("index"))
        battery = random.choice(available)

    try:
        player_count = int(request.form.get("player_count", "1"))
    except ValueError:
        player_count = 1
    player_count = max(1, min(6, player_count))

    players = []
    for i in range(player_count):
        raw_name = (request.form.get(f"player_name_{i}") or "").strip()
        name = raw_name[:30] if raw_name else f"Pelaaja {i + 1}"
        players.append({"name": name, "score": 0, "max_score": 0})

    question_order = list(range(len(battery["questions"])))
    random.shuffle(question_order)
    session["game"] = {
        "battery_id": battery["id"],
        "battery_name": battery["name"],
        "question_order": question_order,
        "position": 0,
        "players": players,
        "current_player": 0,
        "question_answers": [],
        "score": 0,
        "max_score": 0,
        "history": [],
        "finished": False,
    }
    return redirect(url_for("play"))


@app.get("/play")
def play():
    game = ensure_game()
    battery = get_battery(game.get("battery_id", ""))
    if not battery or game.get("finished"):
        return redirect(url_for("index"))

    position = int(game.get("position", 0))
    order = game.get("question_order", [])
    if position >= len(order):
        game["finished"] = True
        session["game"] = game
        return redirect(url_for("result"))

    players = game.get("players", [])
    current_player = int(game.get("current_player", 0))
    if current_player >= len(players):
        current_player = 0
        game["current_player"] = 0

    question = battery["questions"][order[position]]
    total = len(order)
    return render_template(
        "play.html",
        battery=battery,
        question=question,
        position=position + 1,
        total=total,
        players=players,
        current_player=current_player,
        question_answers=game.get("question_answers", []),
        score=game.get("score", 0),
        max_score=game.get("max_score", 0),
    )


@app.post("/answer")
def answer():
    game = ensure_game()
    battery = get_battery(game.get("battery_id", ""))
    if not battery or game.get("finished"):
        return redirect(url_for("index"))

    position = int(game.get("position", 0))
    order = game.get("question_order", [])
    if position >= len(order):
        return redirect(url_for("result"))

    players = game.get("players", [])
    if not players:
        players = [{"name": "Pelaaja 1", "score": 0, "max_score": 0}]
        game["players"] = players
    current_player = int(game.get("current_player", 0))
    if current_player >= len(players):
        current_player = 0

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

    result = question_score(selected, question["options"])
    answers = list(game.get("question_answers", []))
    # Korvaa saman pelaajan vastaus, jos sivu lähetetään uudelleen.
    answers = [a for a in answers if a.get("player_index") != current_player]
    answers.append(
        {
            "player_index": current_player,
            "player_name": players[current_player]["name"],
            "selected": selected,
            "result": result,
        }
    )
    answers.sort(key=lambda item: item.get("player_index", 0))
    game["question_answers"] = answers

    # Jos kaikki pelaajat ovat vastanneet, lukitaan kierros.
    if len(answers) < len(players):
        game["current_player"] = current_player + 1
        session["game"] = game
        return redirect(url_for("play"))

    # Laske pisteet kaikille pelaajille.
    for entry in answers:
        idx = entry["player_index"]
        if 0 <= idx < len(players):
            players[idx]["score"] = int(players[idx].get("score", 0)) + int(
                entry["result"]["points"]
            )
            players[idx]["max_score"] = int(players[idx].get("max_score", 0)) + int(
                entry["result"]["max_points"]
            )

    # Yhden pelaajan yhteensopivuuskentät.
    if len(players) == 1:
        game["score"] = players[0]["score"]
        game["max_score"] = players[0]["max_score"]

    history_entry = {
        "prompt": question["prompt"],
        "options": question["options"],
        "explanation": question.get("explanation", ""),
        "answers": answers,
        # Yhteensopivuus vanhalle yhden pelaajan näkymälle.
        "selected": answers[0]["selected"] if answers else [],
        "result": answers[0]["result"] if answers else question_score([], question["options"]),
    }
    game["history"].append(history_entry)
    game["position"] = position + 1
    game["current_player"] = 0
    game["question_answers"] = []
    game["last_result"] = history_entry
    session["game"] = game
    return redirect(url_for("reveal"))


@app.get("/reveal")
def reveal():
    game = ensure_game()
    battery = get_battery(game.get("battery_id", ""))
    if not battery:
        return redirect(url_for("index"))

    last = game.get("last_result")
    if not last:
        return redirect(url_for("play"))

    position = int(game.get("position", 0))
    total = len(game.get("question_order", []))
    finished = position >= total
    players = game.get("players", [])
    return render_template(
        "reveal.html",
        battery=battery,
        last=last,
        position=position,
        total=total,
        players=players,
        score=game.get("score", 0),
        max_score=game.get("max_score", 0),
        finished=finished,
    )


@app.get("/next")
def next_question():
    game = ensure_game()
    if not game.get("battery_id"):
        return redirect(url_for("index"))
    position = int(game.get("position", 0))
    total = len(game.get("question_order", []))
    if position >= total:
        game["finished"] = True
        session["game"] = game
        return redirect(url_for("result"))
    game["current_player"] = 0
    game["question_answers"] = []
    session["game"] = game
    return redirect(url_for("play"))


@app.get("/result")
def result():
    game = ensure_game()
    battery = get_battery(game.get("battery_id", ""))
    if not battery:
        return redirect(url_for("index"))
    game["finished"] = True
    session["game"] = game
    mark_battery_played(str(game.get("battery_id", "")))
    return render_template(
        "result.html",
        battery=battery,
        game=game,
    )


@app.post("/reset")
def reset():
    session.pop("game", None)
    return redirect(url_for("index"))


@app.post("/reset-played")
def reset_played():
    session.pop("played_batteries", None)
    session.pop("game", None)
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
