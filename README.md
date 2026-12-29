# LLM-tracker
https://johanmagnus.github.io/LLM-scraper/
En tabell över de stora LLM-modellerna hos OpenRouter med leverantör, betyg från LMArena, tier, pris och släppdatum.

## Urval

Skraparen tar bara med modeller som uppfyller reglerna i `config/sources.yaml`:

| Regel | Standard |
| --- | --- |
| `providers` | OpenAI, Anthropic, Google, xAI, Meta, Mistral, DeepSeek, Qwen, Moonshot, Z.ai |
| `text_only` | Bara modeller som svarar med text, inga bild- eller ljudgeneratorer |
| `max_age_days` | Släppta de senaste 180 dagarna |

Varianter (`:free`, `:batch`, `:tee`) och alias (`~…-latest`) tas alltid bort. Nya modeller från leverantörerna i listan kommer med automatiskt vid nästa körning; ett nytt labb läggs till med en rad under `providers`.

Ingen server behövs: GitHub Actions kör skraparen var sjätte timme, sparar resultatet som JSON och publicerar en statisk sajt på GitHub Pages.

## Tabellen

| Kolumn | Innehåll |
| --- | --- |
| Modell | Namn, länkat till modellens sida hos OpenRouter |
| Leverantör | T.ex. Anthropic, OpenAI, Google |
| Betyg | Elo från LMArena (se nedan) |
| Tier | Räknas ut från blandat pris (se nedan) |
| Pris in / ut per M | USD per miljon tokens |
| Släppt | Släppdatum enligt OpenRouter |

Tabellen går att söka i och sortera på varje kolumn, och sorteras på Släppt som standard. Tier och Pris sorteras efter blandat pris.

**Betyg** är Elo-poängen i LMArenas textrankning (kategori overall), där människor röstar blint mellan två modellers svar. Den hämtas från LMArenas officiella dataset på Hugging Face (`lmarena-ai/leaderboard-dataset`) utan API-nyckel. Modellerna matchas på normaliserat namn; har en modell flera varianter där (t.ex. "(High)" och "(Max)") visas det bästa betyget. Nya modeller, Pro-varianter och modeller som inte finns hos LMArena saknar betyg. Skiljer sig namnen åt kan de kopplas ihop under `lmarena.aliases` i `config/sources.yaml`. Misslyckas hämtningen behålls föregående betyg.

100 poäng högre betyg betyder vinst i ungefär 64 % av jämförelserna.

**Tier** bygger på blandat pris = (3 × inpris + utpris) / 4 per miljon tokens:

| Tier | Blandat pris |
| --- | --- |
| Gratis | $0 |
| Budget | under $1 |
| Mellan | $1–5 |
| Premium | över $5 |

Gränserna ligger i `web/src/tier.ts`. Modeller med rörligt pris (t.ex. routrar) saknar tier.

## Notis om nya modeller

När en ny modell dyker upp skapar `scrape.yml` ett GitHub-ärende som tilldelas repots ägare, och GitHub mejlar om det. Skraparen kör var sjätte timme, så notisen kan dröja ungefär så länge.

- Kräver att **Issues** är påslaget under **Settings → General** och att mejl är påslaget i GitHubs notisinställningar.
- Testa: kör **Skrapa och publicera** under **Actions** med **Skicka en testnotis** ikryssat.
- Sedda modeller sparas i `seen.json` på grenen `data`. Första körningen fyller bara listan.
- Modeller äldre än `notify.max_age_days` (7 dagar) ger ingen notis.

## Köra lokalt

Kräver Python 3.12+ och Node 20+.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"

# Skrapa: skriver models.json, meta.json och seen.json till data/
.\.venv\Scripts\python -m scraper

# Sidan på http://localhost:5173
cd web
npm install
npm run dev
```

Flaggor till skraparen:

| Flagga | Betydelse |
| --- | --- |
| `--dry-run` | Hämtar men sparar inget |
| `--notify-file` | Skriver en notis till filen om det finns nya modeller |
| `--data-dir`, `--config-dir` | Andra mappar än `data/` och `config/` |

Misslyckas hämtningen behålls föregående `models.json` och felet sparas i `meta.json`.

Tester och lint:

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check scraper tests
cd web; npm run lint; npm run build
```

## Publicera på GitHub

1. Skapa ett repo på GitHub och pusha `main`. Ett publikt repo ger gratis Pages; privata repon kräver betald plan.
2. Under **Settings → Pages**, välj **Source: GitHub Actions**.
3. Kör arbetsflödet **Skrapa och publicera** manuellt en första gång under **Actions**.

Arbetsflödet `scrape.yml` sparar skrapad data på grenen `data` (skapas automatiskt) så att `main` bara innehåller kod. Commits där görs av `github-actions[bot]`. `ci.yml` kör tester, lint och build på push och pull requests.

## Struktur

```
scraper/            Python-skraparen
  sources/          openrouter.py (modeller, priser), lmarena.py (betyg)
  notify.py         notis om nya modeller
  store.py          läsa och skriva JSON
  main.py           hämta och spara
config/             sources.yaml (urval och betygskälla)
tests/              pytest, inga nätverksanrop
web/                sidan (Vite, React, TypeScript)
data/               genererad JSON (ignoreras på main, lagras på grenen data)
```
