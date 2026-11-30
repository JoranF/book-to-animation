# Stijl: flat 2D cartoon (`flat2d`)

Joran deelde op 30-11-2026 een ChatGPT-prompt van de grote "narrated cartoon story"
Shorts-kanalen: platte 2D-cartoonfiguren die precies naspelen wat een snelle verteller
zegt, op rijke, gestileerde 3D-achtergronden. Die kanalen maken dat met AI-video
(één clip per shot): duur per Short en de figuren veranderen van shot tot shot.

Wij maken dezelfde soort look in Blender, met onze eigen personages en sets: goedkoop
(geen extra API-kosten) en elk shot dezelfde figuren. Het is de derde stijl in de
A/B-test, naast `remaster` en `classic`. We kopiëren geen personages of ontwerpen van
een ander kanaal; alleen de algemene look (platte figuren met dikke zwarte lijnen op 3D).

## Wat er anders is

| Onderdeel | Remaster | Flat 2D |
| --- | --- | --- |
| Personages | geschilderde, hoekige 3D-vormen met licht en schaduw | één vlakke kleur per onderdeel (emissie, geen licht of schaduw), ronde vormen (veel zijden), dikke zwarte omlijning (Freestyle, alleen om de personages) |
| Gezichten | iris, pupil, glans, neus, blosjes | twee zwarte stip-ogen, korte zwarte wenkbrauwen, donkere mondlijn, zachte blosjes; geen neus |
| Handen | manchet en duim | gewone ronde cartoonhand |
| Sets | hoekig, geschilderd | zelfde sets en props, maar gladde ronde vormen (scherpe randen blijven scherp) |
| Licht | zon met zachte rand | breder, warmer daglicht, iets meer hemellicht |
| Camera | alles scherp | geringe scherptediepte: wat de camera bekijkt is scherp, de achtergrond wazig |
| Nabewerking | lichte CRT (pixels, scanlines, ruis) | geen CRT: scherpe opschaling, warmere en verzadigde kleuren, zacht vignet |
| Resolutie | 540x960 | 540x960 (zelfde) |

De personages werpen nog wel schaduw op de vloer, zodat ze in de set "staan".

## Code

- `b2a/config.py`: `ART_STYLE=flat2d` zet `FLAT2D` aan (`REMASTER` blijft aan voor de
  set-details).
- `b2a/world.py`: `flat_material`, `_toon_shape`, `build_face_flat`, `_freestyle`,
  `_smooth`; alles wat binnen `Character(...)` (en een zwevend hoofd) wordt gebouwd
  komt in de collectie `cartoon` en krijgt de platte look en de lijnen.
- `b2a/render.py`: `crt_filter("flat2d")` en een lege scanline-laag.
- `b2a/abtest.py`: derde stijl in de test.

Instelbaar met env-variabelen (optioneel):

| Naam | Standaard | Wat |
| --- | --- | --- |
| `FLAT2D_OUTLINE` | `3.0` | dikte van de zwarte lijn in pixels op 540 breed (eindbeeld: x2) |
| `FLAT2D_FSTOP` | `0.8` | diafragma: lager = wazigere achtergrond |
| `AB_STYLES` | `remaster,classic,flat2d` | welke stijlen meedoen in de A/B-test (bijv. `remaster,flat2d`) |

## A/B-test met drie stijlen

- `auto` en `ab`: de stijlen wisselen elkaar af; de stijl die het langst niet gebruikt
  is gaat eerst. Een nieuwe stijl (flat2d) krijgt dus niet alle Shorts tot hij is
  bijgetrokken, maar doet gewoon mee in de beurt (1 op 3).
- `auto`, zodra elke stijl `AB_MIN_POSTS` (6) Shorts met cijfers heeft: de stijl met de
  hoogste mediaan views krijgt de meeste Shorts, elke andere stijl blijft 1 op 4 krijgen.
- Dashboard: "only flat 2D cartoon" zet de test uit en maakt alles in flat2d.
- `learn.py` groepeert al op `art_style`, dus de analyse toont flat2d vanzelf.

## Rijkere decors en minder herhaling (30-11-2026, tweede ronde)

Joran na de eerste test: "dont re use models to often", "the backgrounds are too simple",
"built real scenrys", "use image gen for inspo and then copy that".

- **Concept eerst, dan namaken.** Nieuwe module `b2a/concept.py`: voordat een nieuwe set
  wordt ontworpen, schildert een beeldmodel hoe de plek eruit moet zien; Claude (de
  asset-ontwerper) krijgt die afbeelding mee en bouwt hem na met onderdelen en props
  (`concept.COPY_RULES`). Aanbieders: `CONCEPT_PROVIDER=auto|openai|gemini|off`, met
  `OPENAI_API_KEY` of `GEMINI_API_KEY` (geen fal, geen Higgsfield). Zonder sleutel staat
  het uit en werkt alles zoals eerst. `CONCEPT_KINDS` (standaard `set`). Plaatjes in
  `DATA_DIR/assets/concepts/`, pad in het asset als `concept`. Kosten ~$0,02-0,05 per
  nieuwe set (sets worden daarna hergebruikt); nog niet in de kostenberekening per Short.
- **Echte decors.** De set-ontwerper mag nu 120 onderdelen en 60 props gebruiken (was 64 /
  24) en krijgt de opdracht lagen te bouwen: stoeprand, stoep, hekjes en heggen, tuinen,
  huizen, tweede rij, bomen, heuvels/bergen, wolken. `ground.scatter: false` zet de
  willekeurige grasplukjes uit als de set zijn eigen grond legt.
- **10 nieuwe kit-props:** `fence`, `hedge`, `bush`, `mailbox`, `bench`, `street_lamp`,
  `car`, `bicycle`, `flower_pot`, `mountains` (ook voor de stager, in `stage.py`).
- **Elk exemplaar anders.** `house` (breedte, 1-3 verdiepingen, dak: zadel/schild/plat/steil,
  deur links/midden/rechts, luiken, veranda, schoorsteen, bloembakken), `tree` (rond, den,
  populier, maat, groentinten) en alle nieuwe props krijgen per positie een eigen variant
  (`_rng`, vast per plek, dus elk frame hetzelfde). Grijze figuranten (`grey`) krijgen
  elk een eigen bouw, kapsel, kleding en gezicht (`grey_look`).
- **Sets niet steeds hetzelfde.** In de bibliotheeklijst voor de stager staat bij een set die
  al in `SET_REUSE_LIMIT` (3) Shorts zat: kies of maak een andere plek, tenzij het
  verhaal daar terugkomt.
- **flat2d-lucht:** een geschilderd verloop (licht en warm aan de horizon).
- **Sneller bouwen.** Onderdelen met dezelfde vorm delen nu één mesh (`_shared`); een set
  met ~1300 onderdelen bouwt in ~1,6 s i.p.v. ~37 s per shot. Geldt voor alle stijlen.
- De Yellow House-straat (`examples/story-yellow-house/make_assets.py`) is opnieuw gebouwd
  naar twee conceptbeelden (dag en sneeuw), in `/mnt/project-files/assets/flat2d-stijl/concepts/`.

## Test-Short

Zelfde script als de verhaal-PoC "The Yellow House" (Enchiridion, Nia en Hollis), met
de gratis Piper-stem, eerst in remaster en nu in flat2d:

- `/mnt/project-files/assets/flat2d-stijl/` (in het project): voor/na-beeld en
  voor/na-video, en de volledige flat2d-Short.

Rendertijd v1: de 48 s lange Short (29 shots) renderde in ~16,5 min op 4 cores, tegen ~9,5 min voor remaster (~1,7x: 8 i.p.v. 4 samples voor de wazige achtergrond, plus de Freestyle-lijnen). Geen extra API-kosten.

Rendertijd v2 (rijker decor, 30-11-2026): ~30 min op 4 cores in de sandbox voor dezelfde
49 s (v1: ~16,5 min). Het bouwen is snel geworden; de extra tijd zit in het renderen van
de veel grotere decors (~1300 onderdelen per shot). Bestanden: `yellow-house-flat2d-v2.mp4`
en `v1-vs-v2-rijker-decor.mp4/.jpg` in `/mnt/project-files/assets/flat2d-stijl/`.
