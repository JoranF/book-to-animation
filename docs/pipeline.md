# Hoe een Short gemaakt wordt

De technische details staan in de [README](../README.md) van de repo (Engels).
Dit is de uitleg in gewone taal, voor wie het moet leren.

## Van boek tot video in 5 stappen

`boek + episode` gaat erin, `short.mp4` komt eruit (9:16, 30-60 s, Engels).

| # | Stap | Wat gebeurt er | Code |
| --- | --- | --- | --- |
| 0 | **Episodeplan** | Het boek is opgeknipt in hoofdstukken ("nachten") met per hoofdstuk afleveringen. Elke aflevering is één smal idee met een eigen hook, invalshoek en format (myth_buster, mini_story, one_question, dialogue, challenge, reframe). *The Courage to Be Disliked* heeft er 45 (`n1-01` t/m `n5-10`). "Next" pakt de eerste die nog niet gemaakt is, en de hoofdstukken wisselen elkaar af | `books/<boek>/episodes.json`, `b2a/plan.py` |
| 1 | **Script** | In drie stappen. (a) **Tekst** (Opus 5.5): één idee rond één alledaagse situatie, in de stijl en met de vaste cast van dat boek (dialoog, verhaal met verteller, of solo-host; zie [cast-en-duidelijkheid.md](cast-en-duidelijkheid.md)), in eigen woorden, met regie voor de stem (`[sighs]`, `[pause]`), een beeldomschrijving per scène en een muziekstemming. (b) **Duidelijkheidscheck**: eerst gratis taalchecks (moeilijke woorden, te lange zinnen, verkeerde stijl), dan een "kijker die het idee nooit hoorde" (Sonnet 5.5) met een score 1-10 en problemen per zin ("major" of "minor"). Onder `CLARITY_MIN` of bij één major probleem herschrijft de schrijver, maximaal 2 keer; de duidelijkste versie blijft. (c) **3D-regie** (Sonnet 5.5): per scène de "stage": set, props, wie staat waar, welke beweging, welke camera. Ontbreekt er iets, dan wordt het als nieuw asset gemaakt en bewaard ([asset-library.md](asset-library.md)) | `b2a/llm.py`, `b2a/script.py`, `b2a/stage.py` |
| 2 | **Stem** | ElevenLabs Eleven v4 spreekt elke zin in met de stem van dat personage (per boek in `book.json`), met tijdstempels per woord voor de captions. Weigert v4, dan Multilingual v2; zonder key de gratis Piper-stem | `b2a/voice.py` |
| 3 | **Beeld** | Headless Blender bouwt de low-poly personages en sets (vaste kit in code plus de gegenereerde assets uit `/data/assets`) en rendert elke scène (remaster-stijl 540x960 met anti-aliasing en denoiser, 15 fps, CPU; `ART_STYLE=classic` = oude 360x640). Mond beweegt bij praten, luisteraar reageert (schrikken, facepalm, lachen), camera wisselt tussen two-shot en close-ups | `b2a/world.py`, `b2a/blender_render.py`, `b2a/visuals.py` |
| 4 | **Montage** | FFmpeg knipt op de stem, legt het CRT-filter erover, brandt captions woord voor woord in (font Press Start 2P), mixt retro-geluidseffecten en muziek, en normaliseert het volume | `b2a/render.py`, `b2a/sfx.py`, `b2a/music.py` |
| 4b | **Overlay (optioneel)** | Met de Remotion-overlay (A/B-test, standaard uit) maakt FFmpeg dezelfde montage zónder captions, en tekent Remotion (React in headless Chrome) de tekst erop: woord-voor-woord captions met animatie, een hook-kaart in de eerste seconden, een naamlabel per spreker, een voortgangsbalk en bij verhalen "PART 1/2". Mislukt Remotion, dan krijgt de Short gewoon de FFmpeg-captions. Zie [remotion-overlay.md](remotion-overlay.md) | `b2a/overlay.py`, `remotion/` |

**Story mode** (sinds 29-11-2026): afleveringen met format `story_arc` worden een heel verhaal (plot, verhaalbijbel, deel 1/2). Een zin mag in meerdere camera-shots worden geknipt (`"shots"` per scène, knip op een woord), voor verhaal-Shorts met elke ~1,5 s een nieuw beeld; zie [verhaal-shorts.md](verhaal-shorts.md).

Een Short rendert in ~6-10 minuten op 4 cores. Kosten: alleen Claude en
ElevenLabs. `meta.json` bewaart per Short de kosten per stap
(`cost_breakdown_usd`: script, script_fix, clarity, staging, voice), de tokens
per stap en model (`llm_usage`) en de duidelijkheidsscore (`clarity`). Tot
28-11-2026 kostte een door Claude geschreven Short ~$0,35-0,48 (zie logboek);
met de gesplitste stappen is de verwachting ~$0,20-0,25. Welk model welke stap
doet, ook het ElevenLabs-stemmodel, kies je in het dashboard ("Models per step (Claude
and voice)"); zie `b2a/settings.py`. De stemprijs is credits x `PRICE_TTS_PER_1K_CHARS`
(standaard $0,068 per 1000 credits, Creator jaarlijks); `voice_credits` in meta.json
geeft het aantal credits, en het dashboard toont hoeveel credits er deze maand over zijn.

## Wat er per Short wordt opgeslagen

In `/data/shorts/<id>/` (op de server in het volume `book-to-animation-data`):

- `short.mp4`, `thumb.jpg`
- `script.json`: het complete script met scènes
- `meta.json`: alles om van te leren: episode, hoofdstuk, format, hook en
  hooktype, lengte, aantal woorden en scènes, sets, stem, muziek, SFX,
  trend-brief, kosten, review-status (`pending` / `approved` / ...) en wat er
  gepost is

Elke stap wordt gecachet. Een mislukte run kun je afmaken met `--id <id>`.

## Extra's

- **Geluidseffecten**: 9 soorten 8-bit geluiden (sting op de hook, whoosh bij
  een cut, geluid bij een reactie, chime aan het eind), in code gemaakt met
  een Python-versie van jsfxr. Sampler: `sfx/retro-sfx-sampler.mp3` in de projectbestanden.
- **Muziek**: per stemming (curious, tense, warm, playful, melancholy,
  triumphant) 4 nummers van ACE-Step, daarna hergebruikt. Zonder ACE-Step:
  chiptune uit code. Eigen `.mp3` in `assets/music/` wint altijd.
- **Trend research**: wekelijks zoeken op YouTube (yt-dlp) en Reddit (gratis),
  plus TikTok via ScrapeCreators. Claude maakt er een brief van (onderwerpen,
  hookpatronen, wat te vermijden, en per episode een score 0-10). Die brief
  gaat 14 dagen mee in de scriptprompt en bepaalt welke episode "next" wordt.
  Draaien: `python -m b2a.cli trends` of `POST /api/trends`. *Er is nog geen
  wekelijkse planning voor ingesteld.*
- **Leren van resultaten**: alles wat in `data/learnings.md` staat, krijgt de
  scriptschrijver bij elke nieuwe Short mee. Het dashboard (stream-clipper)
  haalt views/likes per post uit Postiz.

## Commando's (in de container of lokaal)

```bash
python -m b2a.cli episodes                    # plan bekijken (x = al gemaakt)
python -m b2a.cli make --episode n2-06        # één episode
python -m b2a.cli make --episode next         # volgende uit het plan
python -m b2a.cli make --topic "..." --idea "..."   # vrij onderwerp
python -m b2a.cli trends                      # trend research
python -m b2a.cli sfx                         # hele SFX-bibliotheek maken
python -m b2a.cli music                       # muziekbibliotheek vullen (ACE-Step)
python -m b2a.cli plan --book <slug>          # episodeplan voor een nieuw boek
python -m b2a.cli assets list                 # asset library (zie asset-library.md)
python -m b2a.cli clarity                     # laatste 10 Shorts opnieuw testen op duidelijkheid
python -m b2a.cli clarity --free <id>         # alleen de gratis checks, geen Claude
```

In Dokploy open je een shell in de container via de app → *Docker Terminal*.

## Een nieuw boek toevoegen

1. Maak `books/<slug>/book.json` (titel, auteur, samenvatting, trend-zoekwoorden) en kies een **stijl en cast** (zie [cast-en-duidelijkheid.md](cast-en-duidelijkheid.md)).
2. `python -m b2a.cli plan --book <slug>` laat Claude een episodeplan maken.
3. **Lees het plan zelf door**, pas aan wat niet klopt, en commit het.
4. Nieuwe sets, props of personages worden automatisch gemaakt als een script
   ze nodig heeft ([asset-library.md](asset-library.md)). Nieuwe *bewegingen*, of iets
   dat vast in de kit moet, voeg je toe in zowel `b2a/world.py` (de vormen) als
   `b2a/stage.py` (de catalogus die Claude krijgt).

## Regels voor de inhoud

- Eigen woorden en eigen voorbeelden, nooit lange stukken uit het boek.
- Alle personages en werelden zijn eigen ontwerpen uit simpele vormen.
- Gratis Piper-stem gebruikt? Zet "LibriTTS" (CC BY 4.0) in de beschrijving.
- YouTube demonetiseert "inauthentic content" (sjabloonvideo's met weinig
  variatie). Varieer daarom sets, problemen en eindes, kijk elke video na voor
  hij live gaat, en vink de AI-melding aan.
