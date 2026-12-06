from __future__ import annotations

import json
from pathlib import Path

# Generator for Smart Peli question batteries.
# Produces at least 100 batteries with 10 options each.

BASE = Path(__file__).resolve().parent
OUT = BASE / "data" / "batteries.json"


def q(prompt: str, options: list[tuple[str, bool]], explanation: str = "") -> dict:
    assert len(options) == 10, len(options)
    assert any(c for _, c in options)
    assert any(not c for _, c in options)
    return {
        "prompt": prompt,
        "options": [{"text": t, "correct": c} for t, c in options],
        "explanation": explanation,
    }


def b(bid: str, name: str, description: str, questions: list[dict]) -> dict:
    return {"id": bid, "name": name, "description": description, "questions": questions}


def build() -> list[dict]:
    B: list[dict] = []

    # --- Matematiikka / luvut (10) ---
    B.append(b("mat-parilliset", "Parilliset luvut", "Valitse parilliset luvut.", [
        q("Mitkä näistä luvuista ovat parillisia?", [("12",True),("7",False),("34",True),("19",False),("50",True),("21",False),("88",True),("63",False),("100",True),("45",False)], "Parilliset: 12, 34, 50, 88, 100.")]))
    B.append(b("mat-parittomat", "Parittomat luvut", "Valitse parittomat luvut.", [
        q("Mitkä näistä luvuista ovat parittomia?", [("11",True),("24",False),("37",True),("42",False),("55",True),("60",False),("73",True),("88",False),("99",True),("14",False)], "Parittomat: 11, 37, 55, 73, 99.")]))
    B.append(b("mat-alkuluvut", "Alkuluvut", "Tunnista alkuluvut.", [
        q("Mitkä näistä ovat alkulukuja?", [("2",True),("9",False),("7",True),("15",False),("13",True),("21",False),("17",True),("27",False),("19",True),("25",False)], "Alkuluvut: 2, 7, 13, 17, 19.")]))
    B.append(b("mat-jaollisuus-3", "Jaollisuus kolmella", "Valitse luvut, jotka ovat jaollisia kolmella.", [
        q("Mitkä näistä luvuista ovat jaollisia kolmella?", [("9",True),("10",False),("18",True),("20",False),("27",True),("25",False),("33",True),("35",False),("42",True),("44",False)], "Kolmella jaollisia: 9, 18, 27, 33, 42.")]))
    B.append(b("mat-jaollisuus-5", "Jaollisuus viidellä", "Valitse luvut, jotka ovat jaollisia viidellä.", [
        q("Mitkä näistä luvuista ovat jaollisia viidellä?", [("15",True),("12",False),("30",True),("27",False),("45",True),("41",False),("60",True),("58",False),("100",True),("99",False)], "Viidellä jaollisia: 15, 30, 45, 60, 100.")]))
    B.append(b("mat-nelioluvut", "Neliöluvut", "Tunnista neliöluvut.", [
        q("Mitkä näistä ovat neliölukuja?", [("1",True),("2",False),("4",True),("8",False),("9",True),("12",False),("16",True),("20",False),("25",True),("30",False)], "Neliölukuja: 1, 4, 9, 16, 25.")]))
    B.append(b("mat-yli-100", "Suuremmat kuin 100", "Valitse luvut, jotka ovat suurempia kuin 100.", [
        q("Mitkä näistä luvuista ovat suurempia kuin 100?", [("150",True),("99",False),("101",True),("100",False),("250",True),("75",False),("999",True),("50",False),("1001",True),("0",False)], "Suurempia kuin 100: 150, 101, 250, 999, 1001.")]))
    B.append(b("mat-roomalaiset", "Roomalaiset numerot", "Tunnista oikeat roomalaiset numerot.", [
        q("Mitkä näistä ovat oikein kirjoitettuja roomalaisia numeroita?", [("X",True),("IIII",False),("IV",True),("VV",False),("IX",True),("IL",False),("XL",True),("VX",False),("C",True),("IC",False)], "Oikein: X, IV, IX, XL, C.")]))
    B.append(b("mat-negatiiviset", "Negatiiviset luvut", "Valitse negatiiviset luvut.", [
        q("Mitkä näistä ovat negatiivisia lukuja?", [("-5",True),("3",False),("-12",True),("0",False),("-1",True),("7",False),("-100",True),("8",False),("-0,5",True),("2",False)], "Negatiivisia: -5, -12, -1, -100, -0,5.")]))
    B.append(b("mat-alle-yksi", "Pienemmät kuin 1", "Valitse luvut, jotka ovat pienempiä kuin 1.", [
        q("Mitkä näistä ovat pienempiä kuin 1?", [("1/2",True),("3/2",False),("0,25",True),("1,1",False),("3/4",True),("5/4",False),("0,99",True),("2",False),("1/10",True),("10/9",False)], "Pienempiä kuin 1: 1/2, 0,25, 3/4, 0,99, 1/10.")]))

    # --- Maantieto (15) ---
    B.append(b("geo-paakaupungit-eurooppa", "Euroopan pääkaupungit", "Tunnista Euroopan pääkaupungit.", [
        q("Mitkä näistä ovat Euroopan maiden pääkaupunkeja?", [("Helsinki",True),("Tukholma",True),("Göteborg",False),("Oslo",True),("Zürich",False),("Varsova",True),("Milano",False),("Praha",True),("Barcelona",False),("Wien",True)], "Pääkaupunkeja: Helsinki, Tukholma, Oslo, Varsova, Praha, Wien.")]))
    B.append(b("geo-paakaupungit-aasia", "Aasian pääkaupungit", "Tunnista Aasian pääkaupungit.", [
        q("Mitkä näistä ovat Aasian maiden pääkaupunkeja?", [("Tokio",True),("Shanghai",False),("Bangkok",True),("Istanbul",False),("New Delhi",True),("Jakarta",True),("Dubai",False),("Seoul",True),("Osaka",False),("Hanoi",True)], "Pääkaupunkeja: Tokio, Bangkok, New Delhi, Jakarta, Seoul, Hanoi.")]))
    B.append(b("geo-pohjoismaat", "Pohjoismaat", "Tunnista Pohjoismaat.", [
        q("Mitkä näistä maista kuuluvat Pohjoismaihin?", [("Suomi",True),("Viro",False),("Ruotsi",True),("Latvia",False),("Norja",True),("Saksa",False),("Tanska",True),("Alankomaat",False),("Islanti",True),("Irlanti",False)], "Pohjoismaita: Suomi, Ruotsi, Norja, Tanska, Islanti.")]))
    B.append(b("geo-joet", "Joet", "Mitkä näistä ovat jokia?", [
        q("Mitkä näistä ovat jokia?", [("Tonava",True),("Sahara",False),("Niili",True),("Alpit",False),("Amazon",True),("Välimeri",False),("Rein",True),("Andit",False),("Mississippi",True),("Grönlanti",False)], "Jokia: Tonava, Niili, Amazon, Rein, Mississippi.")]))
    B.append(b("geo-meret", "Meret ja valtameret", "Tunnista meret ja valtameret.", [
        q("Mitkä näistä ovat meriä tai valtameriä?", [("Itämeri",True),("Sahara",False),("Atlantti",True),("Himalaja",False),("Välimeri",True),("Amazon",False),("Tyynimeri",True),("Alpit",False),("Punainenmeri",True),("Gobi",False)], "Meriä/valtameriä: Itämeri, Atlantti, Välimeri, Tyynimeri, Punainenmeri.")]))
    B.append(b("geo-vuoristot", "Vuoristot", "Tunnista vuoristot.", [
        q("Mitkä näistä ovat vuoristoja?", [("Alpit",True),("Tonava",False),("Himalaja",True),("Sahara",False),("Andit",True),("Amazon",False),("Karpaatit",True),("Niili",False),("Pyreneet",True),("Itämeri",False)], "Vuoristoja: Alpit, Himalaja, Andit, Karpaatit, Pyreneet.")]))
    B.append(b("geo-eu-maat", "EU-maat", "Tunnista Euroopan unionin jäsenmaat.", [
        q("Mitkä näistä maista kuuluvat Euroopan unioniin?", [("Suomi",True),("Norja",False),("Ranska",True),("Sveitsi",False),("Saksa",True),("Iso-Britannia",False),("Espanja",True),("Turkki",False),("Italia",True),("Venäjä",False)], "EU-maita: Suomi, Ranska, Saksa, Espanja, Italia.")]))
    B.append(b("geo-afrikan-maat", "Afrikan maat", "Tunnista Afrikan maat.", [
        q("Mitkä näistä ovat Afrikan maita?", [("Kenia",True),("Brasilia",False),("Egypti",True),("Espanja",False),("Marokko",True),("Intia",False),("Nigeria",True),("Thaimaa",False),("Etelä-Afrikka",True),("Peru",False)], "Afrikan maita: Kenia, Egypti, Marokko, Nigeria, Etelä-Afrikka.")]))
    B.append(b("geo-etela-amerikka", "Etelä-Amerikan maat", "Tunnista Etelä-Amerikan maat.", [
        q("Mitkä näistä ovat Etelä-Amerikan maita?", [("Brasilia",True),("Meksiko",False),("Argentiina",True),("Kanada",False),("Chile",True),("Espanja",False),("Peru",True),("Portugali",False),("Kolumbia",True),("Japani",False)], "Etelä-Amerikan maita: Brasilia, Argentiina, Chile, Peru, Kolumbia.")]))
    B.append(b("geo-saaret", "Saaret", "Tunnista saaret.", [
        q("Mitkä näistä ovat saaria?", [("Islanti",True),("Alpit",False),("Madagaskar",True),("Sahara",False),("Gotlanti",True),("Amazon",False),("Sardinia",True),("Tonava",False),("Grönlanti",True),("Andit",False)], "Saaria: Islanti, Madagaskar, Gotlanti, Sardinia, Grönlanti.")]))
    B.append(b("geo-suomen-kaupungit", "Suomen kaupungit", "Tunnista Suomen kaupungit.", [
        q("Mitkä näistä ovat Suomen kaupunkeja?", [("Tampere",True),("Tukholma",False),("Turku",True),("Oslo",False),("Oulu",True),("Tallinna",False),("Jyväskylä",True),("Riika",False),("Lahti",True),("Kööpenhamina",False)], "Suomen kaupunkeja: Tampere, Turku, Oulu, Jyväskylä, Lahti.")]))
    B.append(b("geo-aavikot", "Aavikot", "Tunnista aavikot.", [
        q("Mitkä näistä ovat aavikoita?", [("Sahara",True),("Amazon",False),("Gobi",True),("Alpit",False),("Kalahari",True),("Tonava",False),("Atacama",True),("Itämeri",False),("Arabian aavikko",True),("Niili",False)], "Aavikoita: Sahara, Gobi, Kalahari, Atacama, Arabian aavikko.")]))
    B.append(b("geo-jarvet", "Järvet", "Tunnista järvet.", [
        q("Mitkä näistä ovat järviä?", [("Saimaa",True),("Itämeri",False),("Baikal",True),("Amazon",False),("Laatokka",True),("Atlantti",False),("Vänern",True),("Niili",False),("Päijänne",True),("Välimeri",False)], "Järviä: Saimaa, Baikal, Laatokka, Vänern, Päijänne.")]))
    B.append(b("geo-mantereet", "Mantereet", "Tunnista mantereet.", [
        q("Mitkä näistä ovat mantereita?", [("Afrikka",True),("Grönlanti",False),("Eurooppa",True),("Islanti",False),("Aasia",True),("Madagaskar",False),("Etelä-Amerikka",True),("Uusi-Seelanti",False),("Australia",True),("Karibia",False)], "Mantereita: Afrikka, Eurooppa, Aasia, Etelä-Amerikka, Australia.")]))
    B.append(b("geo-naapurimaat-suomi", "Suomen naapurimaat", "Tunnista Suomen naapurimaat.", [
        q("Mitkä näistä ovat Suomen naapurimaita?", [("Ruotsi",True),("Tanska",False),("Norja",True),("Saksa",False),("Venäjä",True),("Puola",False),("Viro",False),("Islanti",False),("Latvia",False),("Liettua",False)], "Suomen maanaapurit ovat Ruotsi, Norja ja Venäjä. (Viro on meren takana, ei maaraja.)")]))

    # --- Tiede ja luonto (15) ---
    B.append(b("tiede-planeetat","Planeetat","Tunnista aurinkokunnan planeetat.",[
        q("Mitk? n?ist? ovat aurinkokunnan planeettoja?",[("Merkurius",True),("Pluto",False),("Mars",True),("Kuu",False),("Jupiter",True),("Sirius",False),("Venus",True),("Aurinko",False),("Neptunus",True),("Andromeda",False)],"Planeettoja: Merkurius, Mars, Jupiter, Venus, Neptunus.")]))
    B.append(b("tiede-metallit","Metallit","Tunnista metallit.",[
        q("Mitk? n?ist? ovat metalleja?",[("Rauta",True),("Happi",False),("Kupari",True),("Typpi",False),("Kulta",True),("Happi",False),("Alumiini",True),("Hiili",False),("Hopea",True),("Kloori",False)],"Metalleja: Rauta, Kupari, Kulta, Alumiini, Hopea.")]))
    B.append(b("tiede-kaasut","Kaasut","Tunnista kaasut huoneenl?mm?ss? (alkuaineet/yhdisteet).",[
        q("Mitk? n?ist? ovat kaasuja huoneenl?mm?ss??",[("Happi",True),("Rauta",False),("Typpi",True),("Kupari",False),("Helium",True),("Vesi",False),("Hiilidioksidi",True),("Kulta",False),("Neon",True),("Hopea",False)],"Kaasuja: Happi, Typpi, Helium, Hiilidioksidi, Neon.")]))
    B.append(b("tiede-nisakkaat","Nis?kk??t","Tunnista nis?kk??t.",[
        q("Mitk? n?ist? el?imist? ovat nis?kk?it??",[("Delfiini",True),("Hauki",False),("Lepakko",True),("Pingviini",False),("Kenguru",True),("Krokotiili",False),("Valas",True),("Sammakko",False),("Siili",True),("Kotka",False)],"Nis?kk?it?: Delfiini, Lepakko, Kenguru, Valas, Siili.")]))
    B.append(b("tiede-linnut","Linnut","Tunnista linnut.",[
        q("Mitk? n?ist? ovat lintuja?",[("Kotka",True),("Lepakko",False),("P?ll?",True),("Delfiini",False),("Varis",True),("Kenguru",False),("Joutsen",True),("Hauki",False),("Pinguini",True),("Siili",False)],"Lintuja: Kotka, P?ll?, Varis, Joutsen, Pinguini.")]))
    B.append(b("tiede-kalat","Kalat","Tunnista kalat.",[
        q("Mitk? n?ist? ovat kaloja?",[("Hauki",True),("Valas",False),("Ahven",True),("Sammakko",False),("Lohi",True),("Delfiini",False),("Silakka",True),("Hylje",False),("Turska",True),("Kilpikonna",False)],"Kaloja: Hauki, Ahven, Lohi, Silakka, Turska.")]))
    B.append(b("tiede-matelijat","Matelijat","Tunnista matelijat.",[
        q("Mitk? n?ist? ovat matelijoita?",[("K??rme",True),("Sammakko",False),("Krokotiili",True),("Delfiini",False),("Kilpikonna",True),("Kotka",False),("Lisko",True),("Siili",False),("Kameleontti",True),("Valas",False)],"Matelijoita: K??rme, Krokotiili, Kilpikonna, Lisko, Kameleontti.")]))
    B.append(b("tiede-hy?nteiset","Hy?nteiset","Tunnista hy?nteiset.",[
        q("Mitk? n?ist? ovat hy?nteisi??",[("Mehil?inen",True),("H?m?h?kki",False),("Muurahainen",True),("Skorpioni",False),("Perhonen",True),("Tuhatjalkainen",False),("Sirkka",True),("Rapu",False),("Hyttyss?",True),("Lukki",False)],"Hy?nteisi?: Mehil?inen, Muurahainen, Perhonen, Sirkka, Hyttynen.")]))
    B.append(b("tiede-kukkakasvit","Kukkakasvit","Tunnista kukkakasvit.",[
        q("Mitk? n?ist? ovat kukkakasveja?",[("Ruusu",True),("Sammal",False),("Tulppaani",True),("Saniaiainen",False),("Auringonkukka",True),("J?k?l?",False),("Orvokki",True),("Lev?",False),("Lupiini",True),("Polypodi",False)],"Kukkakasveja: Ruusu, Tulppaani, Auringonkukka, Orvokki, Lupiini.")]))
    B.append(b("tiede-ihmiselimet","Ihmisen elimet","Tunnista ihmisen sis?elimet.",[
        q("Mitk? n?ist? ovat ihmisen sis?elimi??",[("Syd?n",True),("Reisiluu",False),("Keuhkot",True),("P??kallo",False),("Maksa",True),("Olkaluu",False),("Munuaiset",True),("S??riluu",False),("Iho",True),("Lapaluutt",False)],"Sis?elimi?: Syd?n, Keuhkot, Maksa, Munuaiset, Iho.")]))
    B.append(b("tiede-luut","Luut","Tunnista ihmisen luita.",[
        q("Mitk? n?ist? ovat ihmisen luita?",[("Reisiluu",True),("Syd?n",False),("P??kallo",True),("Maksa",False),("S??riluu",True),("Keuhko",False),("Olkaluu",True),("Munuainen",False),("Lapaluutt",True),("Iho",False)],"Luita: Reisiluu, P??kallo, S??riluu, Olkaluu, Lapaluutt.")]))
    B.append(b("tiede-veden-olomuodot","Veden olomuodot","Mit? liittyy veden olomuotoihin?",[
        q("Mitk? n?ist? ovat veden olomuotoja tai niihin liittyvi? nimi??",[("J??",True),("H?yry",True),("Sade",True),("Lumi",True),("Usva",True),("Kivi",False),("Rauta",False),("Puu",False),("Hiekka",False),("Lasi",False)],"Veteen liittyvi? olomuotoja/ilmi?it?: J??, H?yry, Sade, Lumi, Usva.")]))
    B.append(b("tiede-aurinkokunta","Avaruus","Avaruuteen liittyvi? k?sitteit?.",[
        q("Mitk? n?ist? ovat taivaankappaleita?",[("T?hti",True),("Pilvi",False),("Planeetta",True),("Salama",False),("Komeetta",True),("Sade",False),("Asteroidi",True),("Sumu",False),("Kuu",True),("Ukkonen",False)],"Taivaankappaleita: T?hti, Planeetta, Komeetta, Asteroidi, Kuu.")]))
    B.append(b("tiede-sahko","S?hk? ja laitteet","Mitk? k?ytt?v?t s?hk?? tyypillisesti?",[
        q("Mitk? n?ist? laitteista k?ytt?v?t tyypillisesti s?hk?? toimiakseen?",[("J??kaappi",True),("Luuta",False),("Tietokone",True),("Vasara",False),("Televisio",True),("K?sisaha",False),("Mikroaaltouuni",True),("Linkkuveitsi",False),("Puhelinlaturi",True),("Talttta",False)],"S?hk?laitteita: J??kaappi, Tietokone, Televisio, Mikroaaltouuni, Puhelinlaturi.")]))
    B.append(b("tiede-yksikot-pituus","Pituuden yksik?t","Tunnista pituuden yksik?t.",[
        q("Mitk? n?ist? ovat pituuden yksik?it??",[("Metri",True),("Kilogramma",False),("Kilometri",True),("Sekunti",False),("Senttimetri",True),("Litra",False),("Millimetri",True),("Ampereeri",False),("Maili",True),("Kelvin",False)],"Pituuden yksik?it?: Metri, Kilometri, Senttimetri, Millimetri, Maili.")]))

    # --- Lis?? tiedett?/yksik?it? (10) ---
    B.append(b("tiede-yksikot-massa","Massan yksik?t","Tunnista massan yksik?t.",[
        q("Mitk? n?ist? ovat massan yksik?it??",[("Kilogramma",True),("Metri",False),("Gramma",True),("Sekunti",False),("Tonni",True),("Litra",False),("Milligramma",True),("Voltti",False),("Pauna",True),("Celsiusaste",False)],"Massan yksik?it?: Kilogramma, Gramma, Tonni, Milligramma, Pauna.")]))
    B.append(b("tiede-yksikot-aika","Ajan yksik?t","Tunnista ajan yksik?t.",[
        q("Mitk? n?ist? ovat ajan yksik?it??",[("Sekunti",True),("Metri",False),("Minuutti",True),("Ampeeri",False),("Tunti",True),("Joule",False),("Vuosi",True),("Gramma",False),("Vuorokausi",True),("Watti",False)],"Ajan yksik?it?: Sekunti, Minuutti, Tunti, Vuosi, Vuorokausi.")]))
    B.append(b("tiede-yksikot-sahko","S?hk?n yksik?it?","Tunnista s?hk??n liittyvi? yksik?it?.",[
        q("Mitk? n?ist? liittyv?t s?hk??n/yksik?ihin?",[("Voltti",True),("Metri",False),("Amppeeri",True),("Kilogramma",False),("Watti",True),("Litra",False),("Ohmi",True),("Sekunti",False),("Joule",True),("Celsiusaste",False)],"S?hk??n liittyvi?: Voltti, Amppeeri, Watti, Ohmi, Joule.")]))
    B.append(b("tiede-aistit","Ihmisen aistit","Tunnista perinteiset aistit.",[
        q("Mitk? n?ist? ovat ihmisen perinteisi? viitt? aistia?",[("N?k?",True),("Tasapaino",False),("Kuulo",True),("L?mp?",False),("Haju",True),("Kipu",False),("Maku",True),("N?lk?",False),("Tunto",True),("Jano",False)],"Perinteiset 5 aistia: N?k?, Kuulo, Haju, Maku, Tunto.")]))
    B.append(b("tiede-vuodenajat","Vuodenajat","Tunnista vuodenajat.",[
        q("Mitk? n?ist? ovat vuodenajoista Suomessa?",[("Kev?t",True),("Maanantai",False),("Kes?",True),("Tammikuu",False),("Syksy",True),("Juhannus",False),("Talvi",True),("Elokuu",False),("Kev?ttalvi",False),("Toukokuu",False)],"Vuodenajat: Kev?t, Kes?, Syksy, Talvi.")]))
    B.append(b("tiede-viikonpaivat","Viikonp?iv?t","Tunnista viikonp?iv?t.",[
        q("Mitk? n?ist? ovat viikonp?ivi??",[("Maanantai",True),("Tammikuu",False),("Tiistai",True),("Kev?t",False),("Perjantai",True),("Hein?kuu",False),("Lauantai",True),("Joulu",False),("Sunnuntai",True),("Kes?",False)],"Viikonp?ivi?: Maanantai, Tiistai, Perjantai, Lauantai, Sunnuntai.")]))
    B.append(b("tiede-kuukaudet-31","Kuukaudet joissa 31 p?iv??","Tunnista kuukaudet, joissa on 31 p?iv??.",[
        q("Mitk? n?ist? kuukausista ovat 31-p?iv?isi??",[("Tammikuu",True),("Helmikuu",False),("Maaliskuu",True),("Huhtikuu",False),("Toukokuu",True),("Kes?kuu",False),("Hein?kuu",True),("Syyskuu",False),("Joulukuu",True),("Marraskuu",False)],"31 p?iv??: Tammikuu, Maaliskuu, Toukokuu, Hein?kuu, Joulukuu (my?s elokuu, lokakuu).")]))
    B.append(b("tiede-pohjoinen-eurooppa","Pohjois-Euroopan maita","Tunnista Pohjois-Euroopan maita.",[
        q("Mitk? n?ist? ovat Pohjois-Euroopan maita?",[("Suomi",True),("Italia",False),("Ruotsi",True),("Espanja",False),("Norja",True),("Kreikka",False),("Viro",True),("Portugali",False),("Latvia",True),("Malta",False)],"Pohjois-Eurooppaa (t?ss?): Suomi, Ruotsi, Norja, Viro, Latvia.")]))
    B.append(b("tiede-varit-perus","Perusv?rit ja sekoitukset","Tunnista v?reihin liittyvi? perusfaktoja.",[
        q("Mitk? n?ist? ovat p??v?rej? (pigmenttien perinteisess? mallissa)?",[("Punainen",True),("Vihre?",False),("Keltainen",True),("Musta",False),("Sininen",True),("Valkoinen",False),("Oranssi",False),("Harmaa",False),("Violetti",False),("Ruskea",False)],"Perinteiset p??v?rit: Punainen, Keltainen, Sininen (loput sekoituksia/neutraaleja).")]))
    B.append(b("tiede-muodot","Geometriset muodot","Tunnista geometriset muodot.",[
        q("Mitk? n?ist? ovat geometrisia muotoja?",[("Kolmio",True),("Palloilma",False),("Neli?",True),("Viivaaja",False),("Ympyr?",True),("Pisteviiva",False),("Suorakulmio",True),("Kyn?",False),("Viisikulmio",True),("Pyyhekumi",False)],"Muotoja: Kolmio, Neli?, Ympyr?, Suorakulmio, Viisikulmio.")]))

    # --- Historia / yhteiskunta (15) ---
    B.append(b("hist-rooma-keisarit","Rooman keisarit","Tunnista Rooman johtajat/keisarit.",[
        q("Mitk? n?ist? henkil?ist? olivat Rooman valtakunnan johtajia tai keisareita?",[("Julius Caesar",True),("Aleksanteri Suuri",False),("Augustus",True),("Napoleon Bonaparte",False),("Nero",True),("Kleopatra",False),("Trajanus",True),("Tutankhamon",False),("Marcus Aurelius",True),("Jeanne d'Arc",False)],"Rooman johtajia/keisareita: Julius Caesar, Augustus, Nero, Trajanus, Marcus Aurelius.")]))
    B.append(b("hist-1900-luku","1900-luvun tapahtumat","Mitk? tapahtumat ovat 1900-luvulta?",[
        q("Mitk? n?ist? tapahtumista sijoittuvat 1900-luvulle?",[("Ensimm?inen maailmansota",True),("Ranskan suuri vallankumous",False),("Kuulento",True),("Kolumbuksen matka Amerikkaan",False),("Suomen itsen?istyminen",True),("Viikinkien retket",False),("Berliinin muurin murtuminen",True),("Musta surma Euroopassa",False),("Toinen maailmansota",True),("Pyramidejen rakentaminen",False)],"1900-luku: WW1, kuulento, Suomen itsen?istyminen, Berliinin muurin murtuminen, WW2.")]))
    B.append(b("hist-muinaisajat","Muinaiset sivilisaatiot","Tunnista muinaiset sivilisaatiot.",[
        q("Mitk? n?ist? olivat muinaisia sivilisaatioita/kulttuureja?",[("Muinainen Egypti",True),("Yhdysvallat",False),("Muinainen Kreikka",True),("Australia",False),("Rooman valtakunta",True),("Kanada",False),("Mesopotamia",True),("Brasilia",False),("Maya-sivilisaatio",True),("Etel?-Korea",False)],"Muinaisia: Egypti, Kreikka, Rooma, Mesopotamia, Maya.")]))
    B.append(b("hist-suomen-presidentit","Suomen presidenttej?","Tunnista Suomen presidentit.",[
        q("Mitk? n?ist? ovat olleet Suomen presidenttej??",[("Urho Kekkonen",True),("Carl Gustaf Emil Mannerheim",True),("Tarja Halonen",True),("Olof Palme",False),("Mauno Koivisto",True),("Winston Churchill",False),("Sauli Niinist?",True),("Harald V",False),("Angela Merkel",False),("Emmanuel Macron",False)],"Suomen presidenttej?: Kekkonen, Mannerheim, Halonen, Koivisto, Niinist?.")]))
    B.append(b("hist-keksinnot","Keksinn?t","Mitk? n?ist? ovat keksint?j?/laitteita?",[
        q("Mitk? n?ist? ovat tunnettuja keksint?j??",[("Puhelin",True),("Vuori",False),("Hehkulamppu",True),("Joki",False),("Polkupy?r?",True),("Meri",False),("Tietokone",True),("Mets?",False),("Kompassi",True),("Aavikko",False)],"Keksint?j?: Puhelin, Hehkulamppu, Polkupy?r?, Tietokone, Kompassi.")]))
    B.append(b("hist-valtioiden-paakaupungit","P??kaupungit ja valtiot","Mitk? ovat p??kaupunkeja?",[
        q("Mitk? n?ist? ovat valtioiden p??kaupunkeja?",[("Lontoo",True),("Sydney",False),("Pariisi",True),("New York",False),("Berliini",True),("Rio de Janeiro",False),("Madrid",True),("Toronto",False),("Rooma",True),("Los Angeles",False)],"P??kaupunkeja: Lontoo, Pariisi, Berliini, Madrid, Rooma.")]))
    B.append(b("hist-rahayksikot","Rahojen nimet","Tunnista rahayksik?t/valuutat.",[
        q("Mitk? n?ist? ovat valuuttoja?",[("Euro",True),("Metri",False),("Dollari",True),("Litra",False),("Punta",True),("Watti",False),("Jeni",True),("Joule",False),("Kruunu",True),("Kelvin",False)],"Valuuttoja: Euro, Dollari, Punta, Jeni, Kruunu.")]))
    B.append(b("hist-kielet","Kielet","Tunnista kielet.",[
        q("Mitk? n?ist? ovat kieli??",[("Suomi",True),("Latina",True),("Helsinki",False),("Espanja",True),("Alpit",False),("Ranska",True),("Euro",False),("Japani",True),("Amazon",False),("Kulta",False)],"Kieli?: Suomi, Latina, Espanja, Ranska, Japani.")]))
    B.append(b("hist-ammatit","Ammatit","Tunnista ammatit.",[
        q("Mitk? n?ist? ovat ammatteja?",[("L??k?ri",True),("P?yt?",False),("Opettaja",True),("Kivi",False),("Putkiasentaja",True),("Auto",False),("Ohjelmoija",True),("Pilvi",False),("Sairaanhoitaja",True),("Tuoli",False)],"Ammatteja: L??k?ri, Opettaja, Putkiasentaja, Ohjelmoija, Sairaanhoitaja.")]))
    B.append(b("hist-kulkuvalineet","Kulkuneuvot","Tunnista kulkuneuvot.",[
        q("Mitk? n?ist? ovat kulkuneuvoja?",[("Auto",True),("Talot",False),("Juna",True),("Penkki",False),("Lentokone",True),("Ovi",False),("Polkupy?r?",True),("Lamppu",False),("Laiva",True),("Kirja",False)],"Kulkuneuvoja: Auto, Juna, Lentokone, Polkupy?r?, Laiva.")]))
    B.append(b("hist-urheilulajit","Urheilulajit","Tunnista urheilulajit.",[
        q("Mitk? n?ist? ovat urheilulajeja?",[("Jalkapallo",True),("Shakki",False),("Hiihto",True),("Maalaus",False),("Uinti",True),("Kirjoittaminen",False),("Koripallo",True),("Laulaminen",False),("Yleisurheilu",True),("Nukkuminen",False)],"Urheilulajeja: Jalkapallo, Hiihto, Uinti, Koripallo, Yleisurheilu.")]))
    B.append(b("hist-olympialajit","Olympialajeja","Tunnista olympialajeja.",[
        q("Mitk? n?ist? ovat olleet olympialajeja?",[("Uinti",True),("Keilailu",False),("Miekkailu",True),("Autourheilu",False),("Voimistelu",True),("Nyrkkeily ilman s??nt?j?",False),("Jousiammunta",True),("Shakki",False),("Painonnosto",True),("Tanssi",False)],"Olympialajeja: Uinti, Miekkailu, Voimistelu, Jousiammunta, Painonnosto.")]))
    B.append(b("hist-maanosat","Maanosat","Tunnista maanosat.",[
        q("Mitk? n?ist? ovat maanosia?",[("Eurooppa",True),("Atlantti",False),("Aasia",True),("Sahara",False),("Afrikka",True),("Himalaja",False),("Etel?-Amerikka",True),("Tyynimeri",False),("Etel?manner",True),("Gr?nlanti",False)],"Maanosia: Eurooppa, Aasia, Afrikka, Etel?-Amerikka, Etel?manner.")]))
    B.append(b("hist-suomen-naapurikaupungit","P??kaupunkeja Pohjoismaissa","Tunnista pohjoismaiden p??kaupungit.",[
        q("Mitk? n?ist? ovat Pohjoismaiden p??kaupunkeja?",[("Helsinki",True),("G?teborg",False),("Tukholma",True),("Malm?",False),("Oslo",True),("Bergen",False),("K??penhamina",True),("?rhus",False),("Reykjavik",True),("Tampere",False)],"Pohjoismaiden p??kaupunkeja: Helsinki, Tukholma, Oslo, K??penhamina, Reykjavik.")]))
    B.append(b("hist-uskonnot","Uskonnot","Tunnista suuret uskonnot.",[
        q("Mitk? n?ist? ovat maailman uskontoja?",[("Kristinusko",True),("Latina",False),("Islam",True),("Sanskrit",False),("Hindulaisuus",True),("Kapitalismi",False),("Buddhalaisuus",True),("Demokratia",False),("Juutalaisuus",True),("Libertarismi",False)],"Uskontoja: Kristinusko, Islam, Hindulaisuus, Buddhalaisuus, Juutalaisuus.")]))

    # --- Ruoka / arki (10) ---
    B.append(b("ruoka-hedelmat","Hedelm?t","Tunnista hedelm?t.",[
        q("Mitk? n?ist? ovat hedelmi??",[("Omena",True),("Porkkana",False),("Banaani",True),("Peruna",False),("Appelsiini",True),("Sipuli",False),("P??ryn?",True),("Kurpitsa",False),("Mansikka",True),("Parsakaali",False)],"Hedelm?t: Omena, Banaani, Appelsiini, P??ryn?, Mansikka.")]))
    B.append(b("ruoka-vihannekset","Vihannekset","Tunnista vihannekset.",[
        q("Mitk? n?ist? ovat vihanneksia?",[("Porkkana",True),("Omena",False),("Kurkku",True),("Banaani",False),("Tomaatin",True),("Appelsiini",False),("Sipuli",True),("Viiniryp?le",False),("Paprika",True),("Mango",False)],"Vihanneksia: Porkkana, Kurkku, Tomaatti, Sipuli, Paprika.")]))
    B.append(b("ruoka-maitotuotteet","Maitotuotteet","Tunnista maitotuotteet.",[
        q("Mitk? n?ist? ovat maitotuotteita?",[("Maito",True),("Leip?",False),("Juusto",True),("Riisi",False),("Jogurtti",True),("Omena",False),("Voi",True),("Kala",False),("Kermaviili",True),("Peruna",False)],"Maitotuotteita: Maito, Juusto, Jogurtti, Voi, Kermaviili.")]))
    B.append(b("ruoka-juomat","Juomat","Tunnista juomat.",[
        q("Mitk? n?ist? ovat juomia?",[("Vesi",True),("Leip?",False),("Maito",True),("Juusto",False),("Kahvi",True),("Riisi",False),("Tee",True),("Kana",False),("Mehu",True),("Pasta",False)],"Juomia: Vesi, Maito, Kahvi, Tee, Mehu.")]))
    B.append(b("ruoka-viljat","Viljat","Tunnista viljat.",[
        q("Mitk? n?ist? ovat viljoja?",[("Vehn?",True),("Peruna",False),("Kaura",True),("Porkkana",False),("Ruis",True),("Omena",False),("Ohra",True),("Sipuli",False),("Riisi",True),("Tomaatti",False)],"Viljoja: Vehn?, Kaura, Ruis, Ohra, Riisi.")]))
    B.append(b("ruoka-kypsennystavat","Kypsennystapoja","Tunnista ruoanvalmistusmenetelm?t.",[
        q("Mitk? n?ist? ovat ruoan kypsennys-/valmistustapoja?",[("Keitt?minen",True),("Hionta",False),("Paistaminen",True),("Naulaus",False),("Uunissa kypsennys",True),("Sahaaminen",False),("H?yrytt?minen",True),("Maalaus",False),("Grillaus",True),("Poraaminen",False)],"Kypsennystapoja: Keitt?minen, Paistaminen, Uunissa kypsennys, H?yrytt?minen, Grillaus.")]))
    B.append(b("ruoka-astiat","Keitti?v?lineet","Tunnista keitti?v?lineet.",[
        q("Mitk? n?ist? ovat keitti?v?lineit??",[("Kattila",True),("Vasara",False),("Paistinpannu",True),("Saha",False),("Veitsi",True),("Ruuvimeisseli",False),("Kauha",True),("Pora",False),("Leikkuulauta",True),("Mutteri",False)],"Keitti?v?lineit?: Kattila, Paistinpannu, Veitsi, Kauha, Leikkuulauta.")]))
    B.append(b("ruoka-marjat","Marjat","Tunnista marjat.",[
        q("Mitk? n?ist? ovat marjoja?",[("Mustikka",True),("Omena",False),("Puolukka",True),("Porkkana",False),("Vadelma",True),("Banaani",False),("Mansikka",True),("Peruna",False),("Lakka",True),("Sipuli",False)],"Marjoja: Mustikka, Puolukka, Vadelma, Mansikka, Lakka.")]))
    B.append(b("ruoka-leivonnaiset","Leivonnaiset","Tunnista leivonnaiset.",[
        q("Mitk? n?ist? ovat leivonnaisia?",[("Pulla",True),("Keitto",False),("Korvapuusti",True),("Salaatti",False),("Muffini",True),("Pihvi",False),("Kakku",True),("Kala",False),("Piirakka",True),("Riisi",False)],"Leivonnaisia: Pulla, Korvapuusti, Muffini, Kakku, Piirakka.")]))
    B.append(b("ruoka-juurekset","Juurekset","Tunnista juurekset.",[
        q("Mitk? n?ist? ovat juureksia?",[("Porkkana",True),("Omena",False),("Punajuuri",True),("Banaani",False),("Nauris",True),("Appelsiini",False),("Lanttu",True),("Mansikka",False),("Palsternakka",True),("Viiniryp?le",False)],"Juureksia: Porkkana, Punajuuri, Nauris, Lanttu, Palsternakka.")]))
    return B
