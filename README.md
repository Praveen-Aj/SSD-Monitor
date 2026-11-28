# SSD-Monitor

Read-only Windows 11 storage health, reliability, and event-correlation monitoring cockpit for internal and external SSDs (`C:`, `E:`, `F:`), built exclusively with Python 3.12 standard library.

## Key Principles

- **Zero external dependencies**: Python 3.12 stdlib only (`sqlite3`, `tkinter`/`ttk`, `subprocess`, `threading`, `queue`, `csv`, `html`).
- **Strictly read-only**: Never writes to `E:` or `F:`, never modifies registry/partitions/filesystems, and never runs destructive repair tools.
- **Persistent hardware identity**: Tracks drives by non-zero serial number, USB PnP instance ID, or composite fingerprint—surviving `DiskNumber` and drive-letter changes.
- **Honest event correlation**: Separates confirmed device correlations from unmapped bus-level resets (`UASPStor` Event 129 on `RaidPort4`/`RaidPort9`).
- **NULL vs 0 SMART fidelity**: Missing SMART/temperature counters are stored as `NULL` and displayed as `N/A` (never `0`).

## Usage

```powershell
# Launch the Dark Technical Cockpit UI (default)
python main.py

# Run background monitoring without UI
python main.py --headless

# Run read-only hardware & event provider discovery check
python main.py --verify-discovery

# Generate immediate CSV and HTML health reports
python main.py --report-now
```

## Running Tests

```powershell
python -m unittest discover -s tests -v
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Implementation](docs/IMPLEMENTATION.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Test Results](docs/TEST_RESULTS.md)
