"""pytest: server-seitige Auto-Kategorisierung (Graph Change Notifications).

Deckt die reinen Fachfunktionen (Webhook-Handshake, clientState-Gate, Parsing,
Verarbeitungs-Pipeline) und die Subscription-Builder ab -- ohne Netz/Token/Graph.
Die ECHTE Route wird zusaetzlich ueber den Starlette-TestClient gefahren.

Alle Daten sind synthetisch (keine echten personenbezogenen Daten).
"""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.notifications import (  # noqa: E402
    NotificationItem, accept_notifications, build_validation_response,
    deserialize_notification, parse_notifications, process_notification,
    process_queue_message, serialize_notification, verify_client_state)
from engine.mailcategory import KI_KATEGORIE_PREFIX, master_categories  # noqa: E402

# graph/ ist ein Namespace-Package (kein __init__.py) -> robust per Datei laden.
_subs_path = ROOT / "graph" / "subscriptions.py"
_spec = importlib.util.spec_from_file_location("graph_subscriptions", _subs_path)
subscriptions = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(subscriptions)


SECRET = "clientstate-secret-xyz"
ZU_BEANTWORTEN = KI_KATEGORIE_PREFIX + "Zu beantworten"


# --------------------------------------------------------------------------- #
# Fakes
# --------------------------------------------------------------------------- #
class FakeGraph:
    def __init__(self, message, master=None):
        self._message = message
        self.master = list(master or [])
        self.created = []
        self.patched = None
        self.patched_etag = None

    def get_message(self, user_id, message_id):
        return dict(self._message)

    def get_master_categories(self, user_id):
        return list(self.master)

    def create_master_categories(self, user_id, defs):
        self.created.extend(defs)
        self.master.extend(d["displayName"] for d in defs)

    def set_message_categories(self, user_id, message_id, categories, etag=None):
        self.patched = list(categories)
        self.patched_etag = etag


def fake_categorize(cfg, von, betreff, body, sprache="de"):
    return {"kategorie": "erstanfrage", "antwort_noetig": True, "labels": ["angebot"]}


def _payload(client_state=SECRET, change_type="created", uid="U1", mid="M1"):
    return {"value": [{
        "changeType": change_type, "clientState": client_state,
        "resource": f"Users/{uid}/Messages/{mid}",
        "resourceData": {"@odata.type": "#Microsoft.Graph.Message", "id": mid},
    }]}


# --------------------------------------------------------------------------- #
# clientState / Handshake
# --------------------------------------------------------------------------- #
def test_verify_client_state_fail_closed():
    assert verify_client_state(SECRET, SECRET) is True
    assert verify_client_state(SECRET, "other") is False
    assert verify_client_state(None, SECRET) is False
    assert verify_client_state(SECRET, "") is False      # kein Secret konfiguriert
    assert verify_client_state(SECRET, None) is False


def test_build_validation_response_echo_and_none():
    assert build_validation_response({"validationToken": "tok-1"}) == "tok-1"
    assert build_validation_response({"validationtoken": "tok-2"}) == "tok-2"  # case-insensitiv
    assert build_validation_response({}) is None
    assert build_validation_response({"foo": "bar"}) is None


# --------------------------------------------------------------------------- #
# Parsing / Filter
# --------------------------------------------------------------------------- #
def test_parse_extracts_metadata_only():
    items = parse_notifications(_payload(uid="U7", mid="M7"))
    assert len(items) == 1
    it = items[0]
    assert it.user_id == "U7" and it.message_id == "M7"
    assert it.change_type == "created"


def test_parse_resource_variant_mailfolders():
    p = {"value": [{"changeType": "created", "clientState": SECRET,
                    "resource": "users/UID/mailFolders('inbox')/messages/MID"}]}
    items = parse_notifications(p)
    assert len(items) == 1
    assert items[0].user_id == "UID" and items[0].message_id == "MID"


def test_accept_filters_bad_clientstate_and_noncreated():
    assert accept_notifications(_payload(client_state="WRONG"), SECRET) == []
    assert accept_notifications(_payload(change_type="updated"), SECRET) == []
    assert len(accept_notifications(_payload(), SECRET)) == 1


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def _item(mid="M1", uid="U1"):
    return NotificationItem(change_type="created", resource="Users/U/Messages/M",
                            client_state=SECRET, user_id=uid, message_id=mid)


def test_pipeline_sets_ki_category_and_creates_masters():
    fake = FakeGraph({"von": "k@example.com", "betreff": "Angebot?",
                      "body": "Bitte Angebot.", "categories": []})
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert res.handled and res.patched
    assert res.category_key == "ZU_BEANTWORTEN"
    assert fake.patched == [ZU_BEANTWORTEN]
    assert len(fake.created) == 9
    assert all("preset" in d["color"] for d in fake.created)


def test_pipeline_preserves_manual_category():
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": ["Privat"]})
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert fake.patched == ["Privat", ZU_BEANTWORTEN]
    assert res.patched is True


def test_pipeline_idempotent_when_already_ki_tagged():
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": [KI_KATEGORIE_PREFIX + "Zur Kenntnis"]})
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert fake.patched is None                     # kein erneutes PATCH
    assert res.skipped_reason == "already_ki_tagged"


def test_pipeline_does_not_recreate_existing_masters():
    names = [d.display_name for d in master_categories()]
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": []}, master=names)
    process_notification(_item(), fake, fake_categorize, cfg={})
    assert fake.created == []                        # nichts neu angelegt
    assert fake.patched == [ZU_BEANTWORTEN]


def test_pipeline_result_carries_no_mail_content():
    import json
    fake = FakeGraph({"von": "geheim@example.com", "betreff": "Geheim",
                      "body": "Sensibel", "categories": []})
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    blob = json.dumps(res.__dict__)
    assert "geheim@example.com" not in blob
    assert "Geheim" not in blob and "Sensibel" not in blob


# --------------------------------------------------------------------------- #
# T9b: If-Match/ETag -- Lost-Update-Schutz gegen parallele manuelle Kategorien
# --------------------------------------------------------------------------- #
def test_patch_sends_etag_as_if_match():
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": [], "etag": 'W/"AAA"'})
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert res.patched is True
    assert fake.patched_etag == 'W/"AAA"'


class Fake412Graph(FakeGraph):
    """Erster PATCH scheitert mit 412 (parallele Aenderung); danach liefert
    get_message den FRISCHEN Stand und der zweite PATCH geht durch."""

    def __init__(self, stale, fresh):
        super().__init__(stale)
        self._fresh = fresh
        self.patch_calls = []
        self.gets = 0

    def get_message(self, user_id, message_id):
        self.gets += 1
        return dict(self._message if self.gets == 1 else self._fresh)

    def set_message_categories(self, user_id, message_id, categories, etag=None):
        self.patch_calls.append((list(categories), etag))
        if len(self.patch_calls) == 1:
            err = RuntimeError("precondition failed")
            err.code = 412          # duck-typed wie urllib.error.HTTPError
            raise err
        self.patched = list(categories)
        self.patched_etag = etag


def test_patch_412_rereads_and_merges_fresh_state():
    stale = {"von": "k@x.de", "betreff": "s", "body": "b",
             "categories": [], "etag": 'W/"OLD"'}
    fresh = {"von": "k@x.de", "betreff": "s", "body": "b",
             "categories": ["Privat"], "etag": 'W/"NEW"'}
    fake = Fake412Graph(stale, fresh)
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert res.patched is True
    # Zweiter PATCH mergt den FRISCHEN Stand: manuelle Kategorie bleibt erhalten,
    # geschrieben wird mit dem neuen ETag.
    cats, etag = fake.patch_calls[1]
    assert cats == ["Privat", ZU_BEANTWORTEN]
    assert etag == 'W/"NEW"'


def test_patch_412_fresh_already_tagged_no_second_patch():
    stale = {"von": "k@x.de", "betreff": "s", "body": "b",
             "categories": [], "etag": 'W/"OLD"'}
    fresh = {"von": "k@x.de", "betreff": "s", "body": "b",
             "categories": [ZU_BEANTWORTEN], "etag": 'W/"NEW"'}
    fake = Fake412Graph(stale, fresh)
    res = process_notification(_item(), fake, fake_categorize, cfg={})
    assert res.skipped_reason == "already_ki_tagged"
    assert len(fake.patch_calls) == 1      # kein zweiter Schreibversuch


def test_patch_non_412_error_propagates():
    class Fake500Graph(FakeGraph):
        def set_message_categories(self, user_id, message_id, categories, etag=None):
            err = RuntimeError("server error")
            err.code = 500
            raise err
    fake = Fake500Graph({"von": "k@x.de", "betreff": "s", "body": "b",
                         "categories": []})
    with pytest.raises(RuntimeError):
        process_notification(_item(), fake, fake_categorize, cfg={})


# --------------------------------------------------------------------------- #
# T9a: Queue-Transport (Webhook -> Storage-Queue -> Worker)
# --------------------------------------------------------------------------- #
def test_serialize_roundtrip_without_clientstate():
    raw = serialize_notification(_item(mid="M9", uid="U9"))
    assert SECRET not in raw               # Secret wandert NICHT in die Queue
    back = deserialize_notification(raw)
    assert back is not None
    assert back.user_id == "U9" and back.message_id == "M9"
    assert back.change_type == "created" and back.client_state == ""


def test_deserialize_garbage_returns_none():
    assert deserialize_notification("kein json") is None
    assert deserialize_notification('["liste"]') is None
    assert deserialize_notification('{"user_id": "", "message_id": "M"}') is None
    assert deserialize_notification("") is None


def test_process_queue_message_ok_and_bad():
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": []})
    res = process_queue_message(serialize_notification(_item()),
                                fake, fake_categorize, cfg={})
    assert res.handled and res.patched
    bad = process_queue_message("kaputt", fake, fake_categorize, cfg={})
    assert bad.handled is False and bad.skipped_reason == "bad_message"


def test_process_queue_message_raises_for_functions_retry():
    class BoomGraph(FakeGraph):
        def get_message(self, user_id, message_id):
            raise TimeoutError("graph down")
    with pytest.raises(TimeoutError):
        process_queue_message(serialize_notification(_item()),
                              BoomGraph({}), fake_categorize, cfg={})


# --------------------------------------------------------------------------- #
# Route (Starlette TestClient) -- Handshake + 202 + clientState-Gate
# --------------------------------------------------------------------------- #
@pytest.fixture
def app_client():
    os.environ["AUTH_DISABLED"] = "true"
    os.environ["NOTIFICATION_CLIENT_STATE"] = SECRET
    from fastapi.testclient import TestClient
    from backend.app import create_app
    app = create_app()
    return app, TestClient(app)


def test_route_handshake_echo(app_client):
    _, client = app_client
    r = client.post("/notifications", params={"validationToken": "echo-me"})
    assert r.status_code == 200
    assert r.text == "echo-me"
    assert r.headers["content-type"].startswith("text/plain")


def test_route_202_and_processing(app_client):
    app, client = app_client
    fake = FakeGraph({"von": "k@example.com", "betreff": "Angebot?",
                      "body": "Bitte Angebot.", "categories": []})
    app.state.categorize_fn = fake_categorize
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=_payload())
    assert r.status_code == 202
    assert fake.patched == [ZU_BEANTWORTEN]          # BackgroundTask lief


def test_route_prefers_queue_over_background(app_client):
    """T9a: Ist der Queue-Transport verdrahtet, wird ENQUEUED statt im
    BackgroundTask verarbeitet (202 geht sofort raus, kein Graph-Call im Request)."""
    app, client = app_client
    sent = []
    called = {"factory": 0}

    def factory():
        called["factory"] += 1
        return FakeGraph({"von": "x", "betreff": "s", "body": "b", "categories": []})

    app.state.categorize_fn = fake_categorize
    app.state.graph_client_factory = factory
    app.state.notification_enqueue = sent.append
    r = client.post("/notifications", json=_payload(mid="M42"))
    assert r.status_code == 202
    assert len(sent) == 1 and called["factory"] == 0
    back = deserialize_notification(sent[0])
    assert back is not None and back.message_id == "M42"


def test_route_bad_clientstate_no_processing(app_client):
    app, client = app_client
    fake = FakeGraph({"von": "k@example.com", "betreff": "s", "body": "b",
                      "categories": []})
    app.state.categorize_fn = fake_categorize
    app.state.graph_client_factory = lambda: fake
    r = client.post("/notifications", json=_payload(client_state="WRONG"))
    assert r.status_code == 202
    assert fake.patched is None


def test_route_notifications_is_auth_exempt():
    # Ohne AUTH_DISABLED, aber MIT konfigurierter Audience: /notifications darf
    # NICHT mit 401 abgewiesen werden (Graph sendet kein Backend-Token).
    os.environ.pop("AUTH_DISABLED", None)
    os.environ["NOTIFICATION_CLIENT_STATE"] = SECRET
    os.environ["BACKEND_APP_ID"] = "00000000-aaaa-bbbb-cccc-111122223333"
    try:
        from fastapi.testclient import TestClient
        from backend.app import create_app
        client = TestClient(create_app())
        r = client.post("/notifications", params={"validationToken": "x"})
        assert r.status_code == 200 and r.text == "x"
        r2 = client.post("/notifications", json=_payload(client_state="WRONG"))
        assert r2.status_code == 202       # nicht 401 -> Route ist exempt
    finally:
        os.environ.pop("BACKEND_APP_ID", None)


# --------------------------------------------------------------------------- #
# Subscription-Builder
# --------------------------------------------------------------------------- #
def test_inbox_resource():
    assert subscriptions.inbox_resource("abc") == "users/abc/mailFolders('inbox')/messages"


def test_compute_expiration_format_and_clamp():
    from datetime import datetime, timezone
    now = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)
    exp = subscriptions.compute_expiration(now, minutes=99999)   # ueber Maximum
    assert exp.endswith("Z")
    # geklemmt auf MAX (4230 min) -> < 3 Tage nach now
    from datetime import timedelta
    parsed = datetime.fromisoformat(exp.replace("Z", "+00:00"))
    assert parsed - now <= timedelta(minutes=subscriptions.MAX_MESSAGE_EXPIRATION_MINUTES)


def test_build_subscription_payload():
    body = subscriptions.build_subscription(
        notification_url="https://host/api/notifications",
        user_id="U1", client_state=SECRET,
        lifecycle_notification_url="https://host/api/notifications")
    assert body["changeType"] == "created"
    assert body["resource"] == "users/U1/mailFolders('inbox')/messages"
    assert body["clientState"] == SECRET
    assert body["notificationUrl"].endswith("/notifications")
    assert body["lifecycleNotificationUrl"].endswith("/notifications")
    assert body["expirationDateTime"].endswith("Z")


def test_needs_renewal():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)
    soon = (now + timedelta(minutes=60)).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")
    far = (now + timedelta(minutes=3000)).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")
    assert subscriptions.needs_renewal(soon, now) is True
    assert subscriptions.needs_renewal(far, now) is False
    assert subscriptions.needs_renewal("unparsable", now) is True   # fail-safe
