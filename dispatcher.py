"""
dispatcher.py — Router JSON → Azioni Android

Legge il dict prodotto da ai_engine.py e chiama la funzione giusta
in android_bridge.py. Punto centrale di validazione e logging.
"""

import logging
from typing import Callable, Optional
from android_bridge import AndroidBridge

logger = logging.getLogger(__name__)


class ActionDispatcher:
    """
    Mappa le azioni JSON prodotte dal modello alle funzioni Android reali.

    Esempio input:
        {"action": "SET_VOLUME", "stream": "music", "level": 5}
    Esempio output:
        "✓ Volume 'music' impostato a 5"
    """

    def __init__(self, bridge: Optional[AndroidBridge] = None):
        self.bridge = bridge or AndroidBridge()
        self._history: list[dict] = []

    def dispatch(
        self,
        action_dict: dict,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Esegue l'azione descritta nel dict JSON.

        Args:
            action_dict: Dict con chiave "action" e parametri
            on_log:      Callback per inviare messaggi di log alla UI

        Returns:
            Messaggio di risultato (stringa)
        """
        action = action_dict.get("action", "UNKNOWN").upper()

        def log(msg: str):
            logger.info(msg)
            if on_log:
                on_log(msg)

        log(f"[DISPATCH] Azione ricevuta: {action_dict}")

        # ---------------------------------------------------------------
        # Routing
        # ---------------------------------------------------------------
        if action == "HOME":
            result = self.bridge.press_home()

        elif action == "LAUNCH_APP":
            package = action_dict.get("package", "")
            if not package:
                result = "✗ 'package' mancante per LAUNCH_APP"
            else:
                result = self.bridge.launch_app(package)

        elif action == "SET_VOLUME":
            stream = action_dict.get("stream", "music")
            level = action_dict.get("level", 7)
            result = self.bridge.set_volume(stream=stream, level=level)

        elif action == "SET_BRIGHTNESS":
            level = action_dict.get("level", 128)
            result = self.bridge.set_brightness(level)

        elif action == "SET_WIFI":
            state = action_dict.get("state", "on")
            result = self.bridge.set_wifi(state)

        elif action == "SET_BLUETOOTH":
            state = action_dict.get("state", "on")
            result = self.bridge.set_bluetooth(state)

        elif action == "OPEN_SETTINGS":
            panel = action_dict.get("panel", "main")
            result = self.bridge.open_settings(panel)

        elif action == "UNKNOWN":
            reason = action_dict.get("reason", "Richiesta non compresa")
            result = f"ℹ Non eseguito: {reason}"

        else:
            result = f"✗ Azione non riconosciuta: {action}"

        log(f"[DISPATCH] Risultato: {result}")

        # Salva in storico
        self._history.append({
            "input": action_dict,
            "result": result,
        })

        return result

    def get_history(self) -> list[dict]:
        return self._history.copy()

    def clear_history(self):
        self._history.clear()
