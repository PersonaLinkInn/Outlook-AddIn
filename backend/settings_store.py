"""Server-seitige Ablage der Schreibstil-Einstellungen (L2-Grundlage).

Das Add-in spiegelt Stilprofil + Signatur des ANGEMELDETEN Nutzers hierher,
damit der (spaeter gated) Hintergrund-Worker Entwuerfe im Stil des Nutzers
erzeugen kann. Gespeichert werden AUSSCHLIESSLICH die eigenen App-Einstellungen
des Nutzers -- kein Kunden-Mailinhalt, EU-resident (Azure Table Storage).

Verbindung IDENTISCH zum Functions-Queue-Trigger / queue_client (das Backend
laeuft als Azure Function; ``AzureWebJobsStorage`` ist dort immer gesetzt):
  1. Connection-String  (Env ``AzureWebJobsStorage``)
  2. Managed Identity   (Env ``AzureWebJobsStorage__accountName``)

Schluessel:  PartitionKey = "user" (fix), RowKey = user_id (OID des Nutzers).
Werte werden gekappt (Datenminimierung). KEIN Secret/Token/Klartext wird
geloggt -- bei Fehlern nur der Exception-TYP.

Lazy import: lokal (pytest/Proofs) wird ``build_settings_store`` nie aufgerufen;
azure-data-tables ist eine reine Deploy-Abhaengigkeit. Fuer Tests/lokal steht
``InMemorySettingsStore`` bereit (kein Azure noetig).
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("backend.settings")

# Kappungsgrenzen -- muessen zu schemas.StyleSettingsRequest passen.
STIL_PROFIL_MAX_CHARS = 6000
SIGNATUR_MAX_CHARS = 1200

# Fixer PartitionKey; RowKey traegt die User-OID.
PARTITION_KEY = "user"

# Default-Tabellenname (Azure Table Storage).
DEFAULT_TABLE_NAME = "stylesettings"

_EMPTY = {"stil_profil": "", "signatur": ""}


def _clean(stil_profil: str, signatur: str) -> tuple[str, str]:
    """Werte auf die Vertragsgrenzen kappen (defensiv, unabhaengig vom Schema)."""
    return ((stil_profil or "")[:STIL_PROFIL_MAX_CHARS],
            (signatur or "")[:SIGNATUR_MAX_CHARS])


class InMemorySettingsStore:
    """Reine In-Memory-Variante fuer Tests/lokal (kein Azure noetig).

    Verhaelt sich wie der Azure-Store: ``get`` liefert leere Defaults, wenn zu
    dem Nutzer nichts abgelegt ist; ``put`` kappt die Werte.
    """

    def __init__(self) -> None:
        self._data: dict[str, dict] = {}

    def get(self, user_id: str) -> dict:
        rec = self._data.get(user_id or "")
        if not rec:
            return dict(_EMPTY)
        return {"stil_profil": rec.get("stil_profil", ""),
                "signatur": rec.get("signatur", "")}

    def put(self, user_id: str, stil_profil: str, signatur: str) -> None:
        sp, sig = _clean(stil_profil, signatur)
        self._data[user_id or ""] = {"stil_profil": sp, "signatur": sig}


class _TableSettingsStore:
    """Azure-Table-Storage-Variante (EU-resident). Wird NUR in Azure gebaut."""

    def __init__(self, table_client) -> None:
        self._table = table_client

    def get(self, user_id: str) -> dict:
        from azure.core.exceptions import ResourceNotFoundError
        try:
            ent = self._table.get_entity(PARTITION_KEY, user_id or "")
        except ResourceNotFoundError:
            return dict(_EMPTY)
        except Exception as e:  # noqa: BLE001 -- nie Secret/Entity-Inhalt loggen
            log.warning("Settings-Store get fehlgeschlagen (%s).", type(e).__name__)
            raise
        return {"stil_profil": ent.get("stil_profil", "") or "",
                "signatur": ent.get("signatur", "") or ""}

    def put(self, user_id: str, stil_profil: str, signatur: str) -> None:
        sp, sig = _clean(stil_profil, signatur)
        entity = {
            "PartitionKey": PARTITION_KEY,
            "RowKey": user_id or "",
            "stil_profil": sp,
            "signatur": sig,
        }
        try:
            self._table.upsert_entity(entity)
        except Exception as e:  # noqa: BLE001 -- nie Secret/Entity-Inhalt loggen
            log.warning("Settings-Store put fehlgeschlagen (%s).", type(e).__name__)
            raise


def build_settings_store(table_name: str = DEFAULT_TABLE_NAME):
    """Baut den Azure-Table-Storage-Store.

    Wirft RuntimeError, wenn kein Storage konfigurierbar ist (kein SDK bzw.
    weder Connection-String noch Managed-Identity-Account gesetzt) -- der
    Aufrufer (create_app) behandelt das (Fallback auf In-Memory + Log).
    """
    try:
        from azure.data.tables import TableServiceClient
    except ImportError as e:
        raise RuntimeError(
            "azure-data-tables fehlt (backend/requirements.txt) -- "
            "Settings-Store (Schreibstil/Signatur) nicht verfuegbar.") from e

    conn = (os.environ.get("AzureWebJobsStorage") or "").strip()
    account = (os.environ.get("AzureWebJobsStorage__accountName") or "").strip()
    if conn:
        svc = TableServiceClient.from_connection_string(conn)
    elif account:
        from azure.identity import DefaultAzureCredential
        svc = TableServiceClient(
            endpoint=f"https://{account}.table.core.windows.net",
            credential=DefaultAzureCredential())
    else:
        raise RuntimeError(
            "Weder AzureWebJobsStorage noch AzureWebJobsStorage__accountName "
            "gesetzt -- Settings-Store nicht konfigurierbar.")

    # Tabelle bei Bedarf anlegen; liefert einen TableClient zurueck.
    table = svc.create_table_if_not_exists(table_name)
    log.info("Settings-Store aktiv (Table '%s').", table_name)
    return _TableSettingsStore(table)
