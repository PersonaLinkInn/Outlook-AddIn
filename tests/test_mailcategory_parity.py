"""pytest: Paritaets-Waechter -- engine/mailcategory.py (Python-Spiegel) MUSS mit
der kanonischen Quelle addin/src/eventCategorize.ts uebereinstimmen.

Parst den KI-Praefix und die RAW_DEFS direkt aus der TS-Datei und vergleicht sie
Feld fuer Feld mit der Python-Portierung. Divergiert eine Seite (Farbe, Preset,
Reihenfolge, Praefix, Label), schlaegt dieser Test fehl -> die beiden Pfade
(client-seitig LaunchEvents / server-seitig Change Notifications) bleiben deckungsgleich.
Zusaetzlich wird die deterministische Mapping-Praezedenz an reprraesentativen
Faellen geprueft (gespiegelt aus dem TS-Proof).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.mailcategory import (  # noqa: E402
    KI_KATEGORIE_PREFIX, map_categorize_to_category, master_categories)

_TS = (ROOT / "addin" / "src" / "eventCategorize.ts").read_text(encoding="utf-8")


def _ts_prefix():
    m = re.search(r"KI_KATEGORIE_PREFIX\s*=\s*'([^']*)'", _TS)
    assert m, "KI_KATEGORIE_PREFIX nicht in eventCategorize.ts gefunden"
    return m.group(1)


def _ts_raw_defs():
    """Extrahiert die RAW_DEFS-Zeilen als Liste von dicts."""
    block = re.search(r"RAW_DEFS:\s*RawDef\[\]\s*=\s*\[(.*?)\];", _TS, re.S)
    assert block, "RAW_DEFS-Block nicht gefunden"
    defs = []
    for line in block.group(1).splitlines():
        if "key:" not in line:
            continue
        fields = dict(re.findall(r"(\w+):\s*'([^']*)'", line))
        defs.append(fields)
    return defs


def test_ki_prefix_parity():
    assert KI_KATEGORIE_PREFIX == _ts_prefix()


def test_master_categories_parity():
    ts = _ts_raw_defs()
    py = master_categories()
    assert len(ts) == len(py) == 9, f"ts={len(ts)} py={len(py)}"
    for t, p in zip(ts, py):
        assert t["key"] == p.key, f"key {t['key']} != {p.key}"
        assert t["baseLabel"] == p.base_label, f"label mismatch {t['key']}"
        assert t["officeColor"] == p.office_color, f"officeColor mismatch {t['key']}"
        assert t["graphColor"] == p.graph_color, f"graphColor mismatch {t['key']}"
        # displayName muss den KI-Praefix tragen (EU AI Act).
        assert p.display_name == KI_KATEGORIE_PREFIX + t["baseLabel"]


def test_mapping_precedence():
    def key(res):
        return map_categorize_to_category(res).key

    # 1. spam -> Marketing (schlaegt alles andere)
    assert key({"kategorie": "spam", "antwort_noetig": True,
                "labels": ["meeting"]}) == "MARKETING"
    # 2. Meeting-Label -> Besprechung
    assert key({"kategorie": "sonstiges", "antwort_noetig": True,
                "labels": ["einladung"]}) == "BESPRECHUNG"
    # 3. Intern-Label -> Interne Info
    assert key({"kategorie": "sonstiges", "antwort_noetig": True,
                "labels": ["intern"]}) == "INTERNE_INFO"
    # 4. antwort_noetig -> Zu beantworten
    assert key({"kategorie": "erstanfrage", "antwort_noetig": True,
                "labels": ["angebot"]}) == "ZU_BEANTWORTEN"
    # 5. Benachrichtigungs-Label -> Benachrichtigung
    assert key({"kategorie": "sonstiges", "antwort_noetig": False,
                "labels": ["no-reply"]}) == "BENACHRICHTIGUNG"
    # 6. sonst -> Zur Kenntnis
    assert key({"kategorie": "sonstiges", "antwort_noetig": False,
                "labels": []}) == "ZUR_KENNTNIS"
