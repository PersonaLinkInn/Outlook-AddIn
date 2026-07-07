"""Storage-Queue-Anbindung fuer die Webhook-Entkopplung (T9a).

Der /notifications-Webhook legt validierte Items hier ein und quittiert 202
sofort; verarbeitet wird im Queue-Trigger (function_app.notifications_worker).

Verbindung IDENTISCH zum Functions-Queue-Trigger ('AzureWebJobsStorage'):
  1. Connection-String  (Env ``AzureWebJobsStorage``)
  2. Managed Identity   (Env ``AzureWebJobsStorage__accountName``)
Nachrichten werden Base64-codiert gesendet -- das ist die Default-Erwartung
des Functions-Queue-Triggers (sonst scheitert dessen Decode).

Lazy imports: lokal (pytest/Proofs) wird dieses Modul nie initialisiert;
azure-storage-queue ist eine reine Deploy-Abhaengigkeit.
"""
from __future__ import annotations

import logging
import os

from .notifications import NOTIFICATIONS_QUEUE_NAME

log = logging.getLogger("backend.queue")


def build_notification_enqueue(queue_name: str = NOTIFICATIONS_QUEUE_NAME):
    """Baut die enqueue-Funktion (str -> None) fuer den Webhook.

    Wirft RuntimeError, wenn kein Queue-Zugang konfigurierbar ist -- der
    Aufrufer (create_app) laesst den Start dann bewusst scheitern (fail-closed):
    ist das Feature scharf, MUSS der entkoppelte Transport stehen, sonst
    entstuenden Graph-Webhook-Timeouts.
    """
    try:
        from azure.storage.queue import QueueClient, TextBase64EncodePolicy
    except ImportError as e:
        raise RuntimeError(
            "azure-storage-queue fehlt (backend/requirements.txt) -- "
            "Queue-Transport fuer /notifications nicht verfuegbar.") from e

    conn = (os.environ.get("AzureWebJobsStorage") or "").strip()
    account = (os.environ.get("AzureWebJobsStorage__accountName") or "").strip()
    if conn:
        qc = QueueClient.from_connection_string(
            conn, queue_name, message_encode_policy=TextBase64EncodePolicy())
    elif account:
        from azure.identity import DefaultAzureCredential
        qc = QueueClient(
            account_url=f"https://{account}.queue.core.windows.net",
            queue_name=queue_name,
            credential=DefaultAzureCredential(),
            message_encode_policy=TextBase64EncodePolicy())
    else:
        raise RuntimeError(
            "Weder AzureWebJobsStorage noch AzureWebJobsStorage__accountName "
            "gesetzt -- Queue-Transport fuer /notifications nicht konfigurierbar.")

    try:
        qc.create_queue()
    except Exception:  # noqa: BLE001 -- existiert bereits (409) o. ae.
        pass

    def enqueue(message: str) -> None:
        # Inhalt: NUR Metadaten (serialize_notification) -- kein Body/Token/Secret.
        qc.send_message(message)

    log.info("Notification-Queue-Transport aktiv (Queue '%s').", queue_name)
    return enqueue
