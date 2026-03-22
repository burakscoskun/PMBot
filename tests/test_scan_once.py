import asyncio

from src.main import scan_once
from src.config.settings import get_settings


def test_scan_once_runs_in_simulation_mode(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATION_MODE", "true")
    monkeypatch.setenv("ENABLE_LLM", "false")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'scanner.db'}")
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    get_settings.cache_clear()
    alerts = asyncio.run(scan_once())
    assert alerts == []
