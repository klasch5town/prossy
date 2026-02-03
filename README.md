# Prossy

Ein moderner RSS-prossy für die Kommandozeile, entwickelt in Python.

**Prossy** - Der Name kombiniert **P**ython (py) am Anfang und Ende mit **RSS** in der Mitte, symbolisierend, dass RSS in Python eingebettet ist.

## Überblick

Prossy ist ein benutzerfreundliches Kommandozeilentool zum Lesen und Anzeigen von RSS-Feeds. Es unterstützt verschiedene Feed-Formate und bietet eine übersichtliche Darstellung der Artikel direkt in Ihrem Terminal.

⚠️ Hinweis: Das Projekt wurde mit Hilfe von KI erstellt, weswegen mit entsprechenden Seiteneffekten zu rechnen ist.

## Features

- 📰 Unterstützung für RSS 2.0 und Atom-Feeds
- 🗄️ Persistente Datenbank für Gelesen/Ungelesen-Status**
- 📖 Intelligente Filterung nach ungelesenen Artikeln**
- 📊 Datenbankstatistiken und Analytics**
- 🔄 Automatische Duplikaterkennung und -verwaltung**
- ⭐ Starring-Funktion für wichtige Artikel**
- 🎯 Interaktiver Modus zum Durchstöbern von Feeds**
- ☁️ Nextcloud-Sync für starred Artikel via WebDAV**
- 🎨 Farbige und formatierte Ausgabe mit Rich
- ⚡ Schnelle und effiziente Feed-Verarbeitung
- 🔧 Erweiterte Kommandozeilen-Interface mit Datenbankoptionen
- 📋 Optional Fehler-Logs für Troubleshooting**

## Installation

### Voraussetzungen

- Python 3.9 oder höher
- PDM (Python Dependency Manager)

### PDM installieren

Falls PDM noch nicht installiert ist:

```bash
# Windows (PowerShell)
(Invoke-WebRequest -Uri https://pdm.fming.dev/install-pdm.py -UseBasicParsing).Content | python -

# Oder via pip
pip install --user pdm
# oder wenn sich das System beschwert:
# >error: externally-managed-environment

# über den package manager
sudo <your package manager> install python-pdm
# z.B.
sudo apt install python-pdm
sudo pacman -S python-pdm
```

### Projekt installieren

```bash
# Repository klonen
git clone https://gitlab.com/yourusername/prossy.git
cd prossy

# Dependencies installieren
pdm install

# Für Entwicklung (mit Test- und Lint-Dependencies)
pdm install -d
```

## Verwendung

### Grundlegende Verwendung

```bash
# Feed Reader ausführen
pdm run prossy --help

# RSS-Feed lesen
pdm run prossy read https://example.com/rss.xml

# Anzahl der Artikel begrenzen
pdm run prossy read https://example.com/rss.xml --limit 5

# Nur Titel anzeigen
pdm run prossy read https://example.com/rss.xml --titles-only
```

### Beispiele

```bash
# Aktuelle IT Nachrichten von einem News-Portal
pdm run prossy read https://www.heise.de/rss/heise-atom.xml

# Technologie-News begrenzt auf 10 Artikel
pdm run prossy read https://feeds.arstechnica.com/arstechnica/index --limit 10
```

### **🗄️ Datenbankfunktionen**

```bash
# Datenbankstatistiken anzeigen
pdm run prossy --show-stats

# Einen Feed hinzu fügen
pdm run prossy add-feed --category IT Heise-News https://www.heise.de/rss/heise-atom.xml

# Feed-Management: Status überprüfen
pdm run prossy read --show-stats

# Feeds interaktiv lesen
pdm run prossy interactive

# Wartung: Alte Artikel aufräumen
pdm run prossy read --cleanup 30
```
Das Aufräumen der alten Artikel kann auch über die config-Datei definiert werden:
```json
"auto_cleanup_days": 30,
```
Es kann auch über die config-Datei bestimmt werden, ob und nach wieviel Tagen Artikel
automatisch als gelesen markiert werden sollen:
```json
# kein Auto-Read
"auto_mark_read_days": null,
# Auto-Read nach 3 Tagen
"auto_mark_read_days": 3,
```

## Entwicklung

### Entwicklungsumgebung einrichten

```bash
# Repository klonen
git clone https://github.com/yourusername/prossy.git
cd prossy

# Virtuelle Umgebung erstellen und Dependencies installieren
pdm install -d

### Code-Qualität

```bash
# Code formatieren
pdm run black src tests
pdm run isort src tests

# Linting
pdm run flake8 src tests
pdm run mypy src

# Tests ausführen
pdm run pytest

# Tests mit Coverage
pdm run pytest --cov=src/prossy --cov-report=html
```

### Projekt-Struktur

```
prossy/
├── data
│   └── interactive_test_config.json
├── docs/                   # Dokumentation
│   └── README.adoc         # Detaillierte Dokumentation (AsciiDoc)
├── examples/               # Beispieldateien
│   └── test_feed.xml      # Test-RSS-Feed
├── src/
│   └── prossy/
│       ├── __init__.py
│       ├── cli.py
│       ├── configuration.py
│       ├── database.py
│       ├── formatter.py
│       ├── interactive.py
│       ├── logging_config.py
│       ├── nextcloud.py
│       ├── reader.py
|       └── starred.py
├── tests/
│   ├── __init__.py
│   ├── test_cli.py
│   ├── test_reader.py
│   └── test_formatter.py
├── pyproject.toml         # Projekt-Konfiguration und Dependencies
├── README.md              # Diese Datei (Projekt-Übersicht)
├── LICENSE                # MIT-Lizenz
└── .gitignore            # Git-Ignore-Datei
```

## Dokumentation

Dokumentation finden Sie in `docs/README.adoc`. Diese befindet sich nicht in einem aktuellen Zustand.

### **📋 Fehlerdiagnose und Logs**

Prossy kann alle Fehler und wichtige Ereignisse in einer persistenten Log-Datei protokollieren:

```bash
# Letzte Log-Einträge anzeigen
pdm run prossy view-logs

# Nur Fehler anzeigen
pdm run prossy view-logs --errors-only

# Mehr Zeilen anzeigen
pdm run prossy view-logs --lines 100
```

**Log-Datei-Speicherort:**
- Windows: `%LOCALAPPDATA%\prossy\logs\prossy.log`
- Linux/macOS: `~/.config/prossy/logs/prossy.log`

Weitere Informationen finden Sie in [docs/LOGGING.md](docs/LOGGING.md).

## Beitragen

Beiträge sind willkommen! Bitte lesen Sie unsere Beitragsrichtlinien:

1. Fork des Repositories erstellen
2. Feature-Branch erstellen (`git checkout -b feature/amazing-feature`)
3. Änderungen committen (`git commit -m 'Add amazing feature'`)
4. Branch pushen (`git push origin feature/amazing-feature`)
5. Merge Request erstellen

### Entwicklungsrichtlinien

- Befolgen Sie PEP 8 Style Guide
- Schreiben Sie Tests für neue Features
- Aktualisieren Sie die Dokumentation bei Bedarf
- Verwenden Sie aussagekräftige Commit-Nachrichten

## Tests

```bash
# Alle Tests ausführen
pdm run pytest

# Tests mit Verbose-Output
pdm run pytest -v

# Spezifische Test-Datei
pdm run pytest tests/test_reader.py

# Tests mit Coverage-Report
pdm run pytest --cov=src/prossy --cov-report=html
```

## Lizenz

Dieses Projekt steht unter der MIT-Lizenz. Siehe [LICENSE](LICENSE) für Details.

## Changelog

### Version 1.0.0 (Initial Release)

- Grundlegende RSS-Feed-Parsing-Funktionalität
- Interaktiver Modus
- Interessante Artikel mit Stern versehen (starring)
- Kommandozeilen-Interface mit Click
- Formatierte Ausgabe mit Rich
- Unterstützung für RSS 2.0 und Atom-Feeds
- Synchronisation der mit Stern marktierten Artikel nach Nextcloud
- Logging Mechanismus

---

*Entwickelt mit ❤️, KI 🤖 und Python*
