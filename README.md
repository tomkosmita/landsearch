# LandSearch — Domy do remontu Wrocław

Automatyczny scraper domów wolnostojących do remontu, z podłączoną wodą, prądem i kanalizacją, do 1,5 mln zł, z OLX.pl i Otodom.pl. Sprawdza co 6 godzin nowe ogłoszenia w okolicach zachodniej części Wrocławia i wysyła powiadomienia na kanał Telegram. Wysyła tylko nowe ogłoszenia lub te ze zmienioną ceną/powierzchnią.

## Filtry

Kryteria zmienia się w `scraper/config.py`: minimalna podstawa domu (50 m²), maksymalna cena (1,5 mln zł), wymóg remontu i podłączonych mediów, opcjonalna minimalna powierzchnia całkowita, minimalna działka (800 m²), wymóg kanalizacji, włączenie licytacji i przetargów (`SEARCH_AUCTIONS`, domyślnie wyłączone).

**Działki** (`SEARCH_PLOTS`, domyślnie wyłączone): budowlane od 800 m², z kanalizacją według ogłoszenia; OLX do 500 000 zł od osób prywatnych, Otodom do 600 000 zł

**Obszar domów**: zachodni i północny Wrocław według map kodów pocztowych, plus Psary, Szymanów i Krzyżanowice (`scraper/area.py`)

**OLX**: wolnostojące

**Otodom**: wolnostojące

Podstawa pochodzi z opisu („powierzchnia zabudowy”) albo jest szacowana z powierzchni i liczby kondygnacji. Ogłoszenia bez tych danych też są wysyłane.

## Konfiguracja (jednorazowo)

### 1. Uprawnienia GitHub Actions

Settings → Actions → General → Workflow permissions → **Read and write permissions** → Save.

### 2. GitHub Secrets

Settings → Secrets and variables → Actions → New repository secret:

| Nazwa | Wartość |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Token bota z BotFather |
| `TELEGRAM_CHAT_ID` | ID kanału (np. `-1004333744933`) |

Aby pobrać Chat ID kanału:
1. Dodaj bota jako administratora kanału
2. Wyślij dowolną wiadomość na kanał
3. Otwórz: `https://api.telegram.org/bot<TOKEN>/getUpdates`
4. Znajdź pole `"chat":{"id": ...}` — skopiuj wartość

### 3. Test manualny

Actions → **House Scraper** → Run workflow (z zaznaczonym `dry_run` nic nie wysyła i nie zapisuje)

## Jak to działa

1. Co 6 godzin GitHub Actions uruchamia scraper
2. Pobiera listę ogłoszeń z OLX i Otodom
3. Porównuje z `data/seen_ids.json` (przechowuje ID + cena + powierzchnia)
4. Dla nowych ogłoszeń: pobiera stronę szczegółową, sprawdza media, wysyła na Telegram
5. Dla zmienionych ogłoszeń (cena / powierzchnia): wysyła alert ze starą i nową wartością
6. Raz dziennie o 18:00 (czas warszawski) wysyła jedno podsumowanie skanów
7. Zapisuje `seen_ids.json` z powrotem do repo (commit `[skip ci]`)

## Dodanie kolejnego źródła

1. Utwórz `scraper/sources/gratka.py` implementujące `BaseSource`
2. W `scraper/config.py` dodaj `GratkaSource()` do `build_sources()`

## Struktura

```
scraper/
  main.py          # Orkiestrator
  models.py        # Listing dataclass
  seen.py          # Śledzenie widzianych ogłoszeń (ID + snapshot ceny/powierzchni)
  notify.py        # Telegram (HTML, obsługa 429, format zmian)
  sources/
    base.py        # Abstrakcja źródła
    olx.py         # OLX scraper (curl_cffi Chrome impersonation)
    otodom.py      # Otodom scraper (__NEXT_DATA__ JSON)
data/
  seen_ids.json    # Auto-aktualizowany po każdym uruchomieniu
.github/workflows/
  scrape.yml       # Cron co 6h
```
