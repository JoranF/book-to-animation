# Tekst-overlay met Remotion (A/B-test)

Sinds 30-11-2026. Joran vroeg of Remotion + Three.js beter is dan Blender. Kort
antwoord: niet voor de 3D zelf. Onze hoekige, geschilderde low-poly look met zacht
licht, rim light en CRT heeft echte belichting en rendering nodig, en daar is
Blender veel beter in. Remotion is wél sterk in alles wat tekst en layout is:
geanimeerde captions, titels, labels, balken. Daarom een **hybride**: Blender blijft
de scènes maken, Remotion tekent de tekst erover.

## Wat het doet

Met de Remotion-overlay gaat de montage zo:

1. Blender rendert de scènes zoals altijd (`b2a/visuals.py`).
2. FFmpeg maakt de montage (knippen op de stem, CRT, muziek, effecten, loudnorm)
   **zonder** captions: `work/base.mp4` (`render.render(..., captions_on=False)`).
3. Remotion (`remotion/`, React in headless Chrome) rendert `short.mp4`: de
   base-video met daarop
   - **captions woord voor woord** in Press Start 2P: het gesproken woord springt
     geel op met een kleine "pop", woorden die nog komen staan half doorzichtig,
     elk groepje van max. 3 woorden komt met een veer-animatie binnen. Zelfde
     indeling in groepjes als de FFmpeg-captions (`caption_chunks`);
   - een **hook-kaart** bovenin (zwart vlak, gele rand, iets scheef) zolang de
     hook-zin klinkt (2 tot 3,5 s), daarna schuift hij weg;
   - een **naamlabel per spreker** (gekleurd, elke spreker altijd dezelfde kleur)
     boven de captions; de verteller krijgt geen label;
   - een dunne gele **voortgangsbalk** bovenaan met streepjes op elke nieuwe zin;
   - bij verhaal-Shorts in delen een **"PART 1/2"**-badge, die in de laatste 2 s
     verandert in "PART 2 NEXT >".
4. Lukt Remotion niet (geen Node, Chrome crasht, time-out), dan maakt FFmpeg de
   Short alsnog met de gewone captions. In `meta.json` staat dan
   `"overlay": "ffmpeg"` en de fout in `overlay_error`. Er gaat nooit een Short
   verloren door de overlay.

De captions staan op ~60% van de hoogte: onder de gezichten, maar boven de knoppen
en beschrijving van YouTube Shorts en TikTok.

## Aan- en uitzetten, A/B-test

Standaard staat het **uit** (`ffmpeg`): de pipeline doet precies wat hij eerst deed.

- Dashboard (book.joranit.com) → "A/B tests" → **Text overlay**:
  `ffmpeg captions (current)`, `only Remotion` of `ab (50/50)`. Bewaard in
  `/data/overlay.json`.
- Of env `OVERLAY_MODE` = `ffmpeg` / `remotion` / `ab` als startwaarde (het
  dashboard wint).
- API: `GET/PUT /api/overlay` (`{"mode": "ab"}`).

Elke Short krijgt `"overlay"` in `meta.json`. `learn.py` groepeert de cijfers
erop (views, kijkpercentage, 3-seconden-hold), net als bij de art style, en de
tabel staat in het dashboard naast die van de stijl. Het staat los van de
stijl-test: een Short kan remaster + remotion zijn, of classic + ffmpeg, enz.

## Op de server

Het Docker-image heeft er nu Node 22 bij (gekopieerd uit `node:22-slim`), de
bibliotheken die Chrome Headless Shell nodig heeft, `npm ci` van `remotion/` en
`npx remotion browser ensure` (Chrome wordt tijdens de build gedownload, niet bij
het renderen). Die laag staat ná de grote apt/pip-lagen, zodat die in de cache
blijven. Het image wordt ~300 MB groter.

Env (allemaal optioneel): `OVERLAY_MODE`, `REMOTION_CONCURRENCY` (Chrome-tabs
tegelijk, standaard de helft van de cores), `REMOTION_TIMEOUT` (standaard 1800 s),
`REMOTION_BROWSER` (eigen Chrome-pad, alleen voor lokaal testen).

## Rendertijd en kosten

Gemeten in de sandbox (4 cores) op de dialoog-Short `n2-06` (35 s, 1080x1920, 30 fps):

| Stap | Tijd |
| --- | --- |
| Blender-scènes (remaster) | ~7 min |
| FFmpeg-montage met captions (huidig) | ~1 min |
| FFmpeg-montage zonder captions + Remotion | ~1 min + ~2 min |

Dus ~2 minuten extra per Short; Blender blijft verreweg de grootste stap. Geen
API-kosten: Remotion draait lokaal.

**Licentie:** Remotion is gratis voor individuen en bedrijven tot 3 mensen. Wordt
het bedrijf groter, dan is een Remotion-companylicentie nodig.

## Lokaal proberen

```bash
cd remotion && npm ci
npx remotion studio src/index.ts    # preview in de browser, met voorbeeld-props
```

De compositie staat in `remotion/src/Short.tsx` (`ShortProps`), de props komen uit
`b2a/overlay.py` (`props()`): woorden met tijden, zinnen met spreker en label,
hook, titel, deel/delen, duur, fps, breedte en hoogte.

## Vergelijking

Voor/na op dezelfde Short (zelfde Blender-scènes, stem en muziek):
`/mnt/project-files/shorts/remotion-overlay-voor-na-v1.mp4` (links FFmpeg, rechts
Remotion).

## Ideeën voor later

- Per boek of format een andere caption-stijl (bijv. rustiger bij verhalen).
- Emoji/iconen bij sleutelwoorden, of een "kernzin" groot in beeld op het einde.
- Een eindkaart met de titel van de volgende aflevering.
- Long-form: hoofdstuktitels en een rustige ondertitelbalk via Remotion.
