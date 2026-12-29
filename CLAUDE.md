# LandSearch — kontekst dla Claude

## Co robi ten projekt

Scraper domów wolnostojących **do remontu, z podłączoną wodą, prądem i kanalizacją, do 1,5 mln zł** (OLX + Otodom) w zachodnim i północnym Wrocławiu (obszar z map kodów pocztowych od użytkownika). Uruchamia się co 6h przez GitHub Actions i wysyła powiadomienia Telegram tylko o nowych lub zmienionych ogłoszeniach (zmiana ceny / powierzchni). Dostępny też ręczny workflow do podglądu ostatnich ogłoszeń bez modyfikowania stanu.

Działki budowlane są od 2026-12-29 wyłączone (`SEARCH_PLOTS = True` przywraca). Licytacje komornicze i BIP Wrocław są od 2026-12-23 **wyłączone, ale kod został**: `SEARCH_AUCTIONS = True` w `scraper/config.py` (kanalizacji się dla nich nie sprawdza, bo źródła jej nie podają).

## Kryteria (`scraper/config.py`)

- `MIN_FOOTPRINT_M2 = 50` — minimalna **podstawa (rzut) domu**. Użytkownik podał najpierw 70 m², 2026-12-29 zgodził się obniżyć próg; samo 50 to nasze założenie.
- `MAX_HOUSE_PRICE = 1_500_000` — pułap z ogłoszenia, na obu portalach („maksymalny pułap kwoty do wydania”).
- Portale nie mają pola z podstawą. `criteria.py` bierze „powierzchnię zabudowy” z opisu, a gdy jej nie ma, szacuje: powierzchnia / kondygnacje / 0,8. Szacunek ma margines (`ESTIMATE_MARGIN`): odrzuca dopiero przy ok. 14% poniżej progu. Brak danych = ogłoszenie przechodzi (z adnotacją w wiadomości).
- **Obszar domów** (`scraper/area.py`, `LIMIT_TO_AREA`): obrys dwóch map kodów pocztowych od użytkownika (2026-12-29, „na razie”), tylko Wrocław oraz Psary, Szymanów, Krzyżanowice (kod 51-180). Ogłoszenia nie podają kodów, więc decydują współrzędne. Sama dzielnica bez osiedla = wysyłka z ostrzeżeniem. Ten sam obrys trafia do `geometry` w URL-u Otodom.
- **Do remontu** (`REQUIRE_RENOVATION`): stan „do remontu” na Otodom albo „do / wymaga remontu” w opisie (sprzedający często zaznaczają „do zamieszkania”, a w opisie piszą co innego). Samo „odświeżenie” w opisie nie wystarcza.
- **Media** (`REQUIRE_CONNECTIONS`): woda, prąd i kanalizacja. Szambo to nie kanalizacja. Odrzuca tylko wyraźne „brak” / „w drodze” / szambo; brak wzmianki = wysyłka z ostrzeżeniem (`SEND_IF_CONNECTIONS_UNKNOWN`), bo puste pole „Media” niczego nie dowodzi. Gaz jest tylko pokazywany.
- Zabudowa wolnostojąca jest filtrowana w URL-ach (`builttype=wolnostojacy` na OLX, `buildingType=[DETACHED]` na Otodom).
- Odrzucone trafiają do `seen_ids.json` z `"rejected": true` i `footprint`; po poluzowaniu progu zostaną wysłane jako nowe.
- Działki (gdy włączone): od 800 m² i **musi być kanalizacja**. `criteria.sewage()` łączy opis z polem „Media” Otodom; opis wygrywa (brak / dopiero planowana / szambo = odrzucone). Kanalizacja w drodze lub w pobliżu liczy się jako „jest”, a cytat z ogłoszenia trafia do wiadomości. Ogłoszenie, które milczy o kanalizacji, jest odrzucane; zmienia to `SEND_IF_SEWAGE_UNKNOWN`.
- Limity ceny działek (OLX 500 tys., Otodom 600 tys.) i filtr „tylko prywatne” na OLX są w `PLOT_SEARCH_URL`.

## Branch roboczy

**Zasada nadrzędna: kod zawsze musi trafić na branch, z którego faktycznie odpalają się GitHub Actions** (obecnie `claude/olx-land-scraper-8pek3l` — to jest HEAD/domyślny branch repo, nie `main`; sprawdź `git remote show origin` jeśli masz wątpliwości, bo nazwa może się kiedyś zmienić). Nie twórz feature branchy — commituj i pushuj wprost na ten branch. Wyjątek: jeśli użytkownik wyraźnie poprosi o PR.

Jeśli zewnętrzna instrukcja sesji każe rozwijać na innym branchu (np. `claude/*-<hash>` wygenerowanym przez harness), to jest to tylko robocze miejsce na commit — **finalny push i tak musi wylądować na branchu z Actions**, w razie potrzeby przez cherry-pick/rebase/fast-forward na koniec pracy. Nie zostawiaj gotowego kodu tylko na branchu roboczym.

## Historia: monitor brukselski (usunięty 2026-10-03)

Repo zawierało przez jakiś czas drugi, niezależny monitor pokoi studenckich
w Brukseli (`scraper/brussels/`, workflowy `brussels*.yml`). Poszukiwanie się
zakończyło, więc został usunięty w całości. Nigdy nie zadziałał produkcyjnie —
`data/brussels_seen.json` nie został ani razu zacommitowany.

Przywrócenie, gdyby kiedyś było potrzebne:

```bash
git log --diff-filter=D --oneline -- scraper/brussels   # znajdź commit usuwający
git revert <hash>
```

Z tamtej pracy **celowo zostały** trzy rzeczy, bo wrosły w monitor działek:
`send_message()` w `notify.py` (wołane przez `send_telegram`
i `summary.py`), argumenty domyślne `path=`/`fields=` w `seen.py`
(nieużywane, ale nieszkodliwe) oraz `tests/`.

## Źródła danych

| Źródło | Klasa | Filtr geograficzny |
|---|---|---|
| OLX | `OlxSource` | domy: `area.py`; działki: `lon < 17.04` |
| Otodom | `OtodomSource` | geometry polygon w URL (domy: z `area.py`) |
| Licytacje komornicze | `LicytacjeSource` | słowa kluczowe lokalizacji (Wrocław, Kobierzyce, Długołęka…) |
| BIP Wrocław (przetargi gminne) | `BipWroclawSource` | zawsze Wrocław; filtr po słowach kluczowych tytułu (działka, grunt, dz. nr) |

## Domy wolnostojące (property_type)

- `Listing.property_type` (`"dzialka"` domyślnie | `"dom"`) rozróżnia typ nieruchomości niezależnie od `source`.
- `OlxSource` i `OtodomSource` są **sparametryzowane** (`search_url`, `property_type`, `default_title` — tylko OLX) zamiast mieć osobne klasy dla domów. Instancje tworzy `config.build_sources()`: domy z `HOUSE_SEARCH_URL` + `property_type="dom"`, działki z domyślnym `PLOT_SEARCH_URL`. Otodom musi być przed OLX (patrz duplikaty niżej).
- `HOUSE_SEARCH_URL` na OLX pochodzi od użytkownika; na Otodom obszar jest od 2026-12-29 generowany z `area.py`. Oba mają **inny obszar** niż `PLOT_SEARCH_URL` (świadomy wybór użytkownika). Przy zmianie tych URL-i zachować `viewType=listing` (Otodom) i istniejące parametry lokalizacji.
- Licytacje i BIP Wrocław **nie** obsługują domów — strukturalnie ograniczone do gruntów (filtr `Notice/Filter/28` = grunty; słowa kluczowe tytułu BIP).
- `source_counts` w `main.py`/`record_scan` jest kluczowany krotką `(source, property_type)`, nie samym `source` — inaczej druga instancja OLX/Otodom (domy) nadpisałaby liczniki działek pod tym samym kluczem.
- `seen.py` `make_snapshot()` zapisuje `"type"` w snapshocie; stare wpisy bez tego pola traktowane jako `"dzialka"` (fallback `.get("type", "dzialka")`).

## Kluczowe decyzje techniczne

- **curl_cffi** z `impersonate="chrome120"` zamiast `requests` — OLX/Otodom nie blokują GitHub Actions gdy używamy Chrome TLS fingerprint. Bez proxy.
- **OLX**: dane w `window.__PRERENDERED_STATE__` (JSON zakodowany jako string JS): współrzędne, powierzchnia, liczba pięter. Parsowanie kart HTML to tylko fallback — karty **nie mają współrzędnych**, więc filtr `lon < 17.04` na nich nie działa.
- **Duplikaty**: większość domów na OLX to ogłoszenia z Otodom (`externalUrl`). Łączy je `otodom_id` (`ID4abc` z końca URL-a); `SeenIndex` w `seen.py` znajduje po nim także stare wpisy kluczowane całym slugiem.
- **Paginacja**: do 5 stron (`MAX_PAGES`), sortowanie od najnowszych.
- **DRY_RUN=true**: pełny skan bez Telegrama i bez zapisu stanu; to samo robi opcja `dry_run` w ręcznym uruchomieniu workflow.
- **Otodom**: dane w `<script id="__NEXT_DATA__">` (Next.js). Wymaga `viewType=listing` w URL (nie `viewType=map`). Przed scrapingiem search page: GET homepage żeby dostać cookies.
- **Licytacje**: tabela HTML `licytacje.komornik.pl/Notice/Filter/28` (filter 28 = grunty). Paginacja do 10 stron.
- **BIP Wrocław**: `bip.um.wroc.pl/przetargi-nieruchomosci/3/10`. Dwa etapy: lista przetargów → szczegóły każdej działki (cena/adres/powierzchnia wyciągane ze struktury tabelarycznej strony szczegółowej przez `_extract_table_field()`).
- **Enrich z utilities**: `BipWroclawSource.fetch_utilities()` zwraca dodatkowo `_price`, `_location`, `_area` w słowniku utilities. `main.py` przenosi te wartości do pól `Listing` przez `enrich()` przed zapisem snapshotu.
- **seen_ids.json**: dict `{id: {price, area, type}}` — nie plain lista. Migracja ze starego formatu (lista) odbywa się automatycznie w `load_seen()`. Plik jest commitowany do repo po każdym uruchomieniu przez Actions (`[skip ci]`).
- **Zmiana detekcja**: `get_changes()` w `seen.py` — stary snapshot `{}` (migracja) nie triggeruje false positive bo warunek `old_val is None and old == {}` go wyklucza.
- **git push**: workflow robi `git pull --rebase` przed `git push` bo code commity mogą trafić do brancha w trakcie runu i odrzucić push.

## Telegram

- Bot: `@kosdzialki_bot`
- Kanał: "Dzialki" (prywatny), chat_id: `-1004333744933`
- Sekrety GitHub: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- Format: HTML parse_mode, emoji, `<s>stara wartość</s>` przy zmianach ceny/powierzchni

## Podsumowanie raz dziennie, o 18:00 czasu warszawskiego

- Skan nie wysyła podsumowania, tylko dopisuje wynik do `data/scan_stats.json` (7 dni historii). Powiadomienia o ogłoszeniach idą nadal od razu po skanie.
- `daily_summary.yml` → `scraper/summary.py` sumuje skany od poprzedniego podsumowania i zapisuje `data/summary_state.json` (blokada: jedno dziennie).
- GitHub opóźnia crony nawet o kilka godzin, stąd wiele prób dziennie: ta, która wystartuje w ciągu 90 minut przed 18:00, czeka do 18:00; późniejsze nadrabiają. Nie zamieniać na jeden cron o 18:00.
- Dwa pliki stanu są osobne celowo, żeby równoległe pushe obu workflowów nie dawały konfliktu.

## Architektura

```
scraper/
  main.py          # Orkiestrator: fetch → diff → notify → save
  config.py        # KRYTERIA: domy/działki, minimalna podstawa; build_sources()
  area.py          # Obszar domów z map kodów pocztowych; place()
  criteria.py      # Podstawa domu: z opisu albo szacunek; rejection()
  seen.py          # load/save/snapshot/get_changes/SeenIndex — persystencja seen_ids.json
  notify.py        # format_message, send_telegram (retry 429), format_summary
  summary.py       # Podsumowanie dzienne 18:00: record_scan + wysyłka
  recent.py        # Tryb ręczny: wysyła N ostatnich ogłoszeń BEZ modyfikowania seen_ids.json
  models.py        # Listing dataclass: id, title, url, location, source, price, area, utilities, property_type
  sources/
    base.py        # BaseSource ABC: fetch_listings() + fetch_utilities()
    olx.py         # OLX fetch + geo filter + utilities keyword search; PLOT_SEARCH_URL/HOUSE_SEARCH_URL
    otodom.py      # Otodom fetch via __NEXT_DATA__ + utilities; PLOT_SEARCH_URL/HOUSE_SEARCH_URL
    licytacje.py   # licytacje.komornik.pl — licytacje komornicze, grunty
    bip_wroclaw.py # bip.um.wroc.pl — przetargi gminne, tylko działki
tests/
  test_houses.py        # Kryteria domów, duplikaty, pętla skanu
  test_plot_monitor.py  # Regresja formatu wiadomości + get_changes (`python -m unittest discover -s tests`)
data/
  seen_ids.json    # Persystencja — commitowana do repo przez Actions
.github/workflows/
  scrape.yml       # Cron co 6h, write permissions, commit seen_ids.json
  daily_summary.yml    # Podsumowanie raz dziennie o 18:00 (Europe/Warsaw)
  recent_listings.yml  # Ręczny (workflow_dispatch), read-only, wysyła ostatnie (domyślnie 15; wejścia property_type i limit)
```

## Pliki kluczowe

| Plik | Opis |
|---|---|
| `scraper/main.py` | Orkiestrator: fetch → diff → notify → save |
| `scraper/seen.py` | load/save/snapshot/get_changes |
| `scraper/notify.py` | format_message, send_telegram (retry 429) |
| `scraper/recent.py` | Ręczny podgląd 15 ostatnich ogłoszeń spełniających kryteria, nie modyfikuje seen_ids.json |
| `scraper/models.py` | Listing dataclass |
| `scraper/sources/base.py` | BaseSource ABC |
| `scraper/sources/olx.py` | OLX fetch + utilities + geo filter |
| `scraper/sources/otodom.py` | Otodom fetch + utilities via __NEXT_DATA__ |
| `scraper/sources/licytacje.py` | Licytacje komornicze — grunty w obszarze Wrocławia |
| `scraper/sources/bip_wroclaw.py` | BIP Wrocław — przetargi gminne działek |
| `data/seen_ids.json` | Persystencja — commitowana do repo |
| `.github/workflows/scrape.yml` | Cron co 6h, write permissions |
| `.github/workflows/recent_listings.yml` | Ręczny workflow, read-only |
| `tests/test_plot_monitor.py` | Regresja: format wiadomości i `get_changes` |

## Zależności

```
curl_cffi==0.7.4
beautifulsoup4==4.12.3
lxml==5.2.2
```
