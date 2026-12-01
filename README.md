# Premiery gier

Prosta lista nadchodzących premier gier wideo (oraz z ostatnich dwóch tygodni), publikowana na GitHub Pages i odświeżana automatycznie co kilka dni.

- Strona: [https://woland-it.github.io/premiery-gier/](https://woland-it.github.io/premiery-gier/)
- Repozytorium: [https://github.com/Woland-IT/premiery-gier](https://github.com/Woland-IT/premiery-gier)

## Jak to działa

`index.html` wczytuje `data/games.json` i pokazuje filtr platform: Wszystkie, PC, PlayStation, Xbox i Switch. Przy każdej pozycji są data, tytuł, platformy, gatunek i link. Gry z ostatnich 14 dni są w osobnej sekcji i oznaczone jako „niedawno”. Daty podane tylko miesiącem trafiają na koniec tego miesiąca; kwartał i połowa roku — do działu „Termin niepewny”. Wpisy z samą datą roczną (np. „2027”) są pomijane jako zbyt ogólne.

Dane pochodzą z publicznych stron, bez płatnego API i bez kluczy:

- [GRYOnline.pl – daty premier](https://www.gry-online.pl/gry/daty-premier/) — bieżący i następny rok,
- [Wikipedia: List of video games released in YYYY](https://en.wikipedia.org/wiki/List_of_video_games_released_in_2026) — uzupełnienie ostatnich dwóch tygodni (oraz rezerwa, gdy GRYOnline nie odpowie).

Skrypt `scripts/update.py` zapisuje też `data/games.csv`. Używa tylko biblioteki standardowej Pythona 3.

GitHub Action (`.github/workflows/update.yml`) uruchamia się co 3 dni około 7:00 czasu warszawskiego (`0 6 */3 * *` UTC) oraz ręcznie (`workflow_dispatch`). Jeśli lista się zmieni, bot zatwierdza nowy JSON i CSV. Gdy któreś źródło nie odpowie, zostają jego poprzednie wpisy z okna dat.

Okno dat: 14 dni wstecz od dzisiaj (strefa `Europe/Warsaw`) do końca piątego kolejnego miesiąca kalendarzowego (łącznie około sześciu miesięcy).

## Aktualizacja lokalna

```bash
python3 scripts/update.py
python3 -m http.server   # potem http://localhost:8000
```

## Włączenie GitHub Pages

W ustawieniach repozytorium: **Settings → Pages → Source: Deploy from a branch**, gałąź `main`, katalog `/ (root)`.
