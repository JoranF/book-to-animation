# Asset library: personages, props en achtergronden

Sinds 28-11-2026. Code: `b2a/assets.py` (bibliotheek), `b2a/world.py` (bouwt de
recepten in Blender), `b2a/script.py` (`ensure_assets`, de 3D-regie vraagt nieuwe
assets aan).

## Twee soorten assets

| Soort | Wat | Waar |
| --- | --- | --- |
| **Ingebouwd** | De vaste kit in code: de Jongeman, de Filosoof, de vader, grijze mensen, 7 sets, 23 props | `b2a/world.py` + `b2a/stage.py` |
| **Gegenereerd** | Door Claude gemaakt toen een script iets nodig had dat er nog niet was (een telefoon, een klaslokaal, een leraar) | `/data/assets/<prop\|set\|character>/<naam>.json` op het volume |

Een gegenereerd asset is een klein JSON-"recept" van vormen (box, tube,
ball, ...) met kleuren, plus optioneel een beweging (bob, spin, sway, pulse). Een
personage is een "look" (huid, kleren, haar, bril, ...) op hetzelfde lichaam als de
vaste cast, dus het beweegt net zo. Bij het maken rendert Blender er een preview van:
`/data/assets/previews/<soort>-<naam>.png`.

De vormen worden getekend in de huidige stijl (`ART_STYLE`): in de remaster-stijl
worden dezelfde recepten vanzelf fijner gefacetteerd en gedetailleerder, dus bestaande assets en
cast-looks hoeven niet opnieuw door Claude ontworpen te worden. Na een stijlwissel
tekent de app bij het opstarten alle previews opnieuw (bijgehouden in
`/data/assets/previews/.style`); met de hand: `python -m b2a.cli assets preview`
(zonder naam = alles). Wil je één asset echt rijker laten ontwerpen, gebruik dan
"rebuild" met een notitie (bijv. "meer details, handgrepen, tweede kleurtint").

## Hoe het werkt bij een nieuwe Short

1. De 3D-regie (Sonnet 5.5) krijgt de kit **en de bibliotheek** ("LIBRARY") mee en
   gebruikt bestaande assets gewoon op naam.
2. Heeft een scène iets nodig dat er niet is, dan zet de regie het in `new_assets`
   met naam, soort, omschrijving en tags.
3. Eerst **hergebruik**: dezelfde naam, een alias, dezelfde naam anders geschreven
   (`smart_phone` = `smartphone`), of een naam die in de tags staat ("phone" vindt de
   smartphone). Iets dat alleen een woord deelt ("phone booth") telt niet. Nieuwe
   personages worden nooit omgewisseld voor de vaste cast.
4. Niets gevonden: `ASSET_MODEL` (standaard Fable 5.2) ontwerpt het, de vorm wordt
   gecontroleerd (max. 48 onderdelen, geldige kleuren en maten) en het wordt
   opgeslagen. Elke volgende Short hergebruikt het.
5. Maximaal `ASSET_MAX_NEW` (standaard 3) nieuwe assets per Short. `0` = alleen kit
   en bibliotheek.
6. Bij het renderen gaan de recepten mee in de scène naar Blender. `meta.json` krijgt
   `assets_made` (wat nieuw was) en `assets_used` (naam → versie).

Nieuwe personages spreken niet: de stemmen zijn er alleen voor verteller, Filosoof en
Jongeman.

## Opnieuw maken (rebuild)

- **Rebuild next time**: het asset wordt opnieuw gemaakt zodra een Short het weer
  gebruikt. Met een notitie ("maak hem groter", "rode kleur") die het model meekrijgt.
- **Rebuild now**: meteen opnieuw maken (los van een Short).
- De vorige 5 versies blijven bewaard in `history` van het JSON-bestand; het
  versienummer gaat omhoog.
- Een **ingebouwde** prop of set kun je ook laten herbouwen: dan komt er een
  gegenereerde versie die het origineel vervangt. "Back to built-in" zet het origineel
  terug.
- **De Jongeman en de Filosoof zijn op slot.** Die veranderen nooit, zodat elke
  aflevering dezelfde show is.

## Waar bedien je het

- **book.joranit.com** → uitklapblok *Asset library*: alles met preview, versie,
  hoe vaak gebruikt, knoppen voor rebuild en verwijderen.
- **API** (basic auth, zelfde wachtwoord als de app):
  - `GET /api/assets`: alles (ingebouwd + gegenereerd), zonder recepten
  - `GET /api/assets/{soort}/{naam}`: één asset met recept
  - `GET /api/assets/{soort}/{naam}/preview`: de PNG
  - `POST /api/assets`: `{kind, name, description, tags}` zelf iets laten maken
  - `POST /api/assets/{soort}/{naam}/rebuild`: `{note, now}`
  - `DELETE /api/assets/{soort}/{naam}/rebuild`: rebuild-markering weghalen
  - `PATCH /api/assets/{soort}/{naam}`: tags, aliassen of omschrijving aanpassen
  - `DELETE /api/assets/{soort}/{naam}`: gegenereerd asset weg (ingebouwd komt terug)
- **CLI** in de container:

```bash
python -m b2a.cli assets list
python -m b2a.cli assets new smartphone --kind prop --note "a black phone with a blue screen"
python -m b2a.cli assets rebuild smartphone --kind prop --note "bigger screen"         # volgende keer
python -m b2a.cli assets rebuild smartphone --kind prop --note "bigger screen" --now   # nu
python -m b2a.cli assets reset chair --kind prop      # terug naar het ingebouwde origineel
python -m b2a.cli assets preview classroom --kind set
```

## Instellingen (env, namen)

`ASSET_MODEL`, `ASSET_EFFORT`, `ASSET_MAX_NEW`, `ASSET_PREVIEWS` (`0` = geen
preview-render). Model en effort zijn ook te kiezen in het dashboard bij
"Claude models per step" (stap *New assets*).

## Kosten

Een nieuw asset is één aanroep van `ASSET_MODEL` (Fable: geschat ~$0,20, Sonnet ~$0,05) en ~2 s Blender voor de
preview. Hergebruik kost niets. De tokens staan in `meta.json` onder stap `assets`.

## Gedetailleerde 3D-modellen (fal.ai)

Sinds 30-11-2026 kan een prop een echt 3D-model krijgen in plaats van losse
blokjes. Dat gebeurt **één keer per asset-versie** en wordt daarna in elke
video hergebruikt (`b2a/meshgen.py`):

1. **Conceptbeeld** met `fal-ai/nano-banana-pro`: het object alleen, op wit, in
   de late-90s console-stijl van het kanaal (vaste stijlzin in `meshgen.STYLE`).
2. **Beeld naar 3D** met `tripo3d/p2/image-to-3d`, low-poly (3000 vlakken) met
   textuur. Opgeslagen als `DATA_DIR/assets/meshes/prop-<naam>-v<versie>.glb`.
3. **Blender** (`world.mesh_prop`) zet het model op de vloer, even hoog als de
   prop die het vervangt, en geeft het dezelfde vlakke retro-belichting als de
   rest. De textuur wordt verkleind tot 256 px zonder filtering (pixelig).

Wat een model krijgt:
- Elke **nieuwe prop** die Claude maakt, behalve props die bewegen (die houden
  hun onderdelen). De blokjesversie blijft als reserve.
- **Ingebouwde meubels** via de knop "Detailed models for the built-in
  furniture" of "Make 3D model" per prop: desk, bookshelf, chair, bed,
  briefcase, tree, house. Ook de ingebouwde sets (studeerkamer, slaapkamer,
  stad, weide) gebruiken die modellen dan. "Back to built-in" zet de code-
  versie terug. "Rebuild now" maakt een nieuw model, met je notitie erbij.
- **Sets** mogen nu ook bibliotheek-props plaatsen (max. 24), zodat een
  nieuwe set vol gedetailleerde spullen kan staan.

De vaste personages (youth, philosopher) blijven zoals ze zijn.

Vergelijking (30-11-2026, bureau): Tripo P2 hield alles (boeken, rollen,
inktpot, kaars) in 0,7 MB; Hunyuan 3.6 liet de kaars weg en gaf 2,4 MB.
Rendertijd bleef gelijk (~2 s per frame-test).

Instellingen: `FAL_KEY` (nodig; zonder sleutel gewoon blokjes),
`MESH_ASSETS=0` (uit), `MESH_IMAGE_MODEL`, `MESH_3D_MODEL` (ook
`hunyuan-3d/v3.6/image-to-3d` of `fal-ai/trellis-2`), `MESH_FACES`,
`MESH_TEXTURE`. Kosten (geschat): ~$0,15 voor het beeld plus de 3D-stap,
samen ongeveer $0,20 tot $0,50 per prop, eenmalig.
