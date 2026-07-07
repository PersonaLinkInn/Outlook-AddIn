"""subscriptions.py -- REINE Builder fuer Microsoft-Graph-Subscriptions
(server-seitige Auto-Kategorisierung eingehender Mails).

Diese Datei erzeugt NUR die Request-Payloads/Parameter fuer das Anlegen und
Erneuern einer Change-Notification-Subscription -- sie ruft KEIN Graph auf und
haelt KEINE Secrets. Das tatsaechliche Anlegen/Renewal ist eine USER/ADMIN/AZURE-
Aktion (Admin-Consent noetig) und im Runbook graph/Subscription-Runbook.md
vorbereitet, NICHT hier scharf geschaltet.

Warum Subscription statt Client-Event? ``OnNewMessageReceived`` existiert NICHT
als zuverlaessiges Client-Event fuer eingehende Mail -> Auto-Kategorisierung geht
nur server-seitig ueber Graph Change Notifications.

clientState: das Secret liegt im Key Vault (nicht hier). Der Aufrufer reicht es
als Parameter herein und legt es NIE im Code/Log ab.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# Graph erlaubt fuer Message-Resourcen max. ~4230 Minuten (knapp unter 3 Tage)
# Subscription-Laufzeit. Wir bleiben mit Puffer darunter und erneuern per Timer.
MAX_MESSAGE_EXPIRATION_MINUTES = 4230
DEFAULT_EXPIRATION_MINUTES = 4000       # < Maximum, mit Sicherheitspuffer
# Renewal ausloesen, wenn die Restlaufzeit unter diese Schwelle faellt (Timer-Job).
RENEW_WHEN_REMAINING_MINUTES = 720      # 12 h Vorlauf


def inbox_resource(user_id: str) -> str:
    """Resource-Pfad fuer NEUE Nachrichten im Posteingang EINES Pilot-Postfachs.
    Application-Permissions adressieren das Postfach explizit ueber /users/{id}."""
    return f"users/{user_id}/mailFolders('inbox')/messages"


def compute_expiration(now: datetime | None = None,
                       minutes: int = DEFAULT_EXPIRATION_MINUTES) -> str:
    """Berechnet ein Graph-konformes expirationDateTime (ISO-8601, UTC, 'Z').
    Wird auf das erlaubte Maximum geklemmt."""
    now = now or datetime.now(timezone.utc)
    minutes = min(minutes, MAX_MESSAGE_EXPIRATION_MINUTES)
    exp = now + timedelta(minutes=minutes)
    # Graph erwartet 'YYYY-MM-DDTHH:MM:SS.fffffffZ'; Millisekunden genuegen.
    return exp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.0000000Z")


def build_subscription(*, notification_url: str, user_id: str, client_state: str,
                       change_type: str = "created",
                       lifecycle_notification_url: str | None = None,
                       now: datetime | None = None,
                       minutes: int = DEFAULT_EXPIRATION_MINUTES) -> dict:
    """Baut den POST-Body fuer ``POST /subscriptions`` (neue Inbox-Subscription).

    ``client_state`` = Secret aus dem Key Vault; Graph sendet es bei jeder
    Notification zurueck -> unser Webhook prueft es. ``notification_url`` = die
    oeffentliche EU-Webhook-Route (…/api/notifications).
    """
    body = {
        "changeType": change_type,
        "notificationUrl": notification_url,
        "resource": inbox_resource(user_id),
        "expirationDateTime": compute_expiration(now, minutes),
        "clientState": client_state,      # NIE loggen
    }
    if lifecycle_notification_url:
        # Empfohlen: Graph informiert hierueber ueber Reauthorization/Ablauf.
        body["lifecycleNotificationUrl"] = lifecycle_notification_url
    return body


def build_renewal(now: datetime | None = None,
                  minutes: int = DEFAULT_EXPIRATION_MINUTES) -> dict:
    """Baut den PATCH-Body fuer ``PATCH /subscriptions/{id}`` (Renewal): setzt nur
    ein neues expirationDateTime. clientState/Resource bleiben unveraendert."""
    return {"expirationDateTime": compute_expiration(now, minutes)}


def needs_renewal(expiration_iso: str, now: datetime | None = None,
                  threshold_minutes: int = RENEW_WHEN_REMAINING_MINUTES) -> bool:
    """True, wenn die Subscription innerhalb der Vorlaufschwelle ablaeuft (der
    Timer-Job ruft dies je Subscription auf und erneuert bei True)."""
    now = now or datetime.now(timezone.utc)
    try:
        exp = datetime.fromisoformat(expiration_iso.replace("Z", "+00:00"))
    except ValueError:
        return True   # unparsbar -> sicherheitshalber erneuern
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    remaining = (exp - now).total_seconds() / 60.0
    return remaining <= threshold_minutes
