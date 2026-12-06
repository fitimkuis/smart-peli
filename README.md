# Smart Peli

Pieni Python/Flask-webpeli, jossa pelataan Smart-henkisiä kysymyspattereita.
Jokaisessa kysymyksessä on väittämä/kysymys ja 10 vastausvaihtoehtoa. Pelaaja
valitsee vaihtoehdot, jotka uskoo oikeiksi, ja paljastaa tuloksen.

## Käynnistys

```bash
cd smart-peli
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Avaa selaimessa: http://127.0.0.1:5000

## Kysymyspatterit

Kysymykset ovat tiedostossa `data/batteries.json`. Voit lisätä uusia pattereita
tai kysymyksiä samaan muotoon.
