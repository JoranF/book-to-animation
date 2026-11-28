# Stijl: remaster (meer detail)

Joran vond de animaties te low-poly (28-11-2026) en wilde meer detail, "een beetje"
zoals een handheld-remaster van een klassieke 3D-avonturengame. We kopiëren geen
bestaande game: geen personages, ontwerpen of kunst van een bestaande titel. We
nemen alleen de algemene stap: van hoekig en vlak naar rond, gedetailleerd en
zacht belicht, nog steeds gestileerd en speels.

## Wat er anders is (`ART_STYLE=remaster`, standaard)

| Onderdeel | Classic | Remaster |
| --- | --- | --- |
| Vormen | kale kubussen, 5-6-hoekige buizen, grove bollen | afgeronde (beveled) blokken, buizen met 12+ zijden, gladde bollen; heuvels/zon extra glad |
| Materiaal | één vlakke kleur | "geschilderd": zachte vlekken van een lichtere en donkere tint, vloeren als zachte vlakken met vage tegels, randlicht op elk silhouet |
| Licht | harde schaduwen, geen anti-aliasing | zachte schaduwranden, anti-aliasing, denoiser (OpenImageDenoise) |
| Gezichten | blokjes als ogen | ogen met iris, pupil en glans, neus, oren, blosjes, mondhoeken, zware oogleden bij moe/boos/smirk |
| Lichaam | | nek, kraag, ronde schouders, manchetten, duim, ronde neuzen van schoenen; haar als kapsel op het hoofd (pieken, scheiding, knot met ring), snor en volle kin bij baarden |
| Sets | kaal | lambrisering, schilderij, gordijnen, vensterbank; buiten gras-plukjes, bloemen en steentjes (nooit waar de acteurs staan of op het pad); ronde bomen met wortels; huizen met kozijnen, bloembak, deurlijst, stoep en schoorsteen |
| Props | | bureau met lades, boek en mok; open haard met stenen, houtblokken, klok en kaarsen; stoel met kussen; bed met hoofdeinde |
| Resolutie | 360x640, eindbeeld grof uitvergroot | 540x960, eindbeeld zacht opgeschaald |
| CRT | sterke pixels, scanlines, kleurverschuiving | hetzelfde volle CRT-effect (Joran: "mag je houden"), alleen pixels van de rendermaat (1/2 i.p.v. 1/3) |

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
om meer detail (8-45 onderdelen, 3-6 kleuren, `MAX_PARTS` 64). Previews worden bij
een stijlwissel automatisch opnieuw getekend.

## Rendertijd (gemeten in de cloud-sandbox, 4 cores)

| Shot | Classic | Remaster |
| --- | --- | --- |
| Studeerkamer, twee personages | 0,72 s/frame | 0,98 s/frame |
| Veld, close-up | 0,42 s/frame | 0,65 s/frame |

Ongeveer 1,4-1,5x zo lang. Eerder duurde een Short ~8 minuten renderen, nu naar
schatting ~11-12 minuten. Een ambient-occlusion-shader gaf nog iets meer diepte,
maar kostte 5x de tijd en is weggelaten. Kosten blijven gelijk (alles op eigen
server, geen API).

## Terug naar de oude stijl

Zet in Dokploy de env var `ART_STYLE=classic` en redeploy.

Voor/na-beelden: `assets/remaster-stijl/` in de projectbestanden.
