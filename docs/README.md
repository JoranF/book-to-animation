# Documentatie: book-to-animation

Dit is de levende documentatie van het project. Hier staat wat er gebouwd is,
hoe het werkt, hoe je het op de server zet en hoe je het aan iemand anders
overdraagt. Houd het bij: elke keer dat er iets verandert aan de setup, pas je
het bijbehorende bestand aan en zet je een regel in het [logboek](logboek.md).

> Geheimen (API-keys, wachtwoorden) staan **nooit** in deze docs, in de repo of
> in een chat. Ze staan alleen in het Environment-tabblad van Dokploy. In deze
> docs staan alleen de **namen** van de variabelen.

## Waar begin je?

| Je wilt... | Lees |
| --- | --- |
| In 5 minuten snappen wat dit is | [Overzicht](#in-het-kort) hieronder |
| Iemand inwerken of het project overdragen | [overdracht.md](overdracht.md) |
| Weten welke apps er op de server draaien en hoe ze samenhangen | [architectuur.md](architectuur.md) |
| De apps (opnieuw) opzetten op Dokploy | [dokploy-setup.md](dokploy-setup.md) |
| Begrijpen hoe een Short gemaakt wordt | [pipeline.md](pipeline.md) |
| Lange video's (10 tot 20 min) in delen maken en per deel controleren | [long-form.md](long-form.md) |
| De GPU en ACE-Step-muziek aan de praat krijgen | [gpu-acestep.md](gpu-acestep.md) |
| Postiz, YouTube en TikTok koppelen | [postiz-en-publiceren.md](postiz-en-publiceren.md) |
| Weten welke personages, props en achtergronden er zijn, en ze laten (her)maken | [asset-library.md](asset-library.md) |
| Welke cast en stijl elk boek heeft, en hoe scripts duidelijk blijven | [cast-en-duidelijkheid.md](cast-en-duidelijkheid.md) |
| De beeldstijl (remaster vs. classic), wat er veranderd is, de rendertijd en de A/B-test tussen de twee | [stijl-remaster.md](stijl-remaster.md) |
| De derde stijl: flat 2D cartoon (platte figuren met zwarte lijnen op de 3D-sets) en de A/B-test met drie stijlen | [stijl-flat2d.md](stijl-flat2d.md) |
| De tekst-overlay met Remotion (captions, hook-kaart, sprekerlabels) en de A/B-test tegen de FFmpeg-captions | [remotion-overlay.md](remotion-overlay.md) |
| Hele verhalen vertellen in een Short (story mode, meerdere shots per zin) en wat daarvoor nog moet | [verhaal-shorts.md](verhaal-shorts.md) |
| Feedback geven op Shorts, leren van analytics, automatisch posten per account | [feedback-loop-en-autopost.md](feedback-loop-en-autopost.md) |
| Iets is stuk (521, 502, lege tab, build faalt) | [problemen-oplossen.md](problemen-oplossen.md) |
| Zien wat er wanneer gedaan is | [logboek.md](logboek.md) |
| Weten wat er nog open staat | [status-en-open-punten.md](status-en-open-punten.md) |

Het zusterproject **stream-clipper** (Twitch-clips, en tegenwoordig ook hét
dashboard voor alles) heeft zijn eigen docs:
https://github.com/JoranF/stream-clipper/tree/main/docs

## In het kort

- **Doel:** filosofieboeken (eerst *The Courage to Be Disliked*) omzetten in
  geanimeerde YouTube Shorts / TikToks, later ook long form, zo veel mogelijk
  automatisch, om met YouTube geld te verdienen.
- **Stijl:** sinds 28-11-2026 de "remaster"-stijl: gestileerd 3D zoals een
  handheld-remaster van een oude 3D-game (meer polygonen en detail maar zichtbaar
  hoekig, geschilderde kleuren, zacht licht), met een lichter CRT-filter. Nieuwe
  assets ontwerpt Fable 5.2. Daarvoor late-jaren-90 low-poly;
  die kan terug met `ART_STYLE=classic`. Alleen eigen personages, geen bestaande
  game-IP. Beide stijlen draaien in een A/B-test. Zie [stijl-remaster.md](stijl-remaster.md).
  Sinds 30-11-2026 doet een derde stijl mee: `flat2d` (platte 2D-cartoonfiguren met
  dikke zwarte lijnen op de 3D-sets, wazige achtergrond, geen CRT). Zie [stijl-flat2d.md](stijl-flat2d.md).
- **Taal van de video's:** Engels.
- **Eén Short = één smal idee** uit één hoofdstuk (episodeplan van 45 afleveringen).
- **Hoe:** Claude schrijft het script, ElevenLabs spreekt de stemmen in,
  headless Blender rendert de 3D-beelden, FFmpeg monteert alles met captions,
  geluidseffecten en muziek. Postiz plaatst op YouTube en TikTok.
- **Waar:** alles draait op de eigen Dokploy-server (`*.joranit.com`, via Cloudflare).
- **Niet gebruiken:** Higgsfield en fal (bewust geschrapt).
