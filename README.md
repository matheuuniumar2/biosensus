# BioSensus

**Connecting Weather, Plant Physiology and Smarter Agricultural Decisions.**

![Status: Full-stack Prototype](https://img.shields.io/badge/status-full--stack%20prototype-orange)
![Version: 4.0](https://img.shields.io/badge/version-4.0-blue)
![Stack: Python, Flask, SQLite, HTML, CSS, JavaScript](https://img.shields.io/badge/stack-Flask%20%7C%20SQLite%20%7C%20JavaScript-147d64)
![License: Not specified](https://img.shields.io/badge/license-not%20specified-lightgrey)

## Overview

BioSensus is an AgTech project focused on soybean crop monitoring and intelligent spraying window analysis through weather data and plant physiology. It aims to connect environmental conditions, crop physiological responses, and agricultural decisions in one digital environment.

Version 4.0 combines farm login, the crop dashboard, historical readings, and settings in a single application. Flask serves the interface and JSON API, while SQLite stores readings, field records, and user changes.

## The Problem

Agricultural spraying decisions depend on several interacting factors, including weather, plant condition, and the surrounding environment. Reviewing these measurements separately can make it difficult to understand when conditions are suitable for a field operation.

## Our Approach

BioSensus brings weather and plant physiology information together to support the analysis of spraying windows. On the dashboard, a user can select a field, inspect its latest reading, and compare recent measurements against configurable thresholds. The History screen lets the user review readings by date range and export a CSV for further analysis.

A rule-based assessment indicates whether the available readings meet the configured thresholds. The dashboard flags stale readings, and the assessment can be indeterminate when key meteorological or physiological measurements are missing.

## Current Development Status

**Full-stack Prototype / Early Development — BioSensus v4.0.**

The first run initializes a local SQLite database with a demonstration account, four sample fields, and 30 days of readings. The interfaces now use records served by the application. Field changes, profile preferences, notification settings, and evaluation thresholds are stored in the database.

The thermal map is illustrative. Live weather, satellite and sensor feeds, AI-assisted analysis, and agronomically validated spraying recommendations remain future work. See the [known limitations](docs/known-limitations.md) for the scope of the prototype.

## Current Features

| Classification | Available functionality |
| --- | --- |
| Implemented | Farm ID and password login, initial profile setup, hashed passwords, signed sessions, and sign-out. |
| Implemented | Field navigation, latest readings, weather and physiological indicators, a 24-hour dashboard chart, and stale-data notices. |
| Implemented | Historical readings by field and date range, with CSV export. |
| Implemented | Persistent profile and notification preferences, configurable thresholds, and field management. |
| Implemented | JSON API for readings, fields, settings, summaries, alerts, and spray application records. |
| Prototype | Rule-based evaluation with configurable thresholds, seeded demonstration readings, and an illustrative canopy temperature map. |
| Prototype | The notification bell shows open alerts. Reports can be requested through the API. |
| Planned | Live data sources, sensor connections, notification delivery, a Reports screen, AI-assisted analysis, and validated agronomic recommendations. |

### Interface Preview

The screenshots below show the dashboard and login from v2.0. They document the original interface design. The v4.0 application can be opened locally using the [Getting Started](#getting-started) instructions. Displayed values are demonstration data.

![BioSensus dashboard in v2.0](docs/screenshots/dashboard.png)

![BioSensus login in v2.0](docs/screenshots/login.png)

## Future Capabilities

- Weather and satellite data ingestion from qualified sources.
- Automated plant physiology monitoring and IoT sensor connectivity.
- A dedicated Reports screen, expanded historical analysis, and notification delivery.
- AI-assisted analysis and field validation of spraying-window recommendations.
- Decision-support dashboards connected to validated data sources.

## Technology Stack

- Python and Flask for routing, session handling, Jinja templates, and the JSON API.
- SQLite for persistent readings, fields, preferences, alerts, and application records.
- HTML5, CSS, and vanilla JavaScript for the browser interface.
- Chart.js for charts and Bootstrap Icons for interface icons. The login stylesheet uses Inter from Google Fonts.
- Bundled PNG images and Python's `unittest` for API and authentication tests.

Flask serves the application locally. External charts, icons, and fonts require access to their respective CDNs.

## Project Structure

```text
.
├── README.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── docs/
│   ├── project-overview.md
│   ├── roadmap.md
│   ├── versions.md
│   ├── known-limitations.md
│   ├── original-files.sha256
│   └── screenshots/
│       ├── dashboard.png
│       └── login.png
└── BIOSENSUS/
    ├── README.md
    ├── app.py
    ├── database.py
    ├── rules.py
    ├── requirements.txt
    ├── templates/
    ├── static/
    │   ├── css/
    │   ├── img/
    │   └── js/
    └── tests/
        └── test_api.py
```

The application guide in [BIOSENSUS/README.md](BIOSENSUS/README.md) documents the demo login, API routes, and data model. Project documentation is in the repository root and `docs/`.

## Getting Started

1. Select **Code → Download ZIP** on GitHub, extract the archive, and open the repository folder in a terminal.
2. Install the Python dependencies and start the Flask application.

```shell
cd BIOSENSUS
python -m pip install -r requirements.txt
python app.py
```

3. Open [the local login](http://127.0.0.1:5000/) and use the demonstration access described in the [application guide](BIOSENSUS/README.md#como-executar).

On Windows, `py` can replace `python` if the Python launcher is available. Stop the server with Ctrl+C.

Run the included API and authentication tests from the `BIOSENSUS` directory:

```shell
python -m unittest discover -s tests -v
```

## Development Roadmap

1. **Application Prototype** — farm login, Dashboard, History, and Settings are integrated with Flask and SQLite.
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

## Disclaimer

BioSensus is under development. Displayed data, status labels, and conclusions are prototype examples and must not be used to direct agricultural operations. Any future analysis or recommendation requires appropriate testing and agronomic validation before practical use.

## Version History and Integrity

BioSensus began as the Pulse v1.0 dashboard and adopted the BioSensus name in v2.0 to distinguish the project from LG's Pulse brand. Version 3.0 added History and Settings to the static prototype. Version 4.0 connects the screens to Flask and SQLite.

The `main` branch contains BioSensus v4.0. Earlier versions remain available on their historical branches: [Pulse v1.0](https://github.com/matheuuniumar2/biosensus/tree/history/pulse-v1.0), [BioSensus v2.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v2.0), and [BioSensus v3.0](https://github.com/matheuuniumar2/biosensus/tree/history/biosensus-v3.0). The `v1.0` and `v2.0` tags identify the original snapshots.

See [CHANGELOG.md](CHANGELOG.md), [version history](docs/versions.md), and the [SHA-256 manifest](docs/original-files.sha256) for release context and file integrity information.
