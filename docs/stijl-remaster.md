# Stijl: remaster (meer detail)

Joran vond de animaties te low-poly (28-11-2026) en wilde meer detail, "een beetje"
zoals een handheld-remaster van een klassieke 3D-avonturengame. We kopiëren geen
bestaande game: geen personages, ontwerpen of kunst van een bestaande titel. We
nemen alleen de algemene stap: meer polygonen en meer detail, maar wél zichtbaar
hoekig (Joran: "i do like the blocky polygon look"). Geen gladde vormen: elk vlak
blijft een eigen vlak met vlakke belichting.

## Wat er anders is (`ART_STYLE=remaster`, standaard)

| Onderdeel | Classic | Remaster |
| --- | --- | --- |
| Vormen | kale kubussen, 5-6-hoekige buizen, grove bollen | blokken met een smalle schuine rand (chamfer), buizen met ~1,5x zoveel zijden (min. 8), bollen als facetten (ico); alles flat-shaded, je ziet elk polygoon |
| Materiaal | één vlakke kleur | "geschilderd": zachte vlekken van een lichtere en donkere tint, vloeren als zachte vlakken met vage tegels, randlicht op elk silhouet |
| Licht | harde schaduwen, geen anti-aliasing | zachte schaduwranden, anti-aliasing, denoiser (OpenImageDenoise) |
| Gezichten | blokjes als ogen | ogen met iris, pupil en glans, neus, oren, blosjes, mondhoeken, zware oogleden bij moe/boos/smirk |
| Lichaam | | nek, kraag, ronde schouders, manchetten, duim, ronde neuzen van schoenen; haar als kapsel op het hoofd (pieken, scheiding, knot met ring), snor en volle kin bij baarden |
| Sets | kaal | lambrisering, schilderij, gordijnen, vensterbank; buiten gras-plukjes, bloemen en steentjes (nooit waar de acteurs staan of op het pad); ronde bomen met wortels; huizen met kozijnen, bloembak, deurlijst, stoep en schoorsteen |
| Props | | bureau met lades, boek en mok; open haard met stenen, houtblokken, klok en kaarsen; stoel met kussen; bed met hoofdeinde |
| Resolutie | 360x640, eindbeeld grof uitvergroot | 540x960, eindbeeld zacht opgeschaald |
| CRT | sterke pixels, scanlines, kleurverschuiving | iets lichter (Joran: "a bit less crt"): pixels 1/2 i.p.v. 1/3, scanlines zwakker, minder kleurverschuiving, ruis en vignet |

Alles zit in `b2a/world.py` (`shape`, `material`, `build_face_remaster`, `scatter`,
props) en `b2a/render.py` (`crt_filter`, `scanlines`, `FILL`). De keuze staat in
`b2a/config.py` (`ART_STYLE`, `REMASTER`, `STYLE_WORDS` voor de prompts).

## Personages blijven in de set

In de laatste clips stonden personages soms door een stoel/bureau heen of buiten
de kamer. `build_scene` in `b2a/world.py` regelt dat nu bij het renderen, ook voor
oude scripts:
- Props die over de plek van een personage vallen (begin- en eindpunt van een loop)
  worden opnieuw gebouwd, net naast het personage (opzij; grote dingen zoals een
  huis naar achteren). Tapijt, pad, raam, wolken, heuvels en zwevende hoofden
  blijven staan.
- In kamers blijven personages binnen de muren (x tussen -3 en 3, niet voorbij
  y 3,8); op het eiland blijven ze op het eiland.

## Asset library en cast

Recepten (props, sets, personages, cast-looks per boek) zijn lijstjes vormen, dus
ze krijgen de nieuwe stijl vanzelf. De ontwerpprompt voor nieuwe assets vraagt nu
om meer detail in de zichtbare polygoon-stijl (8-45 onderdelen, 3-6 kleuren, `MAX_PARTS` 64). Previews worden bij
een stijlwissel automatisch opnieuw getekend.

## Rendertijd (gemeten in de cloud-sandbox, 4 cores)

| Shot | Classic | Remaster |
| --- | --- | --- |
| Studeerkamer, twee personages | 0,72 s/frame | 0,92 s/frame |
| Veld, close-up | 0,42 s/frame | 0,60 s/frame |

Ongeveer 1,3-1,4x zo lang. Eerder duurde een Short ~8 minuten renderen, nu naar
schatting ~11 minuten. Een ambient-occlusion-shader gaf nog iets meer diepte,
maar kostte 5x de tijd en is weggelaten. Renderen kost niets extra (eigen
server, geen API).

## Fable voor nieuwe modellen

Joran: "use fable for the models". De stap *New assets* (`ASSET_MODEL`) staat nu
standaard op Fable 5.2 in plaats van Sonnet 5.5. Fable kost per token ~4x zoveel
($8/$40 per miljoen tokens in/uit tegen $2/$10). Geschat gaat een nieuw asset van
~$0,05 naar ~$0,20; een Short maakt er hooguit `ASSET_MAX_NEW` (3), en hergebruik
kost niets. Terugzetten kan per stap in het dashboard ("Claude models per step").

## A/B-test: remaster tegen classic

Joran (28-11): "keep both styles and see which one performs better". Daarom krijgt
elke nieuwe Short één van de twee stijlen (`b2a/abtest.py`):
- De stijl staat in `meta.json` als `art_style` (en in `state.json`, zodat een
  hervatte Short dezelfde houdt; een "redo" houdt de stijl van het origineel).
- Blender krijgt de stijl per scène mee (env `ART_STYLE` voor dat proces), de
  eindmontage kiest de bijbehorende CRT. Er draaien dus beide stijlen naast elkaar.
- De feedback-loop (`learn.py`) groepeert views, kijk-% en 3-secondenhold ook per
  `art_style`; dat gaat mee in de prompt-tekst en het playbook.
- Dashboard (Book Shorts): blok **"A/B test: art style"** met per stijl het aantal
  Shorts, mediaan views, engagement, kijk-% en hold, de huidige leider en welke
  stijl de volgende Short krijgt. Stand kiezen:
  - `auto` (standaard): 50/50 tot beide stijlen `AB_MIN_POSTS` (6) Shorts met
    cijfers hebben; daarna krijgt de leider (hoogste mediaan views) de meeste
    Shorts en blijft de ander ~1 op 4 krijgen, zodat de test eerlijk blijft.
  - `ab`: altijd 50/50.
  - `remaster` / `classic`: alleen die stijl (test uit).
- Shorts van vóór de test (zonder `art_style`) tellen niet mee.

API: `GET /api/abtest`, `PUT /api/abtest` met `{"mode": "auto"}`.

## Terug naar één stijl

Kies in het dashboard bij de A/B-test `remaster` of `classic`.

Voor/na-beelden: `assets/remaster-stijl/` in de projectbestanden.
