import json, re
from app import app, init_db, DB_FILE

# clean db for test
if DB_FILE.exists():
    DB_FILE.unlink()
init_db()

host = app.test_client()
p2 = app.test_client()

# Host creates room
r = host.post('/create-room', data={
    'player_count': '2',
    'player_name_0': 'Aino',
    'player_name_1': 'Mikko',
}, follow_redirects=False)
print('create:', r.status_code, r.headers.get('Location'))

# get room code
with host.session_transaction() as sess:
    code = sess['room_code']
    host_idx = sess['player_index']
print('host session:', code, host_idx)

# Player 2 opens join page
r = p2.get(f'/join/{code}')
print('join page:', r.status_code)
assert r.status_code == 200
html = r.data.decode('utf-8')
assert 'Aino' in html or 'Mikko' in html

# Player 2 joins
r = p2.post(f'/join/{code}', data={'player_name': 'MikkoMobiili', 'slot': '1'}, follow_redirects=False)
print('join post:', r.status_code, r.headers.get('Location'))
with p2.session_transaction() as sess:
    print('p2 session:', sess.get('room_code'), sess.get('player_index'))

# Host lobby sees both joined
r = host.get('/lobby')
html = r.data.decode('utf-8')
print('lobby has MikkoMobiili:', 'MikkoMobiili' in html)
print('lobby has Liittynyt:', html.count('Liittynyt'))

# Host starts
r = host.post('/start-game', follow_redirects=False)
print('start:', r.status_code, r.headers.get('Location'))

# Host sees play (their turn)
r = host.get('/play')
html = host.get('/play').data.decode('utf-8')
print('host sees question:', 'Kysymys' in html)
print('host sees submit:', 'Paljasta vastaus' in html)
# find a correct option index
# extract option values
m = re.findall(r'name="selected" value="(\d+)"', html)
print('options visible to host:', len(m))

# Player 2 sees waiting but also sees options
r = p2.get('/play')
html2 = r.data.decode('utf-8')
print('p2 sees waiting:', 'Odota vuoroasi' in html2)
print('p2 sees options:', html2.count('option-text'))
print('p2 sees refresh:', 'Päivitä' in html2)
print('p2 has disabled inputs:', 'disabled' in html2)

# Host answers option 0
r = host.post('/answer', data={'selected': '0'}, follow_redirects=False)
print('answer:', r.status_code, r.headers.get('Location'))

# Player 2 checks reveal - should NOT see correct/wrong but should see options
r = p2.get('/reveal')
html2 = r.data.decode('utf-8')
print('p2 reveal hidden:', 'Näet vain oman vastauksesi' in html2)
print('p2 reveal sees options:', html2.count('option-text'))
print('p2 reveal no Valitsit:', 'Valitsit' in html2)
print('p2 reveal shows Varattu/Vapaa:', 'Varattu' in html2 or 'Vapaa' in html2)

# Host sees reveal with answer
r = host.get('/reveal')
html = r.data.decode('utf-8')
print('host reveal sees Valitsit:', 'Valitsit' in html)

# Host advances to next player (same question continues since multi-correct)
r = host.get('/next', follow_redirects=False)
print('next:', r.status_code, r.headers.get('Location'))

# Now it's player 2 turn
r = p2.get('/play')
html2 = r.data.decode('utf-8')
print('p2 now turn:', 'Paljasta vastaus' in html2)
print('p2 sees taken option:', 'Varattu' in html2)

print('\nALL OK')
