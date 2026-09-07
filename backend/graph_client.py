"""graph_client.py -- App-only-Microsoft-Graph-Zugriff fuer die server-seitige
Auto-Kategorisierung (Graph Change Notifications).

TRENNUNG (bewusst):
  * ``GraphClient`` (Protocol) = der schmale Vertrag, den die Verarbeitungs-
    Pipeline (backend/notifications.py) braucht. In Tests wird ein Fake injiziert
    -> die Pipeline ist ohne Netz/Token beweisbar.
  * ``AppOnlyGraphClient`` = die ECHTE Implementierung (Application-Permissions,
    Client-Credentials via Managed Identity). Sie wird lokal/in Tests NIE
    instanziiert; der reale Pfad ist Deploy-/Consent-gated (siehe
    docs/Auto-Kategorisierung-ServerSide-Status.md).

SICHERHEIT/DSGVO:
  * Das Graph-Token wird NIE geloggt (auch nicht bei Fehlern -- nur Statuscode/Typ).
  * KEIN Mail-Inhalt wird geloggt oder persistiert; ``get_message`` gibt den Body
    NUR transient an die Verarbeitung zurueck (die ihn an /categorize reicht und
    danach verwirft).
  * Application-Permissions (Mail.Read, Mail.ReadWrite, MailboxSettings.ReadWrite)
    minimal halten; per Application Access Policy auf Pilot-Postfaecher einschraenken
    (Runbook: graph/Subscription-Runbook.md).
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

log = logging.getLogger("backend.graph")

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"


class GraphClient(Protocol):
    """Schmaler Vertrag fuer die Verarbeitungs-Pipeline. Alle Methoden sind
    idempotenzfreundlich formuliert; Implementierungen duerfen KEINEN Mail-Inhalt
    loggen/persistieren."""

    def get_message(self, user_id: str, message_id: str) -> dict:
        """Laedt Betreff/Absender/Body/Kategorien/conversationId EINER Nachricht.
        Rueckgabe (normalisiert): {betreff, von, body, categories: list[str],
        conversationId}. Body wird NUR transient zurueckgegeben (nicht speichern)."""
        ...

    def get_master_categories(self, user_id: str) -> list[str]:
        """displayName-Liste der vorhandenen Outlook-Masterkategorien des Postfachs."""
        ...

    def create_master_categories(self, user_id: str, defs: list[dict]) -> None:
        """Legt fehlende Masterkategorien an. ``defs`` = [{displayName, color}]."""
        ...

    def set_message_categories(self, user_id: str, message_id: str,
                               categories: list[str],
                               etag: str | None = None) -> None:
        """PATCH der categories einer Nachricht (vollstaendige Liste -- der
        Aufrufer stellt sicher, dass manuelle Kategorien enthalten bleiben).
        ``etag`` (T9b): wenn gesetzt, als If-Match senden -> Graph weist den
        PATCH mit 412 ab, falls die Nachricht zwischenzeitlich geaendert wurde
        (Lost-Update-Schutz gegen parallele manuelle Kategorien)."""
        ...

    # --- L2 "Entwurf liegt bereit" (gated) --------------------------------- #
    def create_reply_draft(self, user_id: str, message_id: str) -> str:
        """Legt via Graph ``POST /messages/{id}/createReply`` einen Antwort-
        Entwurf am Thread an (Entwuerfe-Ordner, mit Zitat/conversationId) und
        gibt dessen ``id`` zurueck. KEIN Versand -- nur ein Draft."""
        ...

    def update_draft_body(self, user_id: str, draft_id: str,
                          html_body: str) -> None:
        """Setzt den Body des Entwurfs (PATCH ``/messages/{draftId}`` mit
        contentType=HTML). Der KI-Text ersetzt den leeren createReply-Body."""
        ...

    def thread_has_ai_draft(self, user_id: str, conversation_id: str) -> bool:
        """Idempotenz-Hilfe: True, wenn am Thread (conversationId) bereits ein
        Entwurf existiert (unser frueherer KI-Entwurf ODER eine bereits vom
        Nutzer begonnene Antwort) -> dann KEINEN Zweit-Entwurf anlegen."""
        ...


# --------------------------------------------------------------------------- #
# Echte App-only-Implementierung (Deploy-gated, in Tests NIE instanziiert)
# --------------------------------------------------------------------------- #
class AppOnlyGraphClient:
    """Microsoft Graph mit Application-Permissions (Client-Credentials).

    Das Token beschafft standardmaessig ``DefaultAzureCredential`` (Managed
    Identity der Function-App). Die Managed Identity braucht die Application-
    Graph-Rollen (Admin-Consent) -- das ist eine USER/ADMIN-Aktion und wird nur
    im Runbook vorbereitet, NICHT hier scharf geschaltet.
    """

    def __init__(self, token_provider=None, timeout: int = 30):
        # token_provider: callable() -> str (Bearer-Token). Default: Managed Identity.
        self._token_provider = token_provider or self._default_token_provider
        self._timeout = timeout

    @staticmethod
    def _default_token_provider() -> str:
        # Lazy import: azure-identity ist eine Deploy-Abhaengigkeit; lokal ohne SDK
        # startbar. Das Token wird NICHT geloggt.
        from azure.identity import DefaultAzureCredential
        cred = DefaultAzureCredential()
        return cred.get_token(GRAPH_SCOPE).token

    def _request(self, method: str, url: str, body: dict | None = None,
                 headers: dict | None = None) -> dict:
        token = self._token_provider()
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {token}")  # Token NIE loggen
        req.add_header("Accept", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            # NUR Statuscode loggen -- kein Body (koennte Mail-Inhalt sein), kein Token.
            log.warning("Graph HTTP %s bei %s %s", e.code, method,
                        urllib.parse.urlsplit(url).path)
            raise

    def get_message(self, user_id: str, message_id: str) -> dict:
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
               f"/messages/{urllib.parse.quote(message_id, safe='')}"
               "?$select=subject,from,body,categories,conversationId")
        # Body als TEXT anfordern: die Triage kappt auf 6000 Zeichen -- HTML-Bodys
        # (Newsletter) bestuenden sonst grossteils aus Markup statt Inhalt.
        m = self._request("GET", url,
                          headers={"Prefer": 'outlook.body-content-type="text"'})
        frm = ((m.get("from") or {}).get("emailAddress") or {}).get("address", "")
        return {
            "betreff": m.get("subject", "") or "",
            "von": frm or "",
            "body": ((m.get("body") or {}).get("content", "")) or "",
            "categories": list(m.get("categories") or []),
            "conversationId": m.get("conversationId", "") or "",
            # ETag fuer den If-Match-PATCH (T9b, Lost-Update-Schutz).
            "etag": m.get("@odata.etag", "") or "",
        }

    def get_master_categories(self, user_id: str) -> list[str]:
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
               "/outlook/masterCategories?$select=displayName")
        data = self._request("GET", url)
        return [c.get("displayName", "") for c in data.get("value", [])]

    def create_master_categories(self, user_id: str, defs: list[dict]) -> None:
        base = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
                "/outlook/masterCategories")
        for d in defs:
            try:
                self._request("POST", base,
                              {"displayName": d["displayName"], "color": d["color"]})
            except urllib.error.HTTPError as e:
                # 409: eine parallel verarbeitete Notification hat die Kategorie
                # bereits angelegt -- fuer die Idempotenz-Zusage ist das "schon da",
                # kein Fehler (sonst endet die ganze Mail als skipped_reason=error).
                if e.code != 409:
                    raise

    def set_message_categories(self, user_id: str, message_id: str,
                               categories: list[str],
                               etag: str | None = None) -> None:
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
               f"/messages/{urllib.parse.quote(message_id, safe='')}")
        headers = {"If-Match": etag} if etag else None
        self._request("PATCH", url, {"categories": list(categories)},
                      headers=headers)

    # --- L2 "Entwurf liegt bereit" (gated) --------------------------------- #
    def create_reply_draft(self, user_id: str, message_id: str) -> str:
        """POST /messages/{id}/createReply -> Antwort-Entwurf am Thread. Graph
        legt den Draft im Entwuerfe-Ordner an (inkl. Zitat + conversationId) und
        liefert die Draft-Ressource zurueck; wir geben nur deren ``id`` weiter.
        KEIN Versand (No-Auto-Send bleibt gewahrt)."""
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
               f"/messages/{urllib.parse.quote(message_id, safe='')}/createReply")
        # Leerer Body -> Graph erzeugt den Reply-Rahmen (Zitat); wir PATCHen
        # danach den KI-Text via update_draft_body.
        m = self._request("POST", url, {})
        return str(m.get("id", "") or "")

    def update_draft_body(self, user_id: str, draft_id: str,
                          html_body: str) -> None:
        """PATCH des Entwurfs-Body (contentType=HTML). Ersetzt den leeren
        createReply-Body durch den KI-Text (server-seitig als HTML gewrappt)."""
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}"
               f"/messages/{urllib.parse.quote(draft_id, safe='')}")
        self._request("PATCH", url,
                      {"body": {"contentType": "HTML", "content": html_body}})

    def thread_has_ai_draft(self, user_id: str, conversation_id: str) -> bool:
        """True, wenn am Thread bereits ein Entwurf haengt (isDraft eq true im
        conversationId). Verhindert Doppel-Entwuerfe/Ueberschreiben einer bereits
        vom Nutzer begonnenen Antwort. Body wird NICHT gelesen ($select=id)."""
        if not conversation_id:
            return False
        # OData-$filter-Injection-Schutz: einfache Anfuehrungszeichen im Wert
        # verdoppeln ('' = literales '), damit ein "'" im conversationId nicht aus
        # dem String-Literal ausbricht und die Filterlogik veraendert. quote()
        # allein schuetzt nur gegen URL-Sonderzeichen, nicht gegen OData-Syntax.
        conv_odata = conversation_id.replace("'", "''")
        flt = (f"conversationId eq '{conv_odata}' and isDraft eq true")
        url = (f"{GRAPH_BASE}/users/{urllib.parse.quote(user_id, safe='')}/messages"
               f"?$filter={urllib.parse.quote(flt, safe='')}&$select=id&$top=1")
        data = self._request("GET", url)
        return bool(data.get("value"))
