"""Funktionaler Nachweis: server-seitige Auto-Kategorisierung (Graph Change
Notifications) -- Webhook-Handshake, clientState-Gate und Verarbeitungs-Pipeline.

Faehrt die ECHTE FastAPI-Route POST /notifications durch den Starlette-TestClient
(inkl. BackgroundTasks) und die Pipeline mit einem FAKE-GraphClient + Fake-Triage.
KEIN Netz, KEIN echtes Token, KEIN echtes Graph. Beweist:

  1. Validierungs-Handshake: ?validationToken=... -> 200 text/plain, exaktes Echo.
  2. clientState-Gate (fail-closed): falscher/leerer clientState -> 202, aber KEINE
     Verarbeitung (kein Graph-Call).
  3. Pipeline (created): Nachricht laden -> categorize -> Mapping -> Master-Kategorien
     idempotent anlegen -> categories PATCHen (KI-Kategorie ergaenzt).
  4. Manuelle Kategorien bleiben erhalten; bestehende KI-Kategorie -> kein erneutes PATCH.
  5. Idempotenz: vorhandene Master-Kategorien werden NICHT erneut angelegt.
  6. Mapping-Wiederverwendung aus eventCategorize.ts (Python-Spiegel mailcategory.py).

Aufruf:  python backend/tests/proof_notifications.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

os.environ["AUTH_DISABLED"] = "true"
os.environ.setdefault("SERVICE_REGION", "germanywestcentral")

from fastapi.testclient import TestClient          # noqa: E402
from backend.app import create_app                 # noqa: E402
from backend.notifications import (                 # noqa: E402
    NotificationItem, accept_notifications, parse_notifications,
    process_notification, verify_client_state)
from engine.mailcategory import KI_KATEGORIE_PREFIX  # noqa: E402

FAILS = []
SECRET = "s3cr3t-clientstate-from-keyvault"


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


# --------------------------------------------------------------------------- #
# Fakes (kein Netz, kein Token) -- protokollieren die Graph-Aufrufe.
# --------------------------------------------------------------------------- #
class FakeGraph:
    def __init__(self, message, master=None):
        self._message = message
        self.master = list(master or [])
        self.created = []          # angelegte Master-Defs
        self.patched = None        # zuletzt geschriebene categories
        self.get_msg_calls = 0

    def get_message(self, user_id, message_id):
        self.get_msg_calls += 1
        return dict(self._message)

    def get_master_categories(self, user_id):
        return list(self.master)

    def create_master_categories(self, user_id, defs):
        self.created.extend(defs)
        self.master.extend(d["displayName"] for d in defs)

    def set_message_categories(self, user_id, message_id, categories, etag=None):
        self.patched = list(categories)


def fake_categorize(cfg, von, betreff, body, sprache="de"):
    # antwort_noetig=True -> Mapping ergibt "Zu beantworten".
    return {"ki_generiert": True, "kategorie": "erstanfrage",
            "dringlichkeit": "normal", "antwort_noetig": True,
            "labels": ["angebot"]}


ZU_BEANTWORTEN = KI_KATEGORIE_PREFIX + "Zu beantworten"


def notif_payload(client_state=SECRET, change_type="created",
                  uid="USER-GUID-1", mid="MSG-1"):
    return {"value": [{
        "subscriptionId": "sub-1",
        "changeType": change_type,
        "clientState": client_state,
        "resource": f"Users/{uid}/Messages/{mid}",
        "resourceData": {"@odata.type": "#Microsoft.Graph.Message", "id": mid},
    }]}


def main():
    os.environ["NOTIFICATION_CLIENT_STATE"] = SECRET
    app = create_app()
    client = TestClient(app)

    print("== 1. Validierungs-Handshake (Echo) ==")
    r = client.post("/notifications", params={"validationToken": "abc-123 XYZ"})
    check("handshake 200", r.status_code == 200, str(r.status_code))
    check("handshake echo body", r.text == "abc-123 XYZ", repr(r.text))
    check("handshake text/plain",
          r.headers.get("content-type", "").startswith("text/plain"),
          r.headers.get("content-type"))

    print("== 2. clientState-Gate (falsch) -> 202, KEINE Verarbeitung ==")
    fake = FakeGraph(message={"von": "kunde@example.com", "betreff": "Angebot?",
                              "body": "Bitte um Angebot.", "categories": [],
                              "conversationId": "c1"})
    app.state.categorize_fn = fake_categorize
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=notif_payload(client_state="WRONG"))
    check("falscher clientState -> 202", r.status_code == 202, str(r.status_code))
    check("falscher clientState -> kein Graph-Load", fake.get_msg_calls == 0,
          f"calls={fake.get_msg_calls}")
    check("falscher clientState -> kein PATCH", fake.patched is None)

    print("== 3. Gueltige created-Notification -> volle Pipeline ==")
    fake = FakeGraph(message={"von": "kunde@example.com", "betreff": "Angebot?",
                              "body": "Bitte um ein Angebot fuer PV.",
                              "categories": [], "conversationId": "c1"})
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=notif_payload())
    check("gueltig -> 202", r.status_code == 202, str(r.status_code))
    check("Nachricht wurde geladen", fake.get_msg_calls == 1,
          f"calls={fake.get_msg_calls}")
    check("9 Master-Kategorien idempotent angelegt", len(fake.created) == 9,
          f"created={len(fake.created)}")
    check("Master-Def traegt Graph-Preset-Farbe",
          all("preset" in d.get("color", "") for d in fake.created))
    check("categories PATCHed", fake.patched is not None)
    check("KI-Kategorie 'Zu beantworten' gesetzt",
          fake.patched == [ZU_BEANTWORTEN], repr(fake.patched))
    check("KI-Praefix sichtbar (EU AI Act)",
          all(c.startswith(KI_KATEGORIE_PREFIX) for c in (fake.patched or [])))

    print("== 4. Manuelle Kategorie bleibt erhalten ==")
    fake = FakeGraph(message={"von": "x@example.com", "betreff": "s", "body": "b",
                              "categories": ["Wichtig (manuell)"],
                              "conversationId": "c2"},
                     master=[])
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=notif_payload(mid="MSG-2"))
    check("manuelle Kategorie erhalten",
          fake.patched == ["Wichtig (manuell)", ZU_BEANTWORTEN], repr(fake.patched))

    print("== 5. Bereits KI-getaggt -> kein erneutes PATCH (idempotent) ==")
    already = KI_KATEGORIE_PREFIX + "Zur Kenntnis"
    fake = FakeGraph(message={"von": "x@example.com", "betreff": "s", "body": "b",
                              "categories": [already], "conversationId": "c3"},
                     master=[d for d in []])
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=notif_payload(mid="MSG-3"))
    check("schon KI-getaggt -> kein PATCH", fake.patched is None,
          repr(fake.patched))

    print("== 6. Idempotenz Master-Kategorien: vorhandene nicht neu anlegen ==")
    from engine.mailcategory import master_categories
    all_names = [d.display_name for d in master_categories()]
    fake = FakeGraph(message={"von": "x@example.com", "betreff": "s", "body": "b",
                              "categories": [], "conversationId": "c4"},
                     master=list(all_names))
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=notif_payload(mid="MSG-4"))
    check("alle Master vorhanden -> 0 neu angelegt", len(fake.created) == 0,
          f"created={len(fake.created)}")
    check("trotzdem PATCH der Item-Kategorie", fake.patched == [ZU_BEANTWORTEN],
          repr(fake.patched))

    print("== 7. Reine Helfer: verify_client_state fail-closed ==")
    check("leeres expected -> False", verify_client_state(SECRET, "") is False)
    check("None received -> False", verify_client_state(None, SECRET) is False)
    check("match -> True", verify_client_state(SECRET, SECRET) is True)
    check("mismatch -> False", verify_client_state("a", "b") is False)

    print("== 8. parse_notifications: uid/mid aus resource + resourceData ==")
    items = parse_notifications(notif_payload(uid="U9", mid="M9"))
    check("1 Item geparst", len(items) == 1, f"n={len(items)}")
    check("user_id extrahiert", items[0].user_id == "U9", items[0].user_id)
    check("message_id aus resourceData bevorzugt", items[0].message_id == "M9",
          items[0].message_id)

    print("== 9. accept_notifications filtert nicht-created weg ==")
    valid = accept_notifications(notif_payload(change_type="updated"), SECRET)
    check("changeType=updated verworfen", len(valid) == 0, f"n={len(valid)}")
    valid = accept_notifications(notif_payload(), SECRET)
    check("changeType=created akzeptiert", len(valid) == 1, f"n={len(valid)}")

    print("== 10. process_notification: kein Inhalt im Ergebnis (DSGVO) ==")
    fake = FakeGraph(message={"von": "geheim@example.com",
                              "betreff": "Vertraulicher Betreff",
                              "body": "Sensibler Mailtext", "categories": [],
                              "conversationId": "c5"})
    item = NotificationItem(change_type="created", resource="Users/U/Messages/M",
                            client_state=SECRET, user_id="U", message_id="M")
    res = process_notification(item, fake, fake_categorize, cfg={}, sprache="de")
    blob = json.dumps(res.__dict__)
    check("Ergebnis enthaelt keinen Betreff", "Vertraulicher Betreff" not in blob)
    check("Ergebnis enthaelt keinen Body", "Sensibler Mailtext" not in blob)
    check("Ergebnis enthaelt keinen Absender", "geheim@example.com" not in blob)
    check("Ergebnis nennt nur den Kategorie-Key",
          res.category_key == "ZU_BEANTWORTEN", res.category_key)

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE CHECKS GRUEN")


if __name__ == "__main__":
    main()
