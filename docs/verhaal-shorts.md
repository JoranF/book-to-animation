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

## Nog te bouwen (voorstel, in volgorde)

1. **Verhaal-schrijver** (`format: "story"` in het episodeplan): de schrijver
   krijgt een vaste boog: raadselachtige hook → inzet → conflict → dieptepunt →
   twist → payoff (of cliffhanger bij deel 1). Een waargebeurd-achtig of
   verzonnen verhaal dat het idee *bewijst* in plaats van uitlegt. De regie-stap
   (stager) maakt dan 2-3 shots per zin en een **verhaalbijbel** (wie, welke
   plekken, welke kleur heeft welk huis), zodat alles tussen shots gelijk blijft.
   De duidelijkheidscheck vraagt "kun je het verhaal navertellen?".
2. **Kit-uitbreidingen** die de referentie heeft en wij niet:
   - voertuigen en props die over een pad rijden (trein, ambulance), nu alleen
     wiebelen/draaien/pulseren;
   - een prop vasthouden (krant, kopje, kwast);
   - borden/kranten met een paar woorden tekst (echte tekst-texture, geen blokjes);
   - emotie-effecten: rood/paars hoofd, stoomwolkjes, zweetdruppel;
   - camera: whip-pan-overgang met bewegingsonscherpte, lage hoek, luchtshot.
3. **Series**: deel 1 eindigt op een cliffhanger, deel 2 komt een dag later
   (episodeplan krijgt `part_of`, posttekst "part 2 on my profile").
4. **A/B-test** verhaal vs. idee-Short in de feedback-loop (zoals de stijltest).
5. **Long form** = hoofdstukken van story mode achter elkaar (zie het long-form-plan).

## Kosten en rendertijd

- **Claude**: de tekst kost ongeveer hetzelfde. De regie-stap schrijft ~2,5x zoveel
  JSON (30 shots i.p.v. 12): schatting +$0,10-0,20 per Short (Sonnet). Nieuwe assets
  ~$0,20 per stuk met Fable, één keer; daarna hergebruikt.
- **ElevenLabs**: gelijk, de stem gaat per zin (~130 woorden ≈ 700-800 credits).
- **Renderen**: rendertijd hangt vooral af van het aantal seconden, niet van het
  aantal shots: de PoC (~50 s, 29 shots) renderde in ~9,5 min (remaster) en ~8 min (classic) op 4 cores, net als een gewone Short van die lengte.
  30 fps zou 2x zo lang duren; we blijven op 15 fps (past bij de retro-stijl).
