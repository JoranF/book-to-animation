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

## Test-Short

Zelfde script als de verhaal-PoC "The Yellow House" (Enchiridion, Nia en Hollis), met
de gratis Piper-stem, eerst in remaster en nu in flat2d:

- `/mnt/project-files/assets/flat2d-stijl/` (in het project): voor/na-beeld en
  voor/na-video, en de volledige flat2d-Short.

Rendertijd: de 48 s lange Short (29 shots) renderde in ~16,5 min op 4 cores, tegen ~9,5 min voor remaster (~1,7x: 8 i.p.v. 4 samples voor de wazige achtergrond, plus de Freestyle-lijnen). Geen extra API-kosten.
