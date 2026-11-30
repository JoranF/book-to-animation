# Opzetten op Dokploy (stap voor stap)

Zo zet je alles vanaf nul op, of controleer je of het nog klopt. Volgorde:
Postiz → book-to-animation → stream-clipper (dashboard) → acestep (optioneel).

## Gouden regels

1. **Geheimen alleen in Dokploy.** Elke app heeft een tabblad *Environment*.
   Daar komen de keys en wachtwoorden. Nooit in git, nooit in een chat (ook niet
   met Claude).
2. **Environment opslaan vervangt alles.** Dokploy (en de Claude-connector)
   slaat het Environment-veld in één keer op. Wie via de API één regel wil
   toevoegen zonder de rest te kennen, wist de bestaande geheimen. Voeg regels
   dus zelf toe in de browser en laat de rest staan. Claude kan de waarden niet
   zien (ze komen terug als `[REDACTED]`), en geeft daarom regels om te plakken.
3. **Domeinpoort = de poort van de app**, niet de standaard 3000. Al onze
   eigen apps luisteren op **8000**, Postiz op **5000**.
4. **Deploy na elke env-wijziging** (knop *Deploy* of *Redeploy*), anders ziet
   de container de nieuwe waarde niet.
5. Na een push naar de ingestelde branch bouwt Dokploy zelf opnieuw
   (auto-deploy). book-to-animation bouwt ~15 minuten, stream-clipper ~1-2
   minuten, acestep ~45 minuten.

## Voorbereiding

- Een server met Dokploy (en daarmee Docker en Traefik).
- In Dokploy: *Settings → Git* de **Dokploy GitHub App** geïnstalleerd op
  `JoranF/book-to-animation` en `JoranF/stream-clipper`.
- In Cloudflare een A-record per subdomein (`book`, `clipper`, `postiz`,
  eventueel `studio`) naar het IP van de server. Proxy (oranje wolk) mag aan;
  zet SSL/TLS dan op **Full** zodat Cloudflare HTTPS naar Traefik praat.

## 1. Postiz

1. Nieuw project `postiz` → *Create Service → Template* → **Postiz**.
2. Domein: `postiz.joranit.com`, service `postiz-app`, poort **5000**, HTTPS met Let's Encrypt.
3. Environment (namen; waarden zelf kiezen of uit de developer-portals):
   - `POSTIZ_HOST`, `JWT_SECRET`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `TEMPORAL_USER`, `TEMPORAL_PASSWORD`
   - `DISABLE_REGISTRATION` — **zet op `true` zodra je eigen account bestaat**, anders kan iedereen zich registreren (standaard `false`!)
   - Per platform dat je wilt koppelen: `YOUTUBE_CLIENT_ID`/`YOUTUBE_CLIENT_SECRET`, `TIKTOK_CLIENT_ID`/`TIKTOK_CLIENT_SECRET` (ook beschikbaar: Facebook, Instagram, LinkedIn, X)
   - Optioneel `OPENAI_API_KEY` (alleen voor de AI-chat in Postiz; zonder deze key loopt die vast, de rest werkt)
4. Deploy. Er draaien 6 containers. In de logs van de backend hoort
   "Configuration check completed without any issues" te staan.
5. Log in, maak je account, zet daarna `DISABLE_REGISTRATION=true` en redeploy.
6. *Settings → Public API*: maak de API-key. Die gaat als `POSTIZ_API_KEY` naar stream-clipper.

YouTube en TikTok koppelen: zie [postiz-en-publiceren.md](postiz-en-publiceren.md).

## 2. book-to-animation (Shorts maken)

1. Project `book-to-animation` → *Create Service → Application*.
2. Provider GitHub, repo `JoranF/book-to-animation`, branch
   `claude/project-thread-es72oc` (dit is de deploy-branch; de repo heeft geen
   `main`). Build type **Dockerfile**, pad `Dockerfile`.
3. *Advanced → Volumes*: volume `book-to-animation-data` op **`/data`**
   (alle Shorts, muziekbibliotheek, SFX, trends staan hier).
4. Domein `book.joranit.com`, poort **8000**, HTTPS.
5. Environment:

   | Naam | Verplicht | Wat |
   | --- | --- | --- |
   | `APP_PASSWORD` | ja | Login van de webapp (willekeurige gebruikersnaam) en de API. stream-clipper gebruikt hem ook |
   | `ANTHROPIC_API_KEY` | ja | Claude schrijft de scripts |
   | `ELEVENLABS_API_KEY` | ja voor goede stemmen | Zonder: gratis Piper-stem |
   | `ACESTEP_URL` | nee | `http://b2a-acestep:8001` als ACE-Step draait |
   | `ACESTEP_API_KEY` | nee | Zelfde waarde als in de acestep-app |
   | `SCRAPECREATORS_API_KEY` | nee | TikTok in de trend research |
   | `STUDIO_URL` | nee | Link naar het dashboard in de webapp |
   | (modellen per stap) | nee | De vijf regels hieronder zijn alleen de standaard: in het dashboard (Book Shorts → "Claude models per step", of book.joranit.com) kies je per stap model en effort; dat wordt bewaard in `DATA_DIR/model_settings.json` en wint van de env |
   | `SCRIPT_MODEL` / `SCRIPT_EFFORT` | nee | Schrijft de dialoog. Standaard `claude-opus-5-5`, `high` |
   | `STAGE_MODEL` / `STAGE_EFFORT` | nee | Maakt de 3D-regie per scène. Standaard `claude-sonnet-5-5`, `medium` (goedkoopst: `claude-haiku-5-5`) |
   | `CHECK_MODEL` / `CHECK_EFFORT` | nee | Duidelijkheidscheck. Standaard `claude-sonnet-5-5`, `low` |
   | `CLARITY_MIN` | nee | Score (1-10) waaronder de schrijver herschrijft (een "major" probleem altijd). Standaard 8, `0` = check uit. Let op: een waarde uit het dashboard wint |
   | `CLARITY_ROUNDS` | nee | Hoe vaak de schrijver maximaal herschrijft. Standaard 2 |
   | `ASSET_MODEL` / `ASSET_EFFORT` | nee | Maakt nieuwe props, sets en personages voor de asset library. Standaard `claude-fable-5-2` (Joran, 28-11; ~4x Sonnet per token), `medium` |
   | `ASSET_MAX_NEW` | nee | Hoeveel nieuwe assets één Short mag laten maken. Standaard 3, `0` = alleen kit en bibliotheek |
   | `ART_STYLE` | nee | `remaster` (standaard: meer polygonen en detail, zichtbaar hoekig, zacht licht, lichtere CRT) of `classic` (oude low-poly look) of `flat2d` (platte 2D-cartoon, zie stijl-flat2d.md). Wordt alleen gebruikt voor previews en als de A/B-test uit staat. Zie stijl-remaster.md |
   | `AB_STYLE_MODE` | nee | Startwaarde van de A/B-test van de stijl: `auto` (standaard), `ab`, `remaster`, `classic` of `flat2d`. Het dashboard wint |
   | `AB_STYLES` | nee | Welke stijlen meedoen in de A/B-test, standaard `remaster,classic,flat2d` |
   | `CONCEPT_PROVIDER` | nee | `auto` (standaard: de eerste met een sleutel), `openai`, `gemini` of `off`: conceptbeeld voor elke nieuwe set, zie stijl-flat2d.md |
   | `OPENAI_API_KEY` of `GEMINI_API_KEY` | nee | Sleutel voor die conceptbeelden; zonder sleutel geen concepten |
   | `CONCEPT_KINDS`, `SET_REUSE_LIMIT` | nee | Voor welke soorten assets een concept (standaard `set`); na hoeveel Shorts een set "kies een andere plek" krijgt (3) |
   | `FLAT2D_OUTLINE`, `FLAT2D_FSTOP` | nee | Lijndikte (3.0) en diafragma (0.8) van de flat2d-stijl |
   | `FAL_KEY` | voor flat2d-sprites | fal.ai-sleutel: maakt in flat2d de 2D-sprites en geschilderde achtergronden (één keer per personage/prop/set, ~$0,10-0,15 per beeld). Zonder sleutel blijft flat2d 3D. |
   | `SPRITE_MODEL`, `FLAT2D_SPRITES`, `FLAT2D_PLATE_BACK`, `FLAT2D_PLATE_FSTOP` | nee | Beeldmodel (`google/nano-banana-2.1`), sprites aan/uit (`0` = uit), afstand (12) en waas (2.2) van de achtergrond, zie stijl-flat2d.md |
   | `AB_MIN_POSTS` | nee | Shorts met cijfers per stijl voordat `auto` een winnaar kiest. Standaard 6 |
   | `OVERLAY_MODE` | nee | Startwaarde van de tekst-overlay: `ffmpeg` (standaard, de huidige captions), `remotion` of `ab` (50/50). Het dashboard wint. Zie remotion-overlay.md |
   | `REMOTION_CONCURRENCY` / `REMOTION_TIMEOUT` | nee | Hoeveel Chrome-tabs Remotion tegelijk gebruikt (standaard: de helft van de cores) en hoe lang een render mag duren (standaard 1800 s) |
   | `ASSET_PREVIEWS` | nee | `0` = geen preview-PNG renderen bij nieuwe assets. Standaard aan |
   | `ANALYSIS_MODEL` / `ANALYSIS_EFFORT` | nee | Trend-brief en playbook. Standaard `claude-sonnet-5-5`, `medium` |
   | `ELEVENLABS_VOICE_<NAAM>` | nee | Voice-id van een personage, wint van `book.json` in elk boek (bijv. `_NARRATOR`, `_PHILOSOPHER`, `_YOUTH`, `_EMPEROR`) |
   | `ELEVENLABS_MODEL`, `ELEVENLABS_FALLBACK_MODEL`, `ELEVENLABS_STABILITY` | nee | Standaard `eleven_v4`, `eleven_multilingual_v2`, 0.5. Het model kies je ook in het dashboard (dat wint van de env) (natuurlijk; lager = meer acteren maar wildere volumesprongen) |
   | `TTS_BACKEND` | nee | `auto`, `elevenlabs` of `piper` |
   | `SFX_VOLUME`, `SFX_VARY`, `MUSIC_VOLUME` | nee | Mixniveaus (0.25 / 1 / 0.16) |
   | `MUSIC_BACKEND`, `MUSIC_PER_MOOD`, `ACESTEP_TIMEOUT` | nee | `auto`, 4, 900 |
   | `TRENDS_MAX_AGE_DAYS` | nee | 14 |
   | `RENDER_WORKERS` | nee | Scènes tegelijk renderen (2) |
   | `PRICE_*` | nee | Alleen voor de kostenschatting in `meta.json`. Claude-prijzen staan per model in `config.MODEL_PRICES`; `PRICE_TTS_PER_1K_CHARS` = dollar per 1000 ElevenLabs-credits (standaard 0.068 = Creator jaarlijks; maandelijks Creator ±0.18, API pay-as-you-go 0.08) |

6. Deploy (~15 min). Check https://book.joranit.com: inlogscherm met basic auth.

## 3. stream-clipper (het dashboard)

Zie de docs van stream-clipper voor alle variabelen:
https://github.com/JoranF/stream-clipper/blob/main/docs/dokploy-setup.md.
Kort: Compose-service uit `JoranF/stream-clipper` @ `main`, domein
`clipper.joranit.com` → service `clipper`, poort 8000, HTTPS (Twitch-embeds
werken alleen op HTTPS). Koppel daarna in *Settings → Book to Animation* het
adres `https://book.joranit.com` met het `APP_PASSWORD` van stap 2.

## 4. acestep (muziek op de GPU, optioneel)

Alleen als de GPU werkt. Volledige uitleg: [gpu-acestep.md](gpu-acestep.md).

1. Project `book-to-animation` → *Create Service → Compose*, naam `acestep`.
2. GitHub, repo `JoranF/book-to-animation`, branch `claude/project-thread-es72oc`
   (zodra PR #2 gemerged is), compose path `musicgen/docker-compose.yml`,
   watch path `musicgen/**`. **Auto-deploy uit**: elke build duurt ~45 min.
3. Environment: `ACESTEP_API_KEY=` (lange willekeurige string). Zelfde waarde
   plus `ACESTEP_URL=http://b2a-acestep:8001` in book-to-animation.
4. Geen domein: alleen book-to-animation praat ermee, over `dokploy-network`.
5. Deploy. De eerste start downloadt ~10 GB modellen.
6. Muziekbibliotheek vullen (`python -m b2a.cli music` in de book-to-animation-
   container, of gewoon Shorts maken), daarna **acestep stoppen** om RAM vrij
   te maken. De nummers blijven in `/data/music/<mood>/`.

## 5. (Oud) studio

Niet meer nodig sinds het dashboard in stream-clipper zit. Wil je hem toch:
Application uit deze repo, Dockerfile `studio/Dockerfile`, watch path
`studio/**`, poort 8000. Env: `STUDIO_PASSWORD`, `POSTIZ_URL`,
`POSTIZ_API_KEY`, `SOURCE_SHORTS_URL` + `SOURCE_SHORTS_PASSWORD`
(= `APP_PASSWORD`), `SOURCE_CLIPS_URL` + `SOURCE_CLIPS_PASSWORD`
(= `REVIEW_PASSWORD` van stream-clipper).

## Controlelijst na het opzetten

- [ ] https://postiz.joranit.com laadt, registratie staat dicht
- [ ] https://book.joranit.com vraagt om een wachtwoord en toont de episodes
- [ ] https://clipper.joranit.com laadt, de tab Book Shorts toont episodes (koppeling werkt)
- [ ] In het dashboard zie je de Postiz-kanalen bij "Send"
- [ ] (GPU) `docker run --rm --gpus all ubuntu nvidia-smi` op de server toont de 1050 Ti
