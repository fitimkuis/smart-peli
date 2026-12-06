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


@app.after_request
def ensure_utf8_charset(response):
    content_type = response.headers.get("Content-Type", "")
    if content_type.startswith("text/html") and "charset=" not in content_type.lower():
        response.headers["Content-Type"] = "text/html; charset=utf-8"
    return response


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


def question_score(selected: list[int], options: list[dict[str, Any]]) -> dict[str, int | bool]:
    correct_indexes = {i for i, option in enumerate(options) if option["correct"]}
    selected_indexes = set(selected)
    hits = len(correct_indexes & selected_indexes)
    misses = len(selected_indexes - correct_indexes)
    missed_correct = len(correct_indexes - selected_indexes)
    total_correct = len(correct_indexes)
    perfect = misses == 0 and missed_correct == 0 and total_correct > 0
    # Pisteytys: täysin oikein = +1 piste, muuten pelaaja menettää kaikki pisteensä.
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


def eligible_player_indexes(game: dict[str, Any], for_question: bool = False) -> list[int]:
    players = game.get("players", [])
    answered = {a.get("player_index") for a in game.get("question_answers", [])}
    result: list[int] = []
    for idx, player in enumerate(players):
        if player.get("eliminated_battery"):
            continue
        if for_question and idx in answered:
            continue
        result.append(idx)
    return result


def next_eligible_player(game: dict[str, Any], after_index: int = -1) -> int | None:
    players = game.get("players", [])
    answered = {a.get("player_index") for a in game.get("question_answers", [])}
    total = len(players)
    for offset in range(1, total + 1):
        idx = (after_index + offset) % total
        player = players[idx]
        if player.get("eliminated_battery"):
            continue
        if idx in answered:
            continue
        return idx
    return None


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
        players.append(
            {"name": name, "score": 0, "max_score": 0, "eliminated_battery": False}
        )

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

    # Jos kukaan ei ole enää mukana tässä patterissa, lopeta.
    if players and not any(not p.get("eliminated_battery") for p in players):
        game["finished"] = True
        session["game"] = game
        return redirect(url_for("result"))

    # Valitse seuraava pelaaja, joka ei ole vastannut tähän kysymykseen
    # eikä ole pudonnut patterista.
    current_player = int(game.get("current_player", 0))
    answered = {a.get("player_index") for a in game.get("question_answers", [])}
    if (
        current_player >= len(players)
        or players[current_player].get("eliminated_battery")
        or current_player in answered
    ):
        nxt = next_eligible_player(game, after_index=current_player - 1)
        if nxt is None:
            # Kaikki kelvolliset ovat vastanneet tähän kysymykseen.
            session["game"] = game
            return redirect(url_for("next_question"))
        current_player = nxt
        game["current_player"] = current_player
        session["game"] = game

    question = battery["questions"][order[position]]
    total = len(order)
    taken_options = sorted(
        {
            idx
            for ans in game.get("question_answers", [])
            for idx in ans.get("selected", [])
        }
    )
    return render_template(
        "play.html",
        battery=battery,
        question=question,
        position=position + 1,
        total=total,
        players=players,
        current_player=current_player,
        question_answers=game.get("question_answers", []),
        taken_options=taken_options,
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
        players = [{"name": "Pelaaja 1", "score": 0, "max_score": 0, "eliminated_battery": False}]
        game["players"] = players

    current_player = int(game.get("current_player", 0))
    if current_player < 0 or current_player >= len(players):
        return redirect(url_for("play"))

    # Estä uudelleenvastaus / pudonneen pelaajan vastaus.
    answered = {a.get("player_index") for a in game.get("question_answers", [])}
    if current_player in answered or players[current_player].get("eliminated_battery"):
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

    # Estä valinta, jonka aiempi pelaaja on jo valinnut tässä kysymyksessä.
    taken_options = {
        idx
        for ans in game.get("question_answers", [])
        for idx in ans.get("selected", [])
    }
    if any(idx in taken_options for idx in selected):
        return redirect(url_for("play"))

    result = question_score(selected, question["options"])
    is_correct = bool(result.get("perfect"))

    # Pisteytys: oikein +1 piste, väärin nollaa kaikki aiemmat pisteet.
    if is_correct:
        players[current_player]["score"] = int(players[current_player].get("score", 0)) + 1
    else:
        players[current_player]["score"] = 0
        players[current_player]["eliminated_battery"] = True

    players[current_player]["max_score"] = int(players[current_player].get("max_score", 0)) + 1

    # Yhden pelaajan yhteensopivuuskentät.
    if len(players) == 1:
        game["score"] = players[0]["score"]
        game["max_score"] = players[0]["max_score"]

    answer_entry = {
        "player_index": current_player,
        "player_name": players[current_player]["name"],
        "selected": selected,
        "result": result,
        "correct": is_correct,
        "eliminated_now": (not is_correct),
    }

    answers = list(game.get("question_answers", []))
    answers = [a for a in answers if a.get("player_index") != current_player]
    answers.append(answer_entry)
    answers.sort(key=lambda item: item.get("player_index", 0))
    game["question_answers"] = answers

    # Tallenna vastauksen paljastus (vain tämän pelaajan vastaus näkyy).
    last_result = {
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
    }
    game["last_result"] = last_result

    # Lisää historian merkintä (yksi rivi per vastaus) tulossivua varten.
    history = list(game.get("history", []))
    history.append(
        {
            "prompt": question["prompt"],
            "options": question["options"],
            "explanation": question.get("explanation", ""),
            "answers": [answer_entry],
            "selected": selected,
            "result": result,
            "player_name": players[current_player]["name"],
        }
    )
    game["history"] = history

    # Merkitse tämä pelaaja käsitellyksi tässä kysymyksessä.
    game["current_player"] = current_player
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
    players = game.get("players", [])
    current_player = int(game.get("current_player", 0))

    # Onko samaan kysymykseen vielä vastaamattomia (ei-pudonneita) pelaajia?
    nxt_same = next_eligible_player(game, after_index=current_player)
    same_question_remaining = nxt_same is not None
    if same_question_remaining:
        question = battery["questions"][order[position]] if position < len(order) else None
        taken = {idx for ans in game.get("question_answers", []) for idx in ans.get("selected", [])}
        correct_indexes = {i for i, o in enumerate(question["options"]) if o["correct"]} if question else set()
        correct_already_found = bool(correct_indexes & taken)
        options_left = question and len(taken) < len(question["options"])
        if correct_already_found or not options_left:
            same_question_remaining = False

    # Jos sama kysymys jatkuu, ei olla valmiita. Jos ei, tarkista onko seuraavaa kysymystä.
    next_position = position if same_question_remaining else position + 1
    has_next_question = next_position < total
    any_eligible_left = any(not p.get("eliminated_battery") for p in players) if players else True
    finished = (not same_question_remaining and not has_next_question) or (not any_eligible_left)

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
        same_question_remaining=same_question_remaining,
    )


@app.get("/next")
def next_question():
    game = ensure_game()
    if not game.get("battery_id"):
        return redirect(url_for("index"))

    position = int(game.get("position", 0))
    total = len(game.get("question_order", []))
    players = game.get("players", [])
    current_player = int(game.get("current_player", 0))

    # Jos samaan kysymykseen on vielä vastaamattomia kelvollisia pelaajia, jatka samaa kysymystä.
    # Mutta jos oikea vastaus on jo valittu tai vaihtoehdot loppuivat, siirry seuraavaan kysymykseen.
    nxt_same = next_eligible_player(game, after_index=current_player)
    if nxt_same is not None:
        order = game.get("question_order", [])
        position = int(game.get("position", 0))
        battery = get_battery(game.get("battery_id", ""))
        question = battery["questions"][order[position]] if battery and position < len(order) else None
        taken = {idx for ans in game.get("question_answers", []) for idx in ans.get("selected", [])}
        correct_indexes = {i for i, o in enumerate(question["options"]) if o["correct"]} if question else set()
        correct_already_found = bool(correct_indexes & taken)
        options_left = question and len(taken) < len(question["options"])
        if (not correct_already_found) and options_left:
            game["current_player"] = nxt_same
            session["game"] = game
            return redirect(url_for("play"))

    # Kysymys valmis -> siirry seuraavaan.
    game["position"] = position + 1
    game["question_answers"] = []
    # Seuraavan kysymyksen aloittaa seuraava kelvollinen pelaaja.
    nxt = next_eligible_player(game, after_index=-1)
    if nxt is None:
        # Ei ketään jäljellä (kaikki pudonneet) tai ei pelaajia.
        game["finished"] = True
        session["game"] = game
        return redirect(url_for("result"))

    if int(game.get("position", 0)) >= total:
        game["finished"] = True
        session["game"] = game
        return redirect(url_for("result"))

    game["current_player"] = nxt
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


@app.post("/quit-battery")
def quit_battery():
    game = ensure_game()
    if not game.get("battery_id"):
        return redirect(url_for("index"))
    game["finished"] = True
    session["game"] = game
    return redirect(url_for("result"))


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
