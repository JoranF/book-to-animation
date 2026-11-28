# Cast per boek en duidelijke scripts

Sinds 28-11-2026. Code: `b2a/cast.py`, `b2a/clarity.py`, `b2a/script.py`.

## Waarom

Elk boek kreeg eerst hetzelfde duo (de Jongeman en de Filosoof). Dat past bij
*The Courage to Be Disliked*, want dat boek is zelf een dialoog, maar niet bij
een keizer die notities aan zichzelf schrijft (*Meditations*) of een brief over
tijdverspilling (*On the Shortness of Life*). En scripts waren soms moeilijk te
volgen: een slimme raadselzin op het kernmoment kreeg nog een voldoende.

## Stijl en cast per boek

In `books/<slug>/book.json`:

```json
"style": "dialogue" | "story" | "solo",
"narrator": {"voice": {"elevenlabs": "<voice id>", "piper": null}},
"characters": {
  "emperor": {
    "name": "The Emperor",
    "role": "host",            // dialogue: "asks" + "answers"; story: "main"; solo: "host"
    "personality": "hoe hij praat en reageert",
    "prompt": "hoe hij eruitziet, in woorden (voor de 3D-regie)",
    "voice": {"elevenlabs": "<voice id>", "piper": 250},
    "look": { ...vast low-poly recept, zelfde velden als een personage in de asset library... }
  }
},
"avoid_words": ["woorden die dit boek niet mag gebruiken"]
```

| Stijl | Hoe het klinkt | Boeken nu |
| --- | --- | --- |
| `dialogue` | Twee personages praten echt met elkaar. "asks" zegt wat de kijker denkt, "answers" draait het om. Verteller max 3 zinnen | Courage (Jongeman + Filosoof), The Prince (Rosa + The Advisor), Art of War (Kai + The General), Wisdom of Life (Zoe + The Grump) |
| `story` | Een verteller vertelt een mini-verhaal over één hoofdpersoon, die zelf 2-4 zinnen heeft | Enchiridion (Nia), Shortness of Life (Theo), Habit (Jamie) |
| `solo` | Eén host praat recht tegen de kijker, zegt hardop wat de kijker denkt en antwoordt | Meditations (The Emperor), Beyond Good and Evil (The Provocateur) |

Stemmen zijn premade ElevenLabs-stemmen (werken op elk account). Een env-variabele
`ELEVENLABS_VOICE_<NAAM>` (bijv. `ELEVENLABS_VOICE_EMPEROR`) wint van `book.json`.

**Vaste looks.** Bij de eerste Short van een boek wordt elk personage uit `"look"`
in de asset library gezet, zonder Claude-aanroep, en op slot gezet (`locked`,
`cast_of`). Daardoor ziet het personage er in elke aflevering hetzelfde uit en kan
"Rebuild" het niet veranderen. Wil je de look aanpassen: wijzig `"look"` in
`book.json`; bij de volgende Short wordt hij bijgewerkt (oude versie blijft in de
geschiedenis). De 3D-regie mag geen vast personage van een ander boek in een scène
zetten (de Jongeman in Meditations wordt geweigerd); zwijgende figuranten mag wel.

**Formats.** Het format "dialogue" uit het episodeplan betekent in een `story`-boek:
de hoofdpersoon maakt excuses en de verteller antwoordt; in een `solo`-boek: de host
discussieert met wat de kijker denkt.

## Duidelijkheid

1. **Schrijfprompt**: eerst een plan (idee in één zin, één alledaagse situatie met
   wie/wat/wat staat er op het spel, wat mensen denken, de payoff letterlijk). Dan de
   volgorde hook → situatie → wat mensen denken → draai → payoff → wat het voor jou
   betekent. Dingen bij naam noemen in plaats van "it/that", geen raadselzinnen, geen
   theoriewoorden, het idee twee keer in andere woorden zeggen. Engagement blijft
   eerst: spanning in de eerste 2 seconden, elke 3-4 seconden iets nieuws.
2. **Gratis checks** (`b2a/clarity.py`, geen kosten): theoriewoorden (lijst +
   `avoid_words` van het boek), zinnen langer dan 14 woorden, regels langer dan 13
   woorden (verteller 18), lange woorden, een zin die met "it/that/this" begint na
   de andere spreker, en of de verdeling van sprekers bij de stijl past.
3. **Test-kijker** (`CHECK_MODEL`): schrijft eerst op wat hij begreep, dan per zin
   problemen als **major** (idee of situatie gaat verloren) of **minor**.
4. **Herschrijven** als de score onder `CLARITY_MIN` (standaard 8) ligt of als er één
   major probleem is, maximaal `CLARITY_ROUNDS` (2) keer. De schrijver ziet wat hij
   bedoelde naast wat de kijker begreep. De duidelijkste versie blijft.

In `meta.json` → `clarity`: `score`, `understood`, `situation`, `problems`, `lint`,
en bij herschrijven `before` en `rounds`.

**Oude Shorts testen**: `python -m b2a.cli clarity` (laatste 10) of
`python -m b2a.cli clarity <id>`; met `--free` alleen de gratis checks. Laat zien of
een Short met de nieuwe regels herschreven zou worden.

Let op: in het dashboard staat de duidelijkheidsdrempel nog op 7 (bewaard in
`/data/model_settings.json`). Die wint van de nieuwe standaard 8; zet hem in
"Claude models per step" op 8 als je dat wilt. Major problemen worden hoe dan ook
herschreven.

## Kosten

Elke extra herschrijfronde kost één Opus-aanroep op effort medium plus één
Sonnet-check (samen grofweg $0,05-0,10). Meestal is er 0 of 1 ronde nodig.
