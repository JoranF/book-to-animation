# Logboek

Wat er wanneer gedaan is, nieuwste onderaan per dag. Voeg bij elke
verandering een regel toe (datum, wat, waarom, link naar PR/commit).

## 26-11-2026: start en eerste pipeline

- Idee: filosofieboeken → geanimeerde Shorts, eerst *The Courage to Be Disliked*.
  Advies vooraf: semi-automatisch starten, eigen invalshoek (YouTube-regels
  voor AI-content), ~10 Shorts testen voor verder automatiseren.
- Keuzes van Joran: **geen Higgsfield**; stijl late-90s low-poly 3D met CRT;
  taal Engels; draaien op eigen Dokploy-server.
- Eerste versie met fal voor beelden en scripts (commit `20ee8b2`), maar fal-
  tegoed op en wens voor meer controle → overgestapt op **headless Blender**
  voor echte low-poly 3D en **ElevenLabs** voor stemmen (`94f058d`).
- Joran: "per hoofdstuk één idee, anders lijkt alles op elkaar" → **episodeplan**
  van 45 afleveringen; scripts via **Claude API** in plaats van fal; fal
  helemaal verwijderd; personages die echt met elkaar praten (`7fdaf4a`).
- Stemmen naar **Eleven v4** met regie-tags en pauzes (`45cac18`).
- Postiz gekozen als tool voor meerdere accounts/platforms en zelf gehost op
  Dokploy (postiz.joranit.com).
- Posten via Postiz vanuit de webapp (`73690f6`), daarna één dashboard voor
  alle pipelines (`105a02f`), en die als losse **Studio**-app (`e94fc59`,
  studio.joranit.com).
- Onderzoek engagement + analytics-loop: playbook met creatieve standaarden
  (hook op 0 s, 20-40 s, elke 1,5-3 s een nieuw beeld, captions woord voor
  woord, loop-einde). Gratis analytics via YouTube Analytics API / Postiz.
- Plan voor long form gemaakt (12-16 min, niets gebouwd).
- Domeinen van sslip.io naar `*.joranit.com` via Cloudflare. book.joranit.com
  gaf geen site: domeinpoort stond op 3000 → **8000** gezet.
- Env-variabelen: Claude kan ze niet veilig via de connector zetten (alles
  wordt vervangen) → Joran plakt zelf.

## 27-11-2026: geluid, muziek, GPU, één dashboard

- Uit de resourcelijst van Nick Saraev gekozen: **jsfxr** (retro SFX),
  **ACE-Step 1.5** (muziek op eigen GPU), **trend research**
  (ScrapeCreators-skills). Blender MCP en mocap bewust nog niet.
- [PR #1](https://github.com/JoranF/book-to-animation/pull/1) gemerged: SFX,
  ACE-Step-koppeling, trends.
- GPU-traject:
  - Dokploy zag geen GPU. `lspci`: **GTX 1050 Ti** (Pascal).
  - Driver **580** + NVIDIA Container Toolkit geïnstalleerd door Joran.
  - nvidia als standaard Docker-runtime gezet → **Dokploy plat** (Traefik
    Exited, 521/502). Teruggezet; GPU wordt nu per compose aangevraagd.
  - torch cu128 heeft geen sm_61 → eigen `musicgen/Dockerfile` met **cu126**.
  - Eerste build faalde op de eigen GPU-check (geen GPU tijdens build) →
    [PR #2](https://github.com/JoranF/book-to-animation/pull/2): check op
    ingebakken lijst, Python via uv. Pascal-check geslaagd.
  - acestep-app in Dokploy aangemaakt (auto-deploy uit), staat tijdelijk op
    de branch van PR #2. Laatste deploy: status **error/onbekend**, eerste
    start nog niet gezien.
- Postiz nagelopen: 6 containers op, configuratie zonder fouten, account
  bestaat. Uitgezocht wat nodig is voor YouTube- en TikTok-koppeling en audits.
- stream-clipper werd het **ene dashboard** voor clips én Book Shorts
  (stream-clipper PR #3). De Studio-app hier is daardoor niet meer nodig.
- [PR #3](https://github.com/JoranF/book-to-animation/pull/3) (open): de
  bolling (barrel warp) uit het CRT-effect gehaald.
- Documentatie (deze map) gestart.

## 28-11-2026: feedback-loop en automatisch posten

- Joran: "de feedback-functie ook voor de boekvideo's, en het moet zichzelf verbeteren
  op analytics en mijn feedback". Redo met feedback, vaste notities, cijfers uit Postiz
  in de script-prompt en een Claude-playbook vanaf 8 geposte Shorts (`b2a/learn.py`,
  [PR #7](https://github.com/JoranF/book-to-animation/pull/7)). Zie
  [feedback-loop-en-autopost.md](feedback-loop-en-autopost.md).
- In het clipper-dashboard: automatisch posten per account aan/uit en clips van één
  upload spreiden over dagen ([stream-clipper PR #9](https://github.com/JoranF/stream-clipper/pull/9)).

## 28-11-2026: kosten per Short omlaag en duidelijkere scripts

- Joran: "videos kosten nu 40 cent in plaats van 10, wat is er veranderd?" en "de
  verhalen zijn soms moeilijk te begrijpen". Gemeten in de `meta.json`'s op de server:
  niets was duurder geworden. De Short van 11 cent (n1-02 *Anger is a tool*) had een
  handgeschreven voorbeeldscript, dus geen Claude-aanroep. Alle Shorts met een
  Claude-script kostten $0,35-0,48: Claude ~$0,21-0,35 (Opus 5.5 op effort high,
  7.700-12.700 output-tokens, vooral denkwerk en de lange 3D-regie-JSON) en de stem
  ~$0,11-0,14. De schatting rekende bovendien met $5/$25 in plaats van de echte
  Opus 5.5-prijs $4/$20.
- Script nu in stappen op het model dat erbij past: Opus schrijft alleen de dialoog,
  Sonnet 5.5 doet een duidelijkheidscheck (score 1-10, één herkansing onder de 7) en
  de 3D-regie (`"props": "same"` scheelt herhaling). Trend-brief en playbook ook op
  Sonnet. Shorts korter: 80-105 woorden, 8-12 scènes (35-45 s). Schrijfregels voor
  duidelijkheid: één idee in één zin, één alledaagse situatie van begin tot eind,
  geen jargon, payoff recht uitgesproken. `meta.json` krijgt kosten per stap,
  tokens per model en de duidelijkheidsscore; het dashboard toont ze.
  Nieuwe env-namen: `STAGE_MODEL`, `STAGE_EFFORT`, `CHECK_MODEL`, `CHECK_EFFORT`,
  `CLARITY_MIN`, `ANALYSIS_MODEL`, `ANALYSIS_EFFORT`.
- Joran: "geef in de webfront de opties welk model voor wat". Per stap (dialoog,
  3D-regie, duidelijkheidscheck, trends/playbook) model en effort kiezen, plus de
  duidelijkheidsdrempel, in het dashboard en op book.joranit.com. Opgeslagen in
  `DATA_DIR/model_settings.json` (`b2a/settings.py`), API `GET/PUT /api/settings/models`;
  de env-variabelen blijven de standaard. Geldt vanaf de volgende Short.

## 28-11-2026: asset library voor personages, props en achtergronden

- Joran: "worden personages, items en achtergronden opgeslagen zodat we ze kunnen
  hergebruiken, en als er iets nieuws nodig is of iets opnieuw moet, automatisch
  toevoegen of opnieuw maken?" Antwoord: de vaste kit (cast, 7 sets, 23 props) stond
  al in code en zag er dus altijd hetzelfde uit, maar iets nieuws kon niet: de regie
  moest zich behelpen met de kit.
- Nieuw: **asset library** (`b2a/assets.py`, zie [asset-library.md](asset-library.md)).
  De 3D-regie mag nieuwe props, sets en (zwijgende) personages aanvragen; eerst wordt
  op naam, alias en tags hergebruikt, anders ontwerpt `ASSET_MODEL` (Sonnet 5.5) een
  low-poly recept dat in `/data/assets` wordt bewaard, met preview-PNG. Assets kun je
  markeren voor rebuild (met notitie), ook ingebouwde props en sets; de Jongeman en de
  Filosoof zitten op slot. Beheer via book.joranit.com (*Asset library*), de API
  `/api/assets` en `python -m b2a.cli assets`. Nieuwe env-namen: `ASSET_MODEL`,
  `ASSET_EFFORT`, `ASSET_MAX_NEW`, `ASSET_PREVIEWS`. `meta.json` krijgt
  `assets_made` en `assets_used`.
- Fout "Streaming is required for operations that may take longer than 10 minutes"
  bij het maken van een Short: de 3D-regie vraagt tot 32k tokens, en de Anthropic SDK
  weigert dan een gewone (niet-streamende) aanroep. `b2a/llm.py` streamt nu altijd
  (`messages.stream` + `get_final_message`), voor alle Claude-stappen.

## 28-11-2026: rustigere stem, geen losse blokjes, 413 bij posten

- Joran: "de voice-over komt soms niet natuurlijk over, dan zacht dan ineens schreeuwen".
  Oorzaak: tags als `[whispers]` en `[shouts]` in de regels, stabiliteit 0.4, en elke regel
  kwam met zijn eigen volume binnen. Nu: elke regel wordt los genormaliseerd (compressor +
  loudnorm, `b2a/voice.py`), schreeuw-tags/HOOFDLETTERS/"!!" worden eruit gehaald voordat de
  tekst naar ElevenLabs gaat, de scriptschrijver krijgt die tags niet meer aangeboden en moet
  op gewoon praatvolume schrijven, en `ELEVENLABS_STABILITY` staat standaard op 0.5.
- Joran: "in de animatie komen er soms blokjes voor". Oorzaak: de 3D-regie gebruikte de
  gloeiende `cube`-prop als symbool (bv. vier woorden die in de lucht zweven) en zette props
  in de lucht ("telefoon in de hand"). `cube` is uit de kit en wordt uit oude stages
  gehaald; props boven bureauhoogte gaan op het bureau of de grond; de regie krijgt de regel
  dat niets zweeft en ideeën niet als vormen getoond worden.
- 413 "Payload Too Large" bij automatisch posten: opgelost in stream-clipper (upload over het
  interne netwerk, anders eerst kleiner maken). Zie [problemen-oplossen.md](problemen-oplossen.md).

## 28-11-2026: eigen cast per boek en duidelijkere scripts

- Joran: "de scripts voelen soms nog moeilijk te begrijpen, en niet elk boek moet met
  de jongeman en de filosoof". Gecheckt op een echte Short van vandaag (Meditations,
  `med1-01`): Stoïcijnse ideeën werden toch door de Jongeman en de Filosoof verteld,
  en de check gaf 7/10 met zes problemen (o.a. raadselzin "Only one of you is awake"
  op het kernmoment); 7 was precies genoeg, dus er werd niets herschreven.
- Nieuw: **stijl en vaste cast per boek** (`b2a/cast.py`, `book.json` → `style`,
  `narrator`, `characters`): dialoog (Courage, Prince, Art of War, Wisdom of Life),
  verhaal met verteller (Enchiridion, Shortness of Life, Habit) of solo-host
  (Meditations, Beyond Good and Evil). Elk personage heeft naam, rol, karakter, vaste
  look (wordt één keer in de asset library gezet en op slot gezet) en een eigen
  ElevenLabs-stem (premade stemmen) + Piper-spreker. De 3D-regie mag geen vast
  personage van een ander boek gebruiken.
- **Duidelijkheid**: nieuwe schrijfprompt (eerst plannen: idee, situatie, wat mensen
  denken, payoff; dingen bij naam noemen; geen raadsels; idee twee keer zeggen),
  gratis taalchecks (`b2a/clarity.py`), test-kijker geeft problemen als major/minor.
  Een major probleem → altijd herschrijven, ook bij een voldoende score;
  `CLARITY_MIN` standaard 8, `CLARITY_ROUNDS` 2, duidelijkste versie blijft.
  `python -m b2a.cli clarity` test oude Shorts opnieuw. Let op: het dashboard had
  `clarity_min` = 7 bewaard; dat wint van de nieuwe standaard tot je het aanpast.
- Zie [cast-en-duidelijkheid.md](cast-en-duidelijkheid.md).

## 28-11-2026: meer detail, remaster-stijl

- Joran: animaties te low-poly, liever meer detail, een beetje als een handheld-
  remaster van een klassieke 3D-game (alleen de algemene stijl, eigen personages).
- Nieuw: `ART_STYLE=remaster` (standaard): meer polygonen,
  geschilderde materialen met randlicht, zachte schaduwen + anti-aliasing +
  denoiser, gedetailleerde gezichten en kleding, aangeklede sets en props,
  540x960 renderen en een lichter CRT-filter. `ART_STYLE=classic` = oude look.
- Asset library: recepten en cast-looks krijgen de stijl vanzelf; previews worden
  bij een stijlwissel opnieuw getekend; ontwerpprompt vraagt meer detail.
- Rendertijd ~1,4-1,5x (Short ~8 → ~11-12 min). Zie [stijl-remaster.md](stijl-remaster.md).
- Feedback Joran: CRT-effect houden → volle CRT terug (pixels op rendermaat).
  Personages liepen in de laatste clips door props of uit de set: props maken nu
  plaats voor personages en personages blijven binnen kamer/eiland.
- Feedback Joran (ronde 2): "a bit less crt", "i do like the blocky polygon look",
  "a bit more details but polygon look so more polygons", "use fable for the models".
  → Geen gladde vormen meer: flat-shaded, blokken met smalle chamfer, ~1,5x zoveel
  zijden, facet-bollen. CRT lichter. `ASSET_MODEL` standaard Fable 5.2 (~4x Sonnet
  per token, ~$0,20 per nieuw asset). Rendertijd nu ~1,3-1,4x classic.
- Joran: "keep both styles and see which one performs better" → A/B-test van de
  stijl (`b2a/abtest.py`): elke Short krijgt remaster of classic (`art_style` in
  meta.json), feedback-loop groepeert per stijl, dashboard-blok "A/B test: art
  style" met stand `auto` (50/50, daarna winnaar vaker) / `ab` / één stijl.
  Zie [stijl-remaster.md](stijl-remaster.md). A/B voor de stream clipper loopt apart.
- Joran: "we should use better models" / "v4" voor de stemmen. Gecontroleerd: de
  pipeline draait al sinds 26-11 op **Eleven v4** (`eleven_v4`, nieuwste model); de
  echte Shorts op de server melden `elevenlabs:eleven_v4`, dus v4 met
  `/with-timestamps` werkt en er is niet teruggevallen. Nieuw: het stemmodel is
  kiesbaar in het dashboard ("Models per step (Claude and voice)", v4 / v3 /
  Multilingual v2 / Flash v2.5), `meta.json` bewaart `voice_credits` per Short,
  het dashboard toont credits gebruikt/over deze maand en hoeveel Shorts er nog
  passen (`/api/voice/usage`). v4 kost 1 credit per teken (getest: 73 tekens = 73
  credits), Flash 0,5. `PRICE_TTS_PER_1K_CHARS` standaard 0.068 (Creator $8,25/mnd
  jaarlijks voor 121k credits); Joran heeft Creator 3 maanden gratis, dus zolang
  kost de stem binnen 121k credits/maand niets extra. Scriptschrijver mag nu
  `[jumping in]` gebruiken als iemand de ander onderbreekt. PR 16 (gelijk volume,
  geen schreeuwtags) blijft staan. Voor/na-fragment in ElevenLabs (flow) gemaakt.

## 29-11-2026: verhaal-Shorts (story mode)

- Joran deelde een referentievideo (3D-animatie die in ~40 s een heel verhaal
  vertelt, ~30 shots, cliffhanger naar deel 2) met de vraag "kunnen wij dat ook?".
  Geanalyseerd: zie [verhaal-shorts.md](verhaal-shorts.md).
- Gebouwd: **meerdere shots per zin** (`"shots"` per scène, knip op een woord,
  max 5 per zin). Stem blijft per zin, alleen het beeld knipt vaker; whoosh alleen
  bij een nieuwe zin. `meta.json` krijgt `shot_times` en `shot_count`;
  `scene_times` blijft per zin voor de feedback-loop. Tests in
  `tests/test_story_shots.py`.
- Proof of concept "The Yellow House" (Enchiridion), 15 zinnen, 29 shots, ~50 s,
  4 met de hand ontworpen assets (`examples/story-yellow-house/`). Gerenderd in
  de sandbox (4 cores, gratis Piper-stem): classic ~8 min, remaster ~9,5 min
  voor ~50 s. Video: projectmap `shorts/yellow-house-story-poc-v1.mp4`.
- Nog niet gebouwd (voorstel): verhaal-schrijver en regie met shots, kit-uitbreidingen
  (rijdende voertuigen, props vasthouden, borden met tekst, emotie-effecten,
  whip-pans), series met deel 1/2, A/B verhaal vs. idee. Wacht op Joran.
- Joran: "Ja" → PR #22 gemerged (squash `22b7c64`). Daarna de **verhaal-schrijver**
  gebouwd: format `story_arc` (verhaalregels voor de schrijver, plot-check voor de
  testkijker, 1-3 shots per zin + verhaalbijbel in de regie-stap, deel 1/2 met
  cliffhanger en `continues`), keuze "Story" bij een eigen onderwerp in het
  dashboard/API/CLI, en twee verhaal-afleveringen in het Courage-plan (`n3-10`,
  `n3-11`). Nog niet getest tegen de echte Claude API. Zie
  [verhaal-shorts.md](verhaal-shorts.md).
- Joran: "ja" → PR #23 (verhaal-schrijver) gemerged. Daarnaast een renderfout
  gemeld: "Blender failed on scene_09.mp4" (Short `enc1-01` van 29-11 00:32,
  daarna opnieuw gemaakt). Oorzaak: props met een hoogte in `pos` op
  `hill_sunrise`; zie [problemen-oplossen.md](problemen-oplossen.md). Gefixt in
  `b2a/world.py` met regressietest.
- Joran: "ook op clipper studio moet dat te zien zijn" → verhaal-Shorts ook in
  de Clipper Studio (stream-clipper, Book Shorts): Story kiezen bij eigen
  onderwerp, `[Story]`-afleveringen, deel 2 wacht op deel 1, "Story · part 1 of 2"
  op de kaart. De book-app zet `part`/`parts` in `meta.json`.

## 30-11-2026: lange video's in delen

- Onderzoek naar lange psychologie/filosofie-kanalen (Pursuit of Wonder, Jung
  Thoughts, Academy of Ideas) en wat kijkers vasthoudt; zie [long-form.md](long-form.md).
- Nieuw: `/longs`, outline -> delen -> eindvideo in 16:9, elke stap eerst door
  een editor-model (Fable 5.2) en dan door Joran goedgekeurd; redo per deel.

## 30-11-2026: gedetailleerde 3D-props via fal.ai

- Joran: decor en wereld veel gedetailleerder, via beeld → 3D met fal.ai →
  Blender; "gebruik een beter beeldmodel". Getest: nano-banana-pro (gekozen,
  schoonste silhouet), nano-banana-2.1, gpt-image-2 (faalde bij provider);
  3D: Tripo P2 (gekozen) tegen Hunyuan 3.6.
- Nieuw `b2a/meshgen.py`, modellen in de asset-bibliotheek (eenmalig gemaakt,
  hergebruikt), ingebouwde meubels upgradebaar, sets mogen bibliotheek-props
  plaatsen. Zie [asset-library.md](asset-library.md). Nodig: `FAL_KEY` in Dokploy.

## 30-11-2026: Remotion-overlay als A/B-test

- Joran: "zijn animaties met Remotion en Three.js beter dan Blender?" Antwoord:
  niet voor de 3D (onze belichting, hoekige look en CRT vragen echte rendering),
  wel voor tekst en layout. Joran: "sure" op een hybride proef.
- Nieuw: `b2a/overlay.py` + `remotion/` (React-compositie `Short`). FFmpeg maakt
  de montage zonder captions, Remotion tekent captions woord voor woord, een
  hook-kaart, sprekerlabels, een voortgangsbalk en "PART 1/2" erover. Valt terug
  op de FFmpeg-captions als Remotion faalt.
- Standaard **uit** (`OVERLAY_MODE=ffmpeg`); in het dashboard aan te zetten als
  `remotion` of `ab` (50/50). `meta.json` krijgt `overlay`, `learn.py` groepeert erop.
- Dockerfile: Node 22, Chrome-bibliotheken, `npm ci` + `npx remotion browser ensure`.
  Zie [remotion-overlay.md](remotion-overlay.md).

- Eerste deploy van de overlay (30-11, 15:19): het image bouwde goed (Node,
  Chrome-bibliotheken en Remotion-browser erin), maar de nieuwe container werd
  na 3 mislukte healthchecks in ~95 s gestopt, terwijl de server nog bezig was
  (preview-renders + image export). De oude versie bleef draaien. Fix: de
  healthcheck krijgt `--start-period=180s --retries=5`.

## 30-11-2026: afgebroken Claude-antwoord kost niet meer de hele Short

- De Short "The Polite Yes That Secretly Makes You Resentful" faalde met
  "Claude's answer was cut off (max_tokens)": de scriptstap (Opus 5.5, effort
  high, adaptief denken) liep tegen de grens van 16.000 tokens aan voordat de
  JSON af was. `b2a/llm.py` vraagt nu bij een afgebroken antwoord opnieuw met
  het dubbele budget (16k → 32k → 64k, `MAX_TOKENS_CAP`) en faalt pas daarna.
  Geldt voor elke stap (script, check, staging, assets, long form).

## 30-11-2026: Long-form volledig beheerd (eigen kanaal, A/B, leren)

- Joran: lange video's komen op een apart YouTube-account en moeten net als de
  Shorts zelf A/B-testen en van de cijfers leren.
- Nieuw `b2a/longlearn.py` + endpoints `/api/longs/{id}/package`, `/feedback`,
  `/sent` en `/api/longs-learnings`. Outline vraagt `thumbnail_options` en `tags`.
  Dalingen in de retentiecurve worden herleid naar deel en zin; long-form playbook
  gaat mee in outline- en deelprompts. Zie [long-form.md](long-form.md).
- Uploaden, titel/thumbnail-rotatie en cijfers ophalen zit in stream-clipper (pagina Long videos).


## 30-11-2026 (avond): lange video's automatisch, op het boekenkanaal

- Joran: lange video's automatisch maken en op het YouTube-kanaal van de boeken
  zetten (alleen YouTube, niet als Short). Nieuw `POST /api/longs-auto`
  (`longlearn.auto_next`): start de volgende video als er niets in de maak is,
  kiest zelf het onderwerp (eerste: "Why you can't stop caring what people think").
  Zie [long-form.md](long-form.md).
## 30-11-2026: derde beeldstijl `flat2d` (platte 2D-cartoon op 3D-sets)

- Aanleiding: Joran deelde de prompt van de "narrated cartoon story"-kanalen (platte
  2D-figuren op 3D-achtergronden, gemaakt met dure AI-video per shot). Wij bouwen de
  look in Blender met onze eigen personages: `ART_STYLE=flat2d`.
- Personages: één vlakke kleur per onderdeel, ronde vormen, stip-ogen, dikke zwarte
  Freestyle-lijnen (alleen om personages). Sets: zelfde detail, glad, warmer daglicht,
  scherptediepte. Geen CRT, wel warmere kleuren en een zacht vignet.
- A/B-test nu met drie stijlen (`AB_STYLES`, standaard alle drie); de stijlen wisselen
  elkaar af, de langst niet gebruikte eerst, zodat flat2d niet alle Shorts krijgt tot hij
  bijgetrokken is. Dashboard: "only flat 2D cartoon".
- Test: The Yellow House (zelfde script als de remaster-PoC), ~16,5 min render op 4
  cores (~1,7x remaster). Bestanden in `/mnt/project-files/assets/flat2d-stijl/`.
- Details: [stijl-flat2d.md](stijl-flat2d.md).

## 30-11-2026: rijkere decors, concept-afbeeldingen en minder herhaling

- Joran vond de achtergronden te simpel en zag te vaak dezelfde modellen. Nu: concept
  eerst (beeldmodel via `CONCEPT_PROVIDER`, OpenAI of Gemini, uit zonder sleutel), dan
  bouwt Claude dat na als set; sets mogen veel groter; 10 nieuwe kit-props; huizen, bomen,
  props en grijze figuranten zijn per exemplaar anders; drukgebruikte sets krijgen een
  hint om een andere plek te kiezen. Gedeelde meshes maken het bouwen van een scène ~20x
  sneller. Details in [stijl-flat2d.md](stijl-flat2d.md).

## 30-11-2026: flat2d met 2D-sprites en geschilderde achtergronden (fal.ai)

- Joran: "use fal.ai", "also use 2d sprites now", achtergronden nog te vlak. fal.ai is
  daarmee weer in gebruik (alleen met `FAL_KEY`).
- Nieuw `b2a/sprites.py`: per personage één sheet met 8 poses, per prop (type + kleur)
  één tekening, per set één geschilderde achtergrond; uitgeknipt en hergebruikt.
  world.py tekent personages als 2D-kaartjes die naar de camera kijken, met de pose die
  bij de actie past, en zet het schilderij achter de acteurs in plaats van het 3D-decor.
- Pillow toegevoegd aan requirements. 5 nieuwe tests (`tests/test_sprites.py`).
- Details: [stijl-flat2d.md](stijl-flat2d.md#2d-sprites-en-geschilderde-achtergronden-met-falai-30-11-2026-derde-ronde).
