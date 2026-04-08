"""
main.py — UI Principale KivyMD per Agentic Launcher

Stack:
  - KivyMD per i componenti Material Design
  - Threading per non bloccare la UI durante l'inferenza
  - Clock.schedule_once per aggiornare la UI dal thread AI in modo sicuro

Layout:
  ┌──────────────────────────────────────┐
  │  🤖 Agentic Launcher                 │  ← TopAppBar
  ├──────────────────────────────────────┤
  │  [ScrollView — Log in tempo reale]   │  ← Pensiero del modello + risultati
  │                                      │
  ├──────────────────────────────────────┤
  │  [=========== Thinking... =========] │  ← ProgressBar (visibile durante inferenza)
  ├──────────────────────────────────────┤
  │  [ Scrivi un comando...       ] [▶]  │  ← Input + Tasto Esegui
  └──────────────────────────────────────┘
"""

import threading
from pathlib import Path

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.uix.scrollview import ScrollView

from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton, MDRaisedButton
from kivymd.uix.label import MDLabel
from kivymd.uix.progressbar import MDProgressBar
from kivymd.uix.screen import MDScreen
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar

from ai_engine import AIEngine
from dispatcher import ActionDispatcher

# ---------------------------------------------------------------------------
# Configurazione — modifica questi path se necessario
# ---------------------------------------------------------------------------
# Su Android il path sarà tipo: /data/user/0/<package>/files/assets/model.gguf
MODEL_PATH = str(Path(__file__).parent / "assets" / "model.gguf")

# Layers GPU (Vulkan/OpenCL): 0 = CPU only, -1 = tutti sulla GPU
# Inizia con 0 e aumenta se hai problemi di memoria
N_GPU_LAYERS = 0

# Thread CPU: regola in base al SoC (es. Snapdragon 8 Gen 2 → 4-6 thread)
N_CPU_THREADS = 4

# ---------------------------------------------------------------------------
# KV Language — definisce il layout dichiarativo
# ---------------------------------------------------------------------------
KV = """
<LogLine>:
    size_hint_y: None
    height: self.texture_size[1] + dp(8)
    padding: dp(4)
    text_color: app.log_color_map.get(self.log_type, app.theme_cls.text_color)
    font_size: "13sp"
    markup: True
    halign: "left"
    text_size: self.width, None

<MainLayout>:
    orientation: "vertical"
    md_bg_color: app.theme_cls.bg_darkest

    MDTopAppBar:
        id: toolbar
        title: "🤖 Agentic Launcher"
        elevation: 4
        pos_hint: {"top": 1}
        right_action_items:
            [["trash-can-outline", lambda x: app.clear_log(), "Pulisci log"]]

    MDBoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)

        # ── Log area ──────────────────────────────────────────────
        MDCard:
            id: log_card
            elevation: 2
            radius: [dp(12)]
            size_hint_y: 1
            md_bg_color: app.theme_cls.bg_dark

            ScrollView:
                id: log_scroll
                do_scroll_x: False

                MDBoxLayout:
                    id: log_box
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height
                    padding: dp(8)
                    spacing: dp(2)

        # ── Progress bar (nascosta di default) ────────────────────
        MDProgressBar:
            id: progress_bar
            value: 0
            type: "indeterminate"
            opacity: 0         # Visibile solo durante inferenza

        # ── Input row ─────────────────────────────────────────────
        MDBoxLayout:
            orientation: "horizontal"
            size_hint_y: None
            height: dp(56)
            spacing: dp(8)

            MDTextField:
                id: user_input
                hint_text: "Scrivi un comando... (es. 'abbassa il volume')"
                mode: "round"
                size_hint_x: 1
                on_text_validate: app.on_execute()

            MDIconButton:
                id: execute_btn
                icon: "send"
                theme_icon_color: "Custom"
                icon_color: app.theme_cls.primary_color
                on_release: app.on_execute()
                disabled: False

        # ── Model status label ────────────────────────────────────
        MDLabel:
            id: status_label
            text: "Caricamento modello in corso..."
            halign: "center"
            font_style: "Caption"
            size_hint_y: None
            height: dp(20)
            theme_text_color: "Secondary"
"""


class LogLine(MDLabel):
    """Label specializzata per le righe del log con colori per tipo."""

    def __init__(self, text, log_type="info", **kwargs):
        super().__init__(text=text, **kwargs)
        self.log_type = log_type


class MainLayout(MDBoxLayout):
    pass


# ---------------------------------------------------------------------------
# App principale
# ---------------------------------------------------------------------------
class AgenticLauncherApp(MDApp):

    def build(self):
        # Tema scuro Material Design 3
        self.theme_cls.theme_style = "Dark"
        self.theme_cls.primary_palette = "DeepPurple"
        self.theme_cls.material_style = "M3"

        # Mappa colori per i tipi di log
        self.log_color_map = {
            "info":    (0.7, 0.7, 0.7, 1),    # Grigio
            "think":   (0.5, 0.8, 1.0, 1),    # Azzurro — token del modello
            "action":  (0.5, 1.0, 0.6, 1),    # Verde — azione eseguita
            "error":   (1.0, 0.4, 0.4, 1),    # Rosso — errori
            "system":  (1.0, 0.8, 0.3, 1),    # Giallo — messaggi di sistema
        }

        Builder.load_string(KV)

        self.engine = AIEngine(
            model_path=MODEL_PATH,
            n_gpu_layers=N_GPU_LAYERS,
            n_threads=N_CPU_THREADS,
            verbose=False,
        )
        self.dispatcher = ActionDispatcher()

        self._inferring = False  # Flag anti-doppio-click

        layout = MainLayout()
        return layout

    def on_start(self):
        """Carica il modello in background non appena l'app è pronta."""
        threading.Thread(target=self._load_model, daemon=True).start()

    # -----------------------------------------------------------------------
    # Caricamento modello (thread background)
    # -----------------------------------------------------------------------
    def _load_model(self):
        def _progress(msg):
            Clock.schedule_once(lambda dt: self._append_log(msg, "system"))

        try:
            self.engine.load(on_progress=_progress)
            Clock.schedule_once(lambda dt: self._set_ready(True))
        except FileNotFoundError as e:
            err = str(e)
            Clock.schedule_once(lambda dt: self._append_log(err, "error"))
            Clock.schedule_once(lambda dt: self._set_ready(False))
        except Exception as e:
            Clock.schedule_once(
                lambda dt: self._append_log(f"[ERRORE CARICAMENTO] {e}", "error")
            )
            Clock.schedule_once(lambda dt: self._set_ready(False))

    def _set_ready(self, ok: bool):
        status = self.root.ids.status_label
        btn = self.root.ids.execute_btn
        if ok:
            status.text = "✓ Modello pronto — inserisci un comando"
            btn.disabled = False
        else:
            status.text = "✗ Modello non caricato — vedi log per dettagli"
            btn.disabled = True

    # -----------------------------------------------------------------------
    # Esecuzione comando (chiamata dal bottone o da Enter)
    # -----------------------------------------------------------------------
    def on_execute(self):
        if self._inferring:
            return

        user_input_widget = self.root.ids.user_input
        user_text = user_input_widget.text.strip()

        if not user_text:
            return

        if not self.engine.is_loaded():
            self._append_log("⚠ Modello non ancora caricato, attendi...", "error")
            return

        # Pulisce l'input e blocca il bottone
        user_input_widget.text = ""
        self._set_inferring(True)
        self._append_log(f"👤 {user_text}", "info")
        self._append_log("🤖 ", "think")  # Placeholder per streaming

        # Avvia inferenza in thread separato
        threading.Thread(
            target=self._run_inference,
            args=(user_text,),
            daemon=True,
        ).start()

    def _run_inference(self, user_text: str):
        """Esegue l'inferenza e aggiorna la UI tramite Clock."""
        token_buffer = []

        def on_token(token: str):
            """Chiamato per ogni token generato (streaming)."""
            token_buffer.append(token)
            Clock.schedule_once(
                lambda dt: self._update_think_line("".join(token_buffer))
            )

        try:
            action_dict = self.engine.generate_action(
                user_prompt=user_text,
                screen_context=self._get_screen_context(),
                on_token=on_token,
            )

            # Esegui azione
            result = self.dispatcher.dispatch(action_dict)

            def _finalize(dt):
                self._append_log(f"⚡ {result}", "action")
                self._set_inferring(False)

            Clock.schedule_once(_finalize)

        except Exception as e:
            Clock.schedule_once(
                lambda dt: self._append_log(f"[ERRORE] {e}", "error")
            )
            Clock.schedule_once(lambda dt: self._set_inferring(False))

    def _get_screen_context(self) -> str:
        """
        Ritorna il contesto corrente dello schermo.
        Su Android potremmo usare AccessibilityService per ottenere
        l'app in primo piano — per ora usiamo un placeholder.
        """
        return "Agentic Launcher app is in foreground"

    # -----------------------------------------------------------------------
    # Helpers UI — tutti chiamati dal main thread via Clock
    # -----------------------------------------------------------------------
    def _set_inferring(self, state: bool):
        self._inferring = state
        progress = self.root.ids.progress_bar
        btn = self.root.ids.execute_btn
        status = self.root.ids.status_label

        progress.opacity = 1 if state else 0
        btn.disabled = state
        status.text = "🔄 Elaborazione in corso..." if state else "✓ Pronto"

    def _append_log(self, text: str, log_type: str = "info"):
        """Aggiunge una riga al log."""
        log_box = self.root.ids.log_box
        log_line = LogLine(text=text, log_type=log_type)
        log_line.log_type = log_type
        log_line.theme_text_color = "Custom"
        log_line.text_color = self.log_color_map.get(log_type, (1, 1, 1, 1))
        log_box.add_widget(log_line)
        self._scroll_to_bottom()

    def _update_think_line(self, full_text: str):
        """Aggiorna l'ultima riga 'think' con il testo in streaming."""
        log_box = self.root.ids.log_box
        if log_box.children:
            last = log_box.children[0]
            if hasattr(last, "log_type") and last.log_type == "think":
                last.text = f"🤖 {full_text}"
                return
        # Se non c'è una riga think, creane una
        self._append_log(f"🤖 {full_text}", "think")

    def _scroll_to_bottom(self):
        """Scrolla automaticamente il log all'ultima riga."""
        scroll = self.root.ids.log_scroll
        Clock.schedule_once(lambda dt: setattr(scroll, "scroll_y", 0), 0.05)

    def clear_log(self):
        """Pulisce il log (tasto cestino nella toolbar)."""
        self.root.ids.log_box.clear_widgets()
        self._append_log("─── Log pulito ───", "system")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    AgenticLauncherApp().run()
