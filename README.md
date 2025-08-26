# UniHub Student Grouping Demo (Flask + MongoDB)

This is a minimal demo that:
1) Ingests your Excel files into MongoDB using header-meaning mapping.
2) Splits `Mentors.Area of interests *` by comma into an array field `interests`.
3) Groups **students** into teams following the rules in your slide, with weighted preferences.
4) Provides a simple UI to choose track, group size, and run/clear assignments.

## Quickstart

1. **Install deps**
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

2. **Configure environment**
Copy `.env.sample` to `.env` and set your MongoDB URI and DB name.
```bash
cp .env.sample .env
# edit .env
```

3. **Load your Excel**
Place your Excel(s) in the project folder and run:
```bash
python ingest_p11_excel_v3.py --excel "P11 Test User Data.xlsx绝对路径"

或者 python ingest_p11_excel_v3.py --file "P11 Test User Data.xlsx绝对路径"
```
- The loader maps headers by meaning (case/space-insensitive) to canonical fields:
  - `name`, `email`, `country`, `region`, `track`, `year_level`, `timezone`, `interests`
- It tries to infer fields from synonyms, e.g., "Area of interests *" -> `interests` (split by comma),
  "State/Region" -> `region`, "Track" -> `track`, "Year" -> `year_level`, etc.

4. **Run the app**
```bash
FLASK_ENV=development flask --app app.py run
```
Open http://127.0.0.1:5000

## Matching logic (weights)
- **Tracks**: AUS-NSW, AUS-QLD, AUS-VIC, AUS-WA, BRA. Students whose region matches
  a track are only grouped within that track. Others go to **GLOBAL**.
- **Mandatory**: share at least **one** common interest.
- **Preferred (within a track)**:
  - same year level: +3
  - year diff = 1: +2
- **Preferred (global)**:
  - same country: +2 (fallback)
  - near timezone (<= 2 hours): +1
  - same year level: +3 (or +2 if diff = 1)

We do a greedy team build: for each unassigned student, start a new group then add
the next best-scoring compatible peers until min/max size is reached.

> This is a demo heuristic—easy to adjust in `matching.py`.

## API
- `GET /api/tracks` -> known tracks + GLOBAL counts.
- `POST /api/assign` body: `{ "track": "AUS-NSW" | "GLOBAL", "min_size": 3, "max_size": 5 }`
- `POST /api/clear` -> no-op placeholder (UI convenience).

## Notes
- The demo **groups students only**. Mentors are ingested and kept for future use.
- Interests should be stored as an array (`["AI", "Web", ...]`). The loader handles commas and semicolons.

