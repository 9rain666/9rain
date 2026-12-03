"""Tiny JSON settings store.

Kept intentionally dumb: a single ``settings.json`` under ``%APPDATA%\\9rain``.
Unknown keys survive a round-trip so a future version can add options without
migrating anything.
"""

from __future__ import annotations

import json
import os

APP_NAME = "9rain"
_FILE = "settings.json"

DEFAULTS: dict = {
    "background_kind": "default",   # default | none | custom
    "background_path": "",
    "level": "standard",
    "mode": "revision",
}


def config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def config_path() -> str:
    return os.path.join(config_dir(), _FILE)


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(config_path(), "r", encoding="utf-8") as fh:
            stored = json.load(fh)
        if isinstance(stored, dict):
            data.update(stored)
    except (OSError, ValueError):
        pass
    return data


def save(data: dict) -> None:
    try:
        with open(config_path(), "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass


def update(**changes) -> dict:
    data = load()
    data.update(changes)
    save(data)
    return data
