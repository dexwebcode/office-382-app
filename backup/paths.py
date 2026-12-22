# -*- coding: utf-8 -*-
"""Единая точка получения путей (как в fire_test_app)."""

from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


def app_path(*parts) -> str:
    return str(APP_DIR.joinpath(*parts))
