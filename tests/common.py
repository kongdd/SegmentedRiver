"""Shared fixtures for river-width web tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8766'
# 神定河 ok=1 断面中点，约 13 m 河宽
LAT, LON, D = 32.73457330084071, 110.82776546065327, 0.00012
POLY = [
    [LAT + D, LON - D], [LAT + D, LON + D],
    [LAT - D, LON + D], [LAT - D, LON - D],
]
CENTER = {'lat': LAT, 'lng': LON, 'label': 1}
