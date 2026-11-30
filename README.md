# LLM-tracker

Bevakar nya LLM-släpp och prisändringar, visar dem i en dashboard med diagram och larmar via dashboarden och e-post.

Ingen server behövs: GitHub Actions kör skraparen var sjätte timme, sparar resultatet som JSON och publicerar en statisk sajt på GitHub Pages.

## Källor

| Källa | Vad som hämtas |
| --- | --- |
| OpenRouter (`/api/v1/models`) | Modeller, pris per miljon tokens, kontextlängd, släppdatum |
| Hugging Face (`/api/models`) | Trendande modeller med likes och nedladdningar |
| Bloggar | OpenAI, Google, Google DeepMind och Mistral via RSS, Anthropic via HTML |

xAI:s nyhetssida blockerar automatiska hämtningar (403) och är därför avstängd i `config/sources.yaml`. xAI:s modeller bevakas ändå via OpenRouter.

## Köra lokalt

Kräver Python 3.12+ och Node 20+.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"

# Skrapa: skriver JSON till data/
.\.venv\Scripts\python -m scraper --no-email

# Dashboard på http://localhost:5173
cd web
npm install
npm run dev
```

Flaggor till skraparen:

| Flagga | Betydelse |
| --- | --- |
| `--dry-run` | Sparar inget och skickar inget; skriver ut mejlet som skulle ha skickats |
| `--no-email` | Sparar data men skickar ingen e-post |
| `--only openrouter` | Kör bara en källa (`openrouter`, `huggingface` eller `blogs`); kan upprepas |
| `--data-dir`, `--config-dir` | Andra mappar än `data/` och `config/` |

Tester och lint:

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check scraper tests
cd web; npm run lint; npm run build
```

## Larm

Reglerna ligger i `config/alerts.yaml`:

| Typ | Utlöses när | Inställningar |
| --- | --- | --- |
| `new_model` | En ny modell dyker upp hos OpenRouter | `providers` (utelämna för alla) |
| `price_change` | In- eller utpris ändras | `min_percent` |
| `keyword` | Ett nytt blogginlägg eller modellnamn innehåller ett nyckelord | `keywords`, `sources: [posts, models]` |
| `hf_likes` | En nyskapad Hugging Face-modell når ett visst antal likes | `min_likes`, `max_age_days` |

Varje larm utlöses en gång och sparas i 90 dagar. Den allra första körningen fyller dashboarden utan att mejla. Misslyckas ett mejlutskick görs ett nytt försök vid nästa körning (inom 48 timmar).

## Publicera på GitHub

1. Skapa ett repo på GitHub och pusha `main`. Ett publikt repo ger gratis Pages; privata repon kräver betald plan.
2. Under **Settings → Pages**, välj **Source: GitHub Actions**.
3. Lägg in hemligheter under **Settings → Secrets and variables → Actions** för e-postlarm:

   | Secret | Exempel |
   | --- | --- |
   | `SMTP_HOST` | `smtp.gmail.com` |
   | `SMTP_PORT` | `587` (STARTTLS, standard) eller `465` (SSL) |
   | `SMTP_USER` | din adress |
   | `SMTP_PASSWORD` | app-lösenord, inte ditt vanliga lösenord |
   | `ALERT_EMAIL_TO` | en eller flera mottagare, kommaseparerade |
   | `ALERT_EMAIL_FROM` | valfri; standard är `SMTP_USER` |

   Utan `SMTP_HOST` och `ALERT_EMAIL_TO` visas larmen bara i dashboarden.
4. Kör arbetsflödet **Skrapa och publicera** manuellt en första gång under **Actions**.

Arbetsflödet `scrape.yml` sparar skrapad data på grenen `data` (skapas automatiskt) så att `main` bara innehåller kod. Commits där görs av `github-actions[bot]`. `ci.yml` kör tester, lint och build på push och pull requests.

## Lägga till en källa

- **Blogg med RSS:** lägg till en post under `blogs.feeds` i `config/sources.yaml` med `type: rss`.
- **Blogg utan RSS:** använd `type: html` och ett `link_pattern` (reguljärt uttryck som matchar artikellänkarnas sökväg). Rubriken tas från en rubriktagg i länken och datumet från en `<time>`-tagg.
- **Ny typ av källa:** lägg en modul i `scraper/sources/` med en `fetch(client, config, now)`, anropa den i `scraper/main.py` och lägg till en JSON-fil som dashboarden läser i `web/src/api.ts`.

En blogg som läggs till i efterhand larmar inte för sina befintliga inlägg, bara för nya.

## Struktur

```
scraper/            Python-skraparen
  sources/          en modul per källa
  store.py          JSON-lagring och jämförelse mot föregående körning
  alerts.py         larmregler
  notify.py         e-post via SMTP
  main.py           kör allt: skrapa, jämför, larma, spara
config/             sources.yaml och alerts.yaml
tests/              pytest, inga nätverksanrop
web/                dashboard (Vite, React, TypeScript, Recharts)
data/               genererad JSON (ignoreras på main, lagras på grenen data)
```
