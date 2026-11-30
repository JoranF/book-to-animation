# Lange video's (10 tot 20 minuten, 16:9)

Naast Shorts maakt de app nu ook lange verhaal-video's die psychologie en
filosofie uitleggen. Pagina: `/longs` (link bovenaan de hoofdpagina). Code:
`b2a/longform.py`.

## Waarom in delen

Een script van 15 minuten in één keer schrijven en renderen geeft fouten die
je pas na uren renderen ziet. Daarom gaat het in kleine stappen, en wordt elke
stap eerst gecontroleerd:

1. **Outline** (`LONG_WRITER_MODEL`, standaard Fable 5.2): titel, belofte, het
   verhaal van de Jongen, 4 tot 8 delen met beats en een teaser per deel,
   lessen, bronnen. Een strenge **editor** (`LONG_REVIEW_MODEL`, standaard
   Fable 5.2) controleert feiten, verzonnen citaten, veiligheid en structuur.
   Haalt het geen `LONG_REVIEW_MIN` (8) of zit er een fout in, dan herschrijft de
   schrijver één keer. Daarna keur jij hem goed of geef je feedback.
2. **Per deel**: de dialoog wordt geschreven met alle eerdere delen als context,
   de editor controleert (feiten, citaten, continuïteit, logica, helderheid,
   herhaling, tempo, beeld), één herschrijfronde, dan 3D-staging (in stukken van
   12 scènes), stem en render in 16:9. Jij kijkt het deel en keurt goed of geeft
   feedback. Dan wordt **alleen dat deel** opnieuw gemaakt; de oude versie blijft
   staan (`part_02_v1/`) om te vergelijken.
3. **Eindvideo** als alle delen goedgekeurd zijn: titelkaarten "PART 2" tussen de
   delen, hoofdstukken met tijdstempels in de beschrijving, een thumbnail met de
   tekst uit de outline, en `long.mp4`.

Het vinkje "Skip my checks" laat stappen die de editor goedkeurt automatisch
doorgaan (handig als het eenmaal goed loopt).

## Wat de schrijver meekrijgt (uit het onderzoek, nov 2026)

- Binnen 10 seconden de titel bewijzen met een concreet moment, dan waarom het
  ertoe doet, dan een belofte. Geen begroeting.
- Eén verhaal draagt de hele video: de Jongen heeft een herkenbaar probleem,
  de Filosoof begeleidt hem met één idee.
- Elk deel opent met waarom het nu telt en eindigt met een teaser.
- Elke 60 tot 90 seconden verandert er iets (wending, grap, plek, vraag).
- Een bruikbaar inzicht vroeg, de grootste onthulling rond tweederde, eindigen
  met 3 concrete lessen en een vraag voor de reacties.
- Ongeveer 140 woorden per minuut, simpele taal. Nooit citaten verzinnen; de
  Filosoof is geen therapeut.

## Instellingen (Dokploy Environment, allemaal optioneel)

| Variabele | Standaard | Wat |
| --- | --- | --- |
| `LONG_WRITER_MODEL` / `LONG_WRITER_EFFORT` | `claude-fable-5-2` / `high` | Outline en delen schrijven (ook te kiezen bij "Claude models per step") |
| `LONG_REVIEW_MODEL` / `LONG_REVIEW_EFFORT` | `claude-fable-5-2` / `high` | De editor |
| `LONG_REVIEW_MIN` | `8` | Minimale editor-score zonder herschrijven |
| `LONG_WPM` | `140` | Spreektempo voor de woordenaantallen |
| `LONG_SUBTITLES` | `1` | Rustige ondertitels onderin (0 = uit) |
| `LONG_MUSIC_VOLUME` | `0.10` | Muziek zachter dan bij Shorts |

## Kosten en tijd (schatting)

- Claude: outline + 6 delen met controle, met Fable ongeveer $3 tot $8 per video.
- ElevenLabs: ~2.000 woorden, ongeveer 12.000 tekens.
- Renderen: een Short van 40 s kost 6 tot 10 min op 4 cores, dus een deel van
  2 tot 3 minuten ongeveer 20 tot 45 minuten, een hele video 2,5 tot 4 uur. De
  worker doet steeds één stap (één deel) en zet de video dan achteraan in de rij,
  zodat Shorts er tussendoor kunnen.

## Na de render: uploaden, A/B-test en leren (30-11-2026)

Lange video's gaan naar het **YouTube-kanaal van de boeken** (zelfde kanaal als de
Shorts, als gewone video, alleen YouTube; besluit Joran 30-11-2026 avond). Het uploaden, de A/B-test en
het ophalen van de cijfers doet de Studio (stream-clipper, pagina **Long videos**,
zie `docs/lange-videos.md` daar). De boek-app levert en leert (`b2a/longlearn.py`):

- `GET /api/longs/{id}/package`: video, beschrijving met hoofdstukken, tags en tot
  drie versies van titel + thumbnail (A = de titel en thumbnail van de outline,
  B en C = `title_options` / `thumbnail_options` op een beeld uit een later deel).
  De extra thumbnails worden bij de eerste aanvraag gemaakt, dus ook voor oudere video's.
- `PATCH /api/longs/{id}/feedback`: de Studio stuurt elke 6 uur views, kijk-%,
  retentiecurve, verkeersbronnen en de stand van de A/B-test.
- `POST /api/longs/{id}/sent`: de YouTube-link na het uploaden.
- `GET /api/longs-learnings`: wat de schrijvers nu te horen krijgen.

Wat er geleerd wordt: hoeveel kijkers er na 30 seconden nog zijn, de drie grootste
dalingen in de curve (met het deel en de zin die op dat moment klonk) en welke
titel/thumbnail won. Vanaf `LONG_PLAYBOOK_MIN` (standaard 2) video's met cijfers
schrijft Claude (`ANALYSIS_MODEL`) maximaal 1x per dag een long-form playbook
(`DATA_DIR/long_playbook.json`). Playbook en bevindingen gaan mee in de prompt van
de outline en van elk deel. De outline vraagt nu ook `thumbnail_options` en `tags`.

## Automatisch de volgende video (30-11-2026)

`POST /api/longs-auto` (body optioneel `book`, `minutes`) start de volgende lange
video als er geen in de maak is en geen afgemaakte op upload wacht. De Studio roept
dit elke 6 uur aan. Onderwerp: eerst het plan-onderwerp ("Why you can't stop caring
what people think", Third Night), dan `IDEAS`, daarna kiest Claude (`ANALYSIS_MODEL`)
een nieuw onderwerp. Altijd met `auto_approve`. Een mislukte video wordt tot 3 keer
opnieuw geprobeerd, daarna overgeslagen. Env: `LONG_BOOK` (standaard
`courage-to-be-disliked`), `LONG_MINUTES` (standaard 14).

## Nog niet gedaan

- Shorts knippen uit de lange video.
