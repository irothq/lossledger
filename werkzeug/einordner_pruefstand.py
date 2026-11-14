# SPDX-License-Identifier: Apache-2.0
"""Brücke für den Prüfstand-Adapter »lokal«, der eine Datei ohne Paket lädt.

pruefstand pruefe korpus/agent-vorfall --adapter lokal \\
    --ziel werkzeug/einordner_pruefstand.py:pruefstand --mindeststatus entwurf
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lossledger.einordner import pruefstand  # noqa: E402, F401
