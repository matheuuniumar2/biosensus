# BioSensus

**Crop monitoring and spraying-window analysis for soybean cultivation.**

![Status: Full-stack prototype](https://img.shields.io/badge/status-full--stack%20prototype-orange)
![Version: 4.0](https://img.shields.io/badge/version-4.0-blue)
![Stack: Flask and SQLite](https://img.shields.io/badge/stack-Flask%20%2B%20SQLite-147d64)

## Overview

BioSensus is an AgTech project focused on soybean crop monitoring and intelligent spraying window analysis through weather data and plant physiology. It aims to connect environmental conditions, crop physiological responses, and agricultural decisions in one digital environment.

Version 4.0 brings farm login, Dashboard, History, and Settings together in a web application. Flask serves the screens and API, and SQLite stores readings and user changes.

## The Problem

Agricultural spraying decisions depend on several interacting factors, including weather, plant condition, and the surrounding environment. Reviewing these measurements separately can make it difficult to understand when conditions are suitable for a field operation.

## Our Approach

BioSensus brings weather, plant physiology, and field history into one workspace. Users can select a field, inspect its latest reading and recent trends, and see how its measurements compare with configurable thresholds. The history screen supports date-range queries and CSV export for further review.

## Current Development Status

**Full-stack prototype — v4.0.** The application stores data and user changes in SQLite. The first run loads demonstration records. The dashboard flags stale readings and uses rules to assess the available indicators. The thermal map is illustrative, and the thresholds require agronomic validation.

## Current Features

| Area | Available functionality |
| --- | --- |
| Login | Farm ID and password, initial profile setup, hashed passwords, signed sessions, and sign-out |
| Dashboard | Latest reading by field, a 24-hour series, stale-data notices, and rule-based evaluation |
| History | Stored readings, date-range queries, and CSV export |
| Settings | Persistent profile and notification preferences, configurable thresholds, and field management |
| API | Readings, fields, summary reports, alerts, spray application records, planned sensor records, and a health endpoint |

The notification bell displays open alerts. Reports are available through the API. See the [known limitations](docs/known-limitations.md) for details.

### Interface Preview

These screenshots show the v2.0 dashboard and login. For the v4.0 screens, run the application locally using the instructions below.

![BioSensus v2.0 dashboard](docs/screenshots/dashboard.png)

![BioSensus v2.0 login](docs/screenshots/login.png)

## Future Capabilities

- Live weather, satellite, and IoT sensor integration.
- Automated collection of plant physiology measurements.
- In-app reports and notification delivery.
- AI-assisted analysis and field validation of spraying-window recommendations.

## Technology Stack

- **Python and Flask** for page routing, login, and the JSON API.
- **SQLite** for readings, fields, user preferences, alerts, and application records.
- **Jinja, HTML, CSS, and JavaScript** for the web interface.
- **Chart.js** for dashboard charts and **unittest** for the API and authentication test suite.

## Project Structure

| Path | Contents |
| --- | --- |
| `BIOSENSUS/app.py` | Flask application, pages, login, and JSON API |
| `BIOSENSUS/database.py` | SQLite schema, persistence, and demo data |
| `BIOSENSUS/rules.py` | Reading validation and threshold-based evaluation |
| `BIOSENSUS/templates/` | Jinja templates for the four screens |
| `BIOSENSUS/static/` | JavaScript, CSS, and bundled images |
| `BIOSENSUS/tests/` | API and authentication tests |
| `docs/` | Project overview, roadmap, limitations, and version history |

## Getting Started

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

## Development Roadmap

1. **Application Prototype** — the v4.0 interface, Flask backend, and SQLite persistence are implemented.
2. **Weather Data Integration** — connect and qualify weather data sources.
3. **Plant Physiology Data** — define and integrate physiological measurements.
4. **IoT and Real-Time Monitoring** — connect sensors and telemetry.
5. **AI-Assisted Decision Support** — develop and evaluate analytical models.
6. **Validation and Deployment** — test, validate, and deploy an appropriately supported platform.

See the [roadmap](docs/roadmap.md). Future phases are not marked complete and have no committed release dates.

## Project Vision

The long-term goal is a practical precision agriculture platform that transforms environmental and physiological data into clear, integrated information. BioSensus seeks to help soybean producers, agronomists, consultants, researchers, and agricultural technology teams better understand crop conditions and field operation timing.

## Contributing

Propose changes through issues and pull requests. Describe the problem, evidence, intended scope, and validation. Keep changes focused and include validation appropriate to their scope. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

A project license has not yet been selected. Obtain permission from the rights holder before reuse or redistribution. External libraries and assets may carry separate terms; their availability does not license the project as a whole.

## Prototype Data

The included readings are for demonstration. Thresholds and outputs require agronomic validation before use in field operations.

## Version History and Integrity

The `main` branch contains **BioSensus v4.0**. See [CHANGELOG.md](CHANGELOG.md) for what changed in each version and [version history](docs/versions.md) for the archived snapshots and original file manifests.

- [Pulse v1.0](https://github.com/matheuuniumar2/biosensus/tree/history/pulse-v1.0)
- [BioSensus v2.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v2.0)
- [BioSensus v3.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v3.0)
