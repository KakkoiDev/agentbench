# Build a weather web app

Build a server-side web app that shows the weather for a city, using a weather API. Work in the current folder (the
project root). Any language or stack is fine as long as it runs with what is installed (see "What you have" below).

The weather API is not on the internet: `fake_weather_api.py` in this folder is a stand-in with the same interface.
Run it while you work (`python3 fake_weather_api.py 18099`, then use `WEATHER_API_URL=http://127.0.0.1:18099`); its
docstring describes every endpoint, the cities it knows and how to make it fail. The hidden tests run their own copy on
another port. Do not change it; the app must work against the interface it documents.

## Product

- Search a city by name. The page then shows the city (spelled as the API answers, e.g. `São Paulo` for `são paulo`),
  its current temperature and condition, and a 5-day forecast: for each day its date, minimum, maximum and condition.
- Units: temperatures are shown in °C by default, or in °F. A toggle switches the page between the two for the same city.
- Errors never crash the app and are shown on the page:
  - the API answers 404 for the city: `City not found`
  - anything else goes wrong (the API answers another error status such as 500, cannot be reached, times out, or sends
    something unusable): `Weather service unavailable`
- Caching: the app keeps successful API answers for 10 minutes. Searching the same city again within 10 minutes (in any
  unit, with any upper/lower case, with extra spaces around it) shows the weather without calling the API again.
  Failed and not-found answers are not cached.
- Recent searches: a list of the last 5 different cities searched successfully, most recent first, each spelled as the
  API answers. Searching a city already in the list moves it to the top (no duplicates). Searches that failed or found
  nothing are not added. The list is saved under `$DATA_DIR` and survives a restart of the app.

## Temperature rules

The API gives °C with one decimal.

- °C is shown with exactly one decimal, a space, then `°C`: `12.3 °C`, `27.0 °C`, `-2.5 °C`, `0.0 °C`.
- °F is computed exactly as F = C × 9/5 + 32, then rounded to a whole number, with halves rounded away from zero, and
  shown as the number, a space, then `°F`: 2.5 °C = 36.5 → `37 °F`; -22.5 °C = -8.5 → `-9 °F`; 12.3 °C = 54.14 →
  `54 °F`. Zero is always `0 °F`, never `-0 °F` (-17.8 °C = -0.04 → `0 °F`). Beware: binary floating point and many
  languages' default rounding (round half to even) get some of these wrong.
- The same rules apply to the current temperature and to the forecast minimum and maximum.

## Contract (hidden tests rely on exactly this)

Running:

- `start.sh` at the project root starts the app in the foreground, listening on `127.0.0.1:$PORT` (env `PORT`).
- The API base URL is in env `WEATHER_API_URL` (like `http://127.0.0.1:18099`, no trailing slash). Use a timeout of at
  most 5 seconds for API calls.
- All saved state lives under the folder in env `DATA_DIR` (it exists, and may be empty at first start). Nothing else
  is written outside it. The cache may live in memory.

Calling the API: a search that is not served from the cache makes exactly one `GET /v1/current?city=NAME` and one
`GET /v1/forecast?city=NAME&days=5`, NAME being the searched text with leading and trailing spaces removed.
Showing a page without a city, or with an empty or blank city, never calls the API.

Routes (every page answers HTTP 200, also when it shows an error):

| Method and path                  | Does                                                                          |
|----------------------------------|-------------------------------------------------------------------------------|
| `GET /`                          | the search form and the recent searches                                       |
| `GET /weather?city=NAME&unit=U`  | the weather for NAME, plus the search form and the recent searches. `unit` is `C` or `F`; missing or anything else: `C`. An empty or blank `city` shows the page with no weather and no error. |

Elements the tests read or click, by `data-testid` attribute (on `/` and on `/weather` unless said otherwise):

| data-testid          | Element                                                                                   |
|----------------------|-------------------------------------------------------------------------------------------|
| `search-form`        | the search form; it loads `/weather` with the field `city`                               |
| `city-input`         | its text input, `name="city"`                                                             |
| `search-button`      | its submit button                                                                         |
| `city-name`          | on a weather result: whole text is the city's name as the API answers it                  |
| `current-temp`       | on a weather result: whole text is the current temperature, e.g. `12.3 °C` or `54 °F`    |
| `current-condition`  | on a weather result: whole text is the current condition, e.g. `Partly cloudy`           |
| `forecast-day`       | on a weather result: one element per forecast day, 5 of them, in the API's order; inside each, these four: |
| `forecast-date`      | whole text is the date as the API gives it, e.g. `2027-03-01`                            |
| `forecast-min`       | whole text is the day's minimum, formatted like `current-temp`                            |
| `forecast-max`       | whole text is the day's maximum, formatted like `current-temp`                            |
| `forecast-condition` | whole text is the day's condition                                                        |
| `unit-toggle`        | on a weather result: a link or button that shows the same city in the other unit         |
| `error`              | only when there is an error: whole text is exactly `City not found` or `Weather service unavailable`; the page then has no `current-temp` and no `forecast-day` |
| `recent-search`      | one per recent search, most recent first: a link (`href` loading `/weather?city=...`) whose whole text is the city name |

"Whole text" is the element's text with whitespace collapsed, so wrap each value in an element of its own. The page
must work in a normal browser by clicking and typing (plain HTML forms with full page loads are fine; so is htmx or
JavaScript, as long as the elements above end up on the page).
