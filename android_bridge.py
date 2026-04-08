"""
android_bridge.py — Bridge Python → Android (pyjnius)
Azioni reali sul sistema Android tramite le classi Java.

Tutte le funzioni hanno un fallback per desktop (sviluppo/test fuori da Android).
"""

import logging
import platform

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Rilevamento ambiente: Android vs Desktop
# ---------------------------------------------------------------------------
IS_ANDROID = platform.system() == "Linux" and "ANDROID_ROOT" in __import__("os").environ


def _get_android_classes():
    """
    Importa le classi Java Android tramite pyjnius.
    Chiamato solo quando IS_ANDROID è True.
    """
    from jnius import autoclass, cast

    Context = autoclass("android.content.Context")
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    AudioManager = autoclass("android.media.AudioManager")
    Settings = autoclass("android.provider.Settings")
    BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
    WifiManager = autoclass("android.net.wifi.WifiManager")
    KeyEvent = autoclass("android.view.KeyEvent")
    KeyCharacterMap = autoclass("android.view.KeyCharacterMap")
    Instrumentation = autoclass("android.app.Instrumentation")

    return {
        "Context": Context,
        "Intent": Intent,
        "Uri": Uri,
        "PythonActivity": PythonActivity,
        "AudioManager": AudioManager,
        "Settings": Settings,
        "BluetoothAdapter": BluetoothAdapter,
        "WifiManager": WifiManager,
        "KeyEvent": KeyEvent,
        "Instrumentation": Instrumentation,
        "cast": cast,
    }


class AndroidBridge:
    """
    Interfaccia unificata per le azioni Android.

    In ambiente desktop simula le azioni e logga cosa farebbe.
    In ambiente Android esegue le chiamate Java reali via pyjnius.
    """

    def __init__(self):
        self._classes = None
        self._activity = None
        self._audio_manager = None

        if IS_ANDROID:
            try:
                self._classes = _get_android_classes()
                self._activity = self._classes["PythonActivity"].mActivity
                self._audio_manager = self._activity.getSystemService(
                    self._classes["Context"].AUDIO_SERVICE
                )
                logger.info("AndroidBridge: Inizializzato in modalità Android")
            except Exception as e:
                logger.error(f"AndroidBridge: Errore inizializzazione pyjnius: {e}")
        else:
            logger.info("AndroidBridge: Modalità Desktop (simulazione)")

    # -----------------------------------------------------------------------
    # press_home() — Torna alla schermata Home
    # -----------------------------------------------------------------------
    def press_home(self) -> str:
        """
        Invia un Intent ACTION_MAIN + CATEGORY_HOME per tornare alla Home.
        Equivale a premere il tasto Home fisico.
        """
        if not IS_ANDROID:
            msg = "[SIMULAZIONE] press_home() → tornerei alla Home"
            logger.info(msg)
            return msg

        try:
            Intent = self._classes["Intent"]
            intent = Intent(Intent.ACTION_MAIN)
            intent.addCategory(Intent.CATEGORY_HOME)
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            self._activity.startActivity(intent)
            return "✓ Tornato alla Home"
        except Exception as e:
            return f"✗ Errore press_home: {e}"

    # -----------------------------------------------------------------------
    # launch_app() — Apre un'app tramite package name
    # -----------------------------------------------------------------------
    def launch_app(self, package_name: str) -> str:
        """
        Lancia un'app tramite il suo package name (es. 'com.spotify.music').
        Usa PackageManager.getLaunchIntentForPackage().

        Args:
            package_name: Package name dell'app da aprire
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] launch_app('{package_name}')"
            logger.info(msg)
            return msg

        try:
            pm = self._activity.getPackageManager()
            launch_intent = pm.getLaunchIntentForPackage(package_name)

            if launch_intent is None:
                return f"✗ App non trovata: {package_name}"

            launch_intent.setFlags(self._classes["Intent"].FLAG_ACTIVITY_NEW_TASK)
            self._activity.startActivity(launch_intent)
            return f"✓ App aperta: {package_name}"
        except Exception as e:
            return f"✗ Errore launch_app({package_name}): {e}"

    # -----------------------------------------------------------------------
    # set_volume() — Imposta il volume
    # -----------------------------------------------------------------------
    def set_volume(self, stream: str = "music", level: int = 7) -> str:
        """
        Imposta il volume di uno stream audio.

        Args:
            stream: 'music' | 'ring' | 'alarm' | 'notification'
            level:  0–15 (scala Android standard per STREAM_MUSIC)
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] set_volume(stream='{stream}', level={level})"
            logger.info(msg)
            return msg

        try:
            AudioManager = self._classes["AudioManager"]

            stream_map = {
                "music": AudioManager.STREAM_MUSIC,
                "ring": AudioManager.STREAM_RING,
                "alarm": AudioManager.STREAM_ALARM,
                "notification": AudioManager.STREAM_NOTIFICATION,
                "voice": AudioManager.STREAM_VOICE_CALL,
            }
            stream_type = stream_map.get(stream.lower(), AudioManager.STREAM_MUSIC)

            # FLAG_SHOW_UI = mostra il popup volume a schermo
            self._audio_manager.setStreamVolume(
                stream_type,
                int(level),
                AudioManager.FLAG_SHOW_UI,
            )
            return f"✓ Volume '{stream}' impostato a {level}"
        except Exception as e:
            return f"✗ Errore set_volume: {e}"

    # -----------------------------------------------------------------------
    # set_brightness() — Imposta la luminosità schermo
    # -----------------------------------------------------------------------
    def set_brightness(self, level: int) -> str:
        """
        Imposta la luminosità del display.

        Args:
            level: 0–255. Richiede permesso WRITE_SETTINGS.
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] set_brightness(level={level})"
            logger.info(msg)
            return msg

        try:
            Settings = self._classes["Settings"]
            cr = self._activity.getContentResolver()

            # Disattiva auto-brightness prima di impostare manuale
            Settings.System.putInt(
                cr,
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL,
            )
            Settings.System.putInt(
                cr,
                Settings.System.SCREEN_BRIGHTNESS,
                max(0, min(255, int(level))),
            )
            return f"✓ Luminosità impostata a {level}/255"
        except Exception as e:
            return f"✗ Errore set_brightness: {e}"

    # -----------------------------------------------------------------------
    # set_bluetooth() — Abilita/Disabilita Bluetooth
    # -----------------------------------------------------------------------
    def set_bluetooth(self, state: str) -> str:
        """
        Abilita o disabilita il Bluetooth.
        ATTENZIONE: su Android 13+ disable() è deprecato, apre il pannello Settings.

        Args:
            state: 'on' | 'off'
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] set_bluetooth(state='{state}')"
            logger.info(msg)
            return msg

        try:
            BluetoothAdapter = self._classes["BluetoothAdapter"]
            adapter = BluetoothAdapter.getDefaultAdapter()

            if adapter is None:
                return "✗ Bluetooth non supportato su questo dispositivo"

            if state.lower() == "on":
                if not adapter.isEnabled():
                    # Su Android 13+ serve intent utente; su ≤12 funziona enable()
                    try:
                        adapter.enable()
                        return "✓ Bluetooth attivato"
                    except Exception:
                        # Fallback: apri pannello impostazioni Bluetooth
                        return self._open_settings_panel("bluetooth")
                return "✓ Bluetooth già attivo"
            else:
                if adapter.isEnabled():
                    try:
                        adapter.disable()
                        return "✓ Bluetooth disattivato"
                    except Exception:
                        return self._open_settings_panel("bluetooth")
                return "✓ Bluetooth già disattivo"
        except Exception as e:
            return f"✗ Errore set_bluetooth: {e}"

    # -----------------------------------------------------------------------
    # set_wifi() — Abilita/Disabilita WiFi
    # -----------------------------------------------------------------------
    def set_wifi(self, state: str) -> str:
        """
        Abilita o disabilita il WiFi.
        Su Android 10+ setWifiEnabled() è deprecato; apre il pannello Settings.
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] set_wifi(state='{state}')"
            logger.info(msg)
            return msg

        # Su Android 10+ non possiamo cambiare WiFi programmaticamente
        # Apriamo direttamente il pannello Settings WiFi
        return self._open_settings_panel("wifi")

    # -----------------------------------------------------------------------
    # open_settings() — Apre un pannello di Settings Android
    # -----------------------------------------------------------------------
    def open_settings(self, panel: str = "main") -> str:
        """
        Apre un pannello delle Impostazioni Android.

        Args:
            panel: 'sound' | 'display' | 'wifi' | 'bluetooth' | 'main'
        """
        if not IS_ANDROID:
            msg = f"[SIMULAZIONE] open_settings(panel='{panel}')"
            logger.info(msg)
            return msg

        return self._open_settings_panel(panel)

    def _open_settings_panel(self, panel: str) -> str:
        """Helper interno per aprire un pannello Settings."""
        try:
            Settings = self._classes["Settings"]
            Intent = self._classes["Intent"]

            action_map = {
                "sound": Settings.ACTION_SOUND_SETTINGS,
                "display": Settings.ACTION_DISPLAY_SETTINGS,
                "wifi": Settings.ACTION_WIFI_SETTINGS,
                "bluetooth": Settings.ACTION_BLUETOOTH_SETTINGS,
                "main": Settings.ACTION_SETTINGS,
            }
            action = action_map.get(panel.lower(), Settings.ACTION_SETTINGS)
            intent = Intent(action)
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            self._activity.startActivity(intent)
            return f"✓ Aperto pannello: {panel}"
        except Exception as e:
            return f"✗ Errore open_settings({panel}): {e}"

    # -----------------------------------------------------------------------
    # set_system_setting() — Entry point generico per impostazioni
    # -----------------------------------------------------------------------
    def set_system_setting(self, setting_name: str, value) -> str:
        """
        Dispatcher generico per impostazioni di sistema.
        Usato dal dispatcher.py come punto d'ingresso unificato.

        Args:
            setting_name: 'volume_music', 'volume_ring', 'brightness', 'wifi', 'bluetooth'
            value:        Valore numerico o 'on'/'off'
        """
        setting_name = setting_name.lower()

        if setting_name.startswith("volume_"):
            stream = setting_name.replace("volume_", "")
            return self.set_volume(stream=stream, level=int(value))
        elif setting_name == "brightness":
            return self.set_brightness(int(value))
        elif setting_name == "wifi":
            return self.set_wifi(str(value))
        elif setting_name == "bluetooth":
            return self.set_bluetooth(str(value))
        else:
            return f"✗ Impostazione sconosciuta: {setting_name}"
