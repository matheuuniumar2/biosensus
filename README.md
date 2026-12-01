# BioSensus

**Crop monitoring and spraying-window analysis for soybean cultivation.**

![Status: Full-stack prototype](https://img.shields.io/badge/status-full--stack%20prototype-orange)
![Version: 4.0](https://img.shields.io/badge/version-4.0-blue)
![Stack: Flask and SQLite](https://img.shields.io/badge/stack-Flask%20%2B%20SQLite-147d64)

## BioSensus 4.0

BioSensus combines weather and plant physiology measurements in a dashboard for exploring crop conditions. Version 4.0 connects the login, dashboard, history, and settings pages to a Flask application with SQLite persistence.

| Area | Functionality |
| --- | --- |
| Login | Farm ID and password, hashed password storage, onboarding, signed sessions, and sign-out |
| Dashboard | Latest reading by field, a 24-hour series, stale-data notices, and rule-based evaluation |
| History | Stored readings, date-range queries, and CSV export |
| Settings | Persistent profile and notification preferences, configurable thresholds, and field management |
| API | Readings, fields, summary reports, alerts, spray application records, planned sensors, and a health endpoint |

The database starts with demonstration records. The prototype uses configurable thresholds and illustrative imagery. See the [known limitations](docs/known-limitations.md) for the scope of the final project.

## Run locally

From the repository root:

```shell
cd BIOSENSUS
python -m pip install -r requirements.txt
python app.py
```

Open [the local login](http://127.0.0.1:5000/). The first run creates the SQLite database and example records. See [the application guide](BIOSENSUS/README.md) for local demo access, password setup, and API details.

Run the included API and login tests from the `BIOSENSUS` directory:

```shell
python -m unittest discover -s tests -v
```

## Project structure

| Path | Contents |
| --- | --- |
| `BIOSENSUS/app.py` | Flask application, pages, login, and JSON API |
| `BIOSENSUS/database.py` | SQLite schema, persistence, and demo data |
| `BIOSENSUS/rules.py` | Reading validation and threshold-based evaluation |
| `BIOSENSUS/templates/` | Jinja templates for the four screens |
| `BIOSENSUS/static/` | JavaScript, CSS, and bundled images |
| `BIOSENSUS/tests/` | API and authentication tests |
| `docs/` | Project overview, roadmap, limitations, and version history |

## Version history

See [CHANGELOG.md](CHANGELOG.md) for what changed in each version. Browse the archived [Pulse v1.0](https://github.com/matheuuniumar2/biosensus/tree/history/pulse-v1.0), [BioSensus v2.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v2.0), and [BioSensus v3.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v3.0) branches. The [version history](docs/versions.md) describes the snapshots and original file manifest.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the review process. A project license has not been specified.
