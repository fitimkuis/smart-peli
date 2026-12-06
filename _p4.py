p='app.py'
t=open(p,'r',encoding='utf-8').read()
old = """    can_see_answer = (my_index == last.get(\"for_player_index\"))
    return render_template(
        \"reveal.html\",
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
        score=players[my_index][\"score\"] if my_index is not None else 0,
        max_score=players[my_index][\"max_score\"] if my_index is not None else 0,
    )"""
new = """    can_see_answer = (my_index == last.get(\"for_player_index\"))
    taken_options = sorted({idx for ans in room.get(\"question_answers\", []) for idx in ans.get(\"selected\", [])})
    return render_template(
        \"reveal.html\",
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
        score=players[my_index][\"score\"] if my_index is not None else 0,
        max_score=players[my_index][\"max_score\"] if my_index is not None else 0,
    )"""
if old not in t:
    print('NOT FOUND')
    raise SystemExit(1)
open(p,'w',encoding='utf-8').write(t.replace(old,new))
print('ok')
