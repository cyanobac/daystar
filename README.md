# Daystar

Daystar is a health and fitness data aggregator and visualization tool. 
It fetches sleep, session (meditation), and daily metrics from Oura. 
And fetches workouts (walks and runs), heartrate data, and metrics from Apple.


## Initial Setup

1. **Clone repo**: `git clone git@github.com:cyanobac/daystar.git`
2. **System packages**: `sudo apt install python3-dev libmariadb-dev gcc`
3. **Set envs**: Copy `.env.example` to `.env` and fill in values
4. **Install the package** (editable, from `backend/`):
   ```bash
   cd backend
   python -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev]"
   ```


## Develop Locally - Native

The Python code is the `daystar` package under `backend/`. Run all commands from
`backend/` with the venv active.

**Start Database**
```bash
docker compose up -d
```
**Fetch & assemble data from Oura**
```bash
cd backend
source .venv/bin/activate
python -m daystar.assembler.main
```
**Import assembled data into the database**
```bash
python -m daystar.importer.main
```


## Architecture Decisions

Why the codebase is structured this way.

* **Daystar Uses a Circadian Day**: [ADR-0001](docs/adr/0001-circadian-day.md).


## API Gotchas & Quirks

Critical integration behavior notes that dictate code logic.

* **Oura Cloud**: Oura has some ideosynchrocies with it's API. See [Oura API Notes](docs/api-notes/oura.md).

* **Apple HealthKit**: Placeholder. See [Apple Health Notes](docs/api-notes/apple-health.md).
