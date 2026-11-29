# Verhaal-Shorts (story mode)

Joran deelde op 29-11-2026 een referentievideo: een 3D-animatie die in ~40 s een
heel verhaal vertelt ("He sawed gaps into a railroad every 39 feet..."). Vraag:
kunnen wij dat ook? Antwoord: **ja**, de basis (3D-kit, verteller, eigen cast,
asset library, captions) hebben we al. Wat ontbrak staat hieronder, met wat er al
gebouwd is en wat nog moet.

## Wat de referentie doet

| | Referentie | Onze Shorts tot nu toe |
| --- | --- | --- |
| Opbouw | Eén verhaal: raadselachtige hook ("hij zaagde gaten in het spoor") → inzet (twee bedrijven racen, wie eerst is wint alles) → held → conflict (baas wordt paars) → held houdt vol → lijkt te verliezen (rivaal wint, iedereen spot) → "then summer comes, something weird..." = cliffhanger naar deel 2 | Eén idee rond één alledaagse situatie, 8-12 zinnen, uitleg + payoff |
| Lengte | ~38 s verhaal, ~115 woorden, 1 verteller (+1 geciteerde zin) | 35-45 s, 80-105 woorden |
| Shots | ~30-35 shots: elke ~1,1 s een nieuw beeld, ook midden in een zin | 1 shot per zin (~3-4 s) |
| Plekken | 8+ (kloof, brug, luchtshot, station, treinwagon, perron, close-ups) | 2-3 sets per Short |
| Props met tekst | Spandoek "FIRST LINE IN GETS IT ALL!", krant "THE CLICKETY CLACK LINE!", kalender "MAY 1880": de props vertellen mee | Tekst in beeld is verboden (gaf zwevende blokken) |
| Acteren | Gezicht wordt paars, stoomwolkjes, zweetdruppel, krant in de hand | Moods, gebaren, reacties, mond beweegt |
| Camera | Luchtshots, lage hoek, whip-pans met bewegingsonscherpte als overgang | push_in, pull_back, orbit, rise, track, close-ups |
| Techniek | Gestileerde 3D (rondhoofdige poppetjes met dunne ledematen), 30 fps, rijke sets | Low-poly 3D, 15 fps, CRT |

Hoe het precies gemaakt is, weten we niet (de claim "door Claude gemaakt" is niet
te controleren). Het lijkt op: script door een LLM, daarna een 3D-engine met een
vaste set poppetjes en per verhaal een paar nieuwe sets/props. Dat is dezelfde
aanpak als onze pipeline.

## Al gebouwd (PR "story mode", 29-11-2026)

- **Meerdere shots per zin.** Een scène (één ingesproken zin) mag nu `"shots"`
  hebben: `[{"at_word": 0, "stage": {...}}, {"at_word": 5, "stage": {...}}]`, max
  5 per zin. Shot 2 begint op woord 5 van die zin. De stem blijft per zin (dus
  geen extra ElevenLabs-kosten); alleen het beeld knipt vaker. Scènes zonder
  `shots` werken precies als vroeger.
  Code: `_validate_shots` in `b2a/script.py`, `expand_shots` in `b2a/voice.py`,
  `b2a/pipeline.py`. `meta.json`: `scene_times` blijft per zin (voor de
  feedback-loop), nieuw `shot_times` en `shot_count`.
- Een whoosh-geluid alleen bij een nieuwe zin, niet bij elke cut (anders 30
  whooshes in 40 s).
- **Proof of concept** "The Yellow House" (Enchiridion: wat anderen denken ligt
  niet bij jou): 15 zinnen, 29 shots, 4 nieuwe assets met de hand ontworpen
  zoals de asset-designer ze zou maken (sets `grey_street` en `snow_street`, props
  `ambulance` en `paint_bucket`, personage `hollis`). Script:
  `examples/story-yellow-house/` (script, assets, render-script). Video in de projectmap:
  `shorts/yellow-house-story-poc-v1.mp4` (gratis Piper-stem, geen ElevenLabs).

## Verhaal-schrijver (gebouwd 29-11-2026, tweede PR)

Een aflevering met `"format": "story_arc"` wordt een verhaal-Short:

- **Schrijver** (Opus): krijgt de verhaalregels (`STORY_ARC_RULES` in
  `b2a/script.py`) bovenop de gewone regels: één plot dat het idee *bewijst*
  zonder te preken, 110-140 woorden, 10-16 zinnen. Eerst een plan met hook
  (raadselachtige actie), inzet, conflict, dieptepunt, twist (vooraf opgezet met
  een detail) en payoff. Namen voor de hoofdpersoon en de tegenpartij, 3+ plekken.
  De verteller vertelt; de cast van het boek mag rollen spelen en zegt samen
  hooguit 4 zinnen, ook in een dialoog-boek (de stijlcheck wordt dan "verhaal").
  Nooit verzonnen gebeurtenissen als echte geschiedenis brengen, geen echte
  levende mensen, geen verhaal uit het boek navertellen.
- **Duidelijkheidscheck**: de testkijker moet ook de plot kunnen navertellen;
  een ontbrekende stap of een twist die niet was opgezet is een "major" probleem.
- **Regie** (Sonnet): schrijft eerst een **verhaalbijbel** (plekken, wie speelt
  wie, welke dingen in welke kleur waar) en geeft elke zin 1-3 shots die op een
  woord knippen (minstens 3 woorden per shot), met shotgroottes als een
  storyboard. De bijbel staat in `script.json` (`bible`).
- **Series**: `"part"`/`"parts"` maakt deel 1 een cliffhanger (geen payoff) en
  `"continues": "<episode-id>"` geeft deel 2 de tekst van het gemaakte deel 1
  mee, met een recap van één zin als hook. "Next" kiest deel 2 pas als deel 1
  gemaakt is.
- **Hoe start je er een?** In het dashboard bij "Own topic" de format "Story"
  kiezen, of via de API `{"topic": ..., "format": "story_arc"}`, of CLI
  `--format story_arc`. Vrije onderwerpen worden nooit vanzelf een verhaal.
  In het Courage-plan staan twee verhaal-afleveringen: `n3-10` en `n3-11`
  ("The violinist nobody stopped for", deel 1 en 2).
- **In de Clipper Studio** (stream-clipper, tab Book Shorts, clipper.joranit.com):
  verhaal-afleveringen staan in de lijst als `[Story 1/2]`, deel 2 is grijs tot
  deel 1 gemaakt is, en bij "Own topic" kies je "Story". Op de kaart van een
  Short staat "Story · part 1 of 2 · 29 shots". De book-app zet daarvoor `part`
  en `parts` in `meta.json`.
- **Nog niet getest tegen de echte Claude API** (alleen met nep-antwoorden in
  `tests/test_story_writer.py`): kijk de eerste echte verhaal-Short na (shots
  per zin, bijbel, kosten van de regie-stap).

## Nog te bouwen (voorstel, in volgorde)

1. **Kit-uitbreidingen** die de referentie heeft en wij niet:
   - voertuigen en props die over een pad rijden (trein, ambulance), nu alleen
     wiebelen/draaien/pulseren;
   - een prop vasthouden (krant, kopje, kwast, viool);
   - borden/kranten met een paar woorden tekst (echte tekst-texture, geen blokjes);
   - emotie-effecten: rood/paars hoofd, stoomwolkjes, zweetdruppel;
   - camera: whip-pan-overgang met bewegingsonscherpte, lage hoek, luchtshot.
2. **Posten van series**: deel 2 een dag na deel 1 inplannen, posttekst
   "part 2 on my profile".
3. **A/B-test** verhaal vs. idee-Short in de feedback-loop (zoals de stijltest).
4. **Long form** = hoofdstukken van story mode achter elkaar (zie het long-form-plan).

## Kosten en rendertijd

- **Claude**: de tekst kost ongeveer hetzelfde. De regie-stap schrijft ~2,5x zoveel
  JSON (30 shots i.p.v. 12): schatting +$0,10-0,20 per Short (Sonnet). Nieuwe assets
  ~$0,20 per stuk met Fable, één keer; daarna hergebruikt.
- **ElevenLabs**: gelijk, de stem gaat per zin (~130 woorden ≈ 700-800 credits).
- **Renderen**: rendertijd hangt vooral af van het aantal seconden, niet van het
  aantal shots: de PoC (~50 s, 29 shots) renderde in ~9,5 min (remaster) en ~8 min (classic) op 4 cores, net als een gewone Short van die lengte.
  30 fps zou 2x zo lang duren; we blijven op 15 fps (past bij de retro-stijl).
