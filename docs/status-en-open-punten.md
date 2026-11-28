# Status en open punten

Stand: 27-11-2026. Werk dit bij als iets klaar is of erbij komt.

## Werkt

- book-to-animation draait op https://book.joranit.com (status done).
- Shorts maken via de tab Book Shorts in het dashboard (clipper.joranit.com).
- Postiz draait, account bestaat.
- GPU zichtbaar voor Docker met `--gpus all` (driver 580 + toolkit).

## Nog niet getest tegen de echte diensten

- De Claude-scriptaanroep met het stage-formaat (alleen met mocks getest). De
  ElevenLabs v4-aanroep werkt wel in productie (meta.json: `elevenlabs:eleven_v4`).
- Het blok met ElevenLabs-credits in het dashboard (`/api/voice/usage`) is alleen met
  een mock getest; werkt de key niet voor `/v1/user/subscription`, dan staat er een melding.
- Posten via Postiz naar YouTube/TikTok.
- `SFX_VOLUME` 0.25 is een gok; nog niet beluisterd in een echte Short.
- Het gesplitste script (dialoog op Opus, check en 3D-regie op Sonnet 5.5) is alleen
  met mocks getest. Bij de eerste echte Short: `cost_breakdown_usd`, `clarity` en de
  animatie vergelijken met een oude Short. Is de regie zwakker, zet `STAGE_MODEL`
  terug op `claude-opus-5-5`.
- De asset library (nieuwe props/sets/personages door Claude, rebuild) is getest met
  mocks en echte Blender-renders van voorbeeldrecepten, maar nog niet met een echte
  Claude-aanroep. Bij de eerste Short die iets nieuws vraagt: preview bekijken in
  *Asset library* op book.joranit.com en zo nodig "Rebuild" met een notitie.
- De stemprijs in `meta.json` gaat uit van Creator jaarlijks ($0,068 per 1000 credits,
  `PRICE_TTS_PER_1K_CHARS`). Tijdens de 3 gratis maanden is het echte bedrag $0;
  `voice_credits` in meta.json is het eerlijke getal.
- Cast per boek en strengere duidelijkheidscheck (PR "Script per boek") zijn met mocks
  en echte Blender-renders van de 11 nieuwe personages getest, nog niet met echte
  Claude- en ElevenLabs-aanroepen. Bij de eerste Short van een nieuw boek: luister of
  de stemmen passen en kijk `clarity` (score, rounds) en de kosten van `script_fix` na.

## Open

| Punt | Wie | Notitie |
| --- | --- | --- |
| PR #2 (ACE-Step build-fix) mergen, acestep-app terug naar `claude/project-thread-es72oc` | Joran / Claude | |
| acestep: eerste start bekijken (GPU, model laden), bibliotheek vullen, daarna stoppen | Claude | laatste status in Dokploy: error |
| PR #3 (CRT zonder bolling) reviewen en mergen | Joran | |
| YouTube API-audit en TikTok app review | Joran | zie [postiz-en-publiceren.md](postiz-en-publiceren.md); tot die tijd YouTube privé, TikTok via inbox |
| `DISABLE_REGISTRATION=true` in Postiz controleren | Joran | standaard staat hij open |
| Wekelijkse trend research inplannen (Dokploy schedule) | Claude | `python -m b2a.cli trends` |
| Analytics-loop afmaken: stats op dag 2 en 7 → playbook voor de scripts | later | pas defaults aanpassen bij ≥10 clips per variant |
| Long form bouwen | later | plan bestaat, niets gebouwd; wie keurt script en ruwe montage goed? |
| Oude studio-app uitzetten of verwijderen | Joran | niet meer nodig |
