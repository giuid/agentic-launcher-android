"""
ai_engine.py — Modulo di Inferenza Locale
Usa llama-cpp-python per caricare un modello GGUF e generare azioni JSON.

Compatibilità:
  - CPU multi-thread (default)
  - GPU via Vulkan (se compilato con LLAMA_VULKAN=1)
  - GPU via OpenCL (se compilato con LLAMA_OPENCL=1)
"""

import json
import re
import logging
import threading
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System Prompt — obbliga il modello a rispondere SOLO in JSON valido
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are an Android device controller embedded in an app.
Your ONLY job is to output a single, valid JSON object that maps to a device action.
Do NOT output any text, explanation, markdown, or code block — ONLY JSON.

Available actions (use exactly these "action" keys):
  {"action": "HOME"}
  {"action": "LAUNCH_APP", "package": "<package_name>"}
  {"action": "SET_VOLUME", "stream": "music"|"ring"|"alarm", "level": 0-15}
  {"action": "SET_BRIGHTNESS", "level": 0-255}
  {"action": "SET_WIFI", "state": "on"|"off"}
  {"action": "SET_BLUETOOTH", "state": "on"|"off"}
  {"action": "OPEN_SETTINGS", "panel": "sound"|"display"|"wifi"|"bluetooth"|"main"}
  {"action": "UNKNOWN", "reason": "<why you cannot handle the request>"}

The user's current screen context: {screen_context}
User request: {user_prompt}
"""

# ---------------------------------------------------------------------------
# JSON Grammar (GBNF) — forza llama.cpp a generare solo JSON valido
# Questo elimina allucinazioni di testo fuori dal JSON.
# ---------------------------------------------------------------------------
JSON_GRAMMAR = r"""
root   ::= object
value  ::= object | array | string | number | ("true" | "false" | "null") ws
object ::= "{" ws (string ":" ws value ("," ws string ":" ws value)*)? "}" ws
array  ::= "[" ws (value ("," ws value)*)? "]" ws
string ::= "\"" (
  [^\\"\\x7F\\x00-\\x1F] |
  "\\\\" (["\\\\/bfnrt] | "u" [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F] [0-9a-fA-F])
)* "\"" ws
number ::= ("-"? ([0-9] | [1-9] [0-9]*) ("." [0-9]+)? (([eE] [-+]? [0-9]+))?) ws
ws     ::= ([ \\t\\n] ws)?
"""


class AIEngine:
    """
    Gestisce il ciclo di vita del modello GGUF e l'inferenza.

    Args:
        model_path: Percorso assoluto al file .gguf
        n_gpu_layers: Layer offloaded alla GPU via Vulkan.
                      -1 = tutti (full GPU), 0 = CPU only.
                      Inizia con 0 se hai problemi, aumenta gradualmente.
        n_threads:    Thread CPU per inferenza (default: core fisici del SoC)
        context_size: Lunghezza contesto (token). 2048 è sicuro per telefoni.
        verbose:      Mostra i log di llama.cpp (utile per debug)
    """

    def __init__(
        self,
        model_path: str,
        n_gpu_layers: int = 0,
        n_threads: int = 4,
        context_size: int = 2048,
        verbose: bool = False,
    ):
        self.model_path = Path(model_path)
        self._llm = None
        self._lock = threading.Lock()
        self._n_gpu_layers = n_gpu_layers
        self._n_threads = n_threads
        self._context_size = context_size
        self._verbose = verbose

    def load(self, on_progress: Optional[Callable[[str], None]] = None) -> None:
        """
        Carica il modello in memoria. Chiamare in un thread separato.
        `on_progress`: callback chiamato con messaggi di stato durante il caricamento.
        """
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Modello non trovato: {self.model_path}\n"
                "Scarica un file .gguf e posizionalo in assets/model.gguf"
            )

        if on_progress:
            on_progress(f"[ENGINE] Caricamento modello: {self.model_path.name}...")

        try:
            from llama_cpp import Llama, LlamaGrammar

            self._grammar = LlamaGrammar.from_string(JSON_GRAMMAR)

            self._llm = Llama(
                model_path=str(self.model_path),
                n_gpu_layers=self._n_gpu_layers,
                n_threads=self._n_threads,
                n_ctx=self._context_size,
                verbose=self._verbose,
                # Ottimizzazioni per telefoni con RAM limitata
                use_mmap=True,   # memory-mapped I/O: riduce RAM usata
                use_mlock=False, # Non bloccare in RAM (lascia al kernel)
            )

            if on_progress:
                gpu_info = (
                    f"GPU ({self._n_gpu_layers} layer)"
                    if self._n_gpu_layers != 0
                    else "CPU"
                )
                on_progress(f"[ENGINE] ✓ Modello caricato su {gpu_info}")

        except ImportError:
            raise ImportError(
                "llama-cpp-python non installato. Esegui:\n"
                "  pip install llama-cpp-python\n"
                "Per Vulkan GPU support:\n"
                "  CMAKE_ARGS='-DLLAMA_VULKAN=on' pip install llama-cpp-python"
            )

    def is_loaded(self) -> bool:
        return self._llm is not None

    def generate_action(
        self,
        user_prompt: str,
        screen_context: str = "unknown",
        on_token: Optional[Callable[[str], None]] = None,
        max_tokens: int = 256,
        temperature: float = 0.1,  # Bassa temperatura = risposte più deterministiche
    ) -> dict:
        """
        Genera un'azione JSON dato un prompt utente.

        Args:
            user_prompt:    Comando in linguaggio naturale dell'utente
            screen_context: Contesto schermo corrente (app aperta, ecc.)
            on_token:       Callback per streaming token-by-token (per il log live)
            max_tokens:     Limite token risposta
            temperature:    Temperatura campionamento (0.1 = deterministic)

        Returns:
            dict con chiave "action" e parametri specifici per l'azione.
        """
        if not self.is_loaded():
            raise RuntimeError("Modello non caricato. Chiama load() prima.")

        prompt = SYSTEM_PROMPT.format(
            screen_context=screen_context,
            user_prompt=user_prompt,
        )

        # Formato chat standard (funziona con modelli Instruct/Chat)
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_prompt},
        ]

        raw_response = ""

        with self._lock:  # Thread-safe: una richiesta alla volta
            try:
                if on_token:
                    # Modalità streaming: ogni token viene inviato al callback
                    stream = self._llm.create_chat_completion(
                        messages=messages,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        grammar=self._grammar,  # Forza output JSON valido
                        stream=True,
                    )
                    for chunk in stream:
                        delta = chunk["choices"][0].get("delta", {})
                        token = delta.get("content", "")
                        if token:
                            raw_response += token
                            on_token(token)
                else:
                    # Modalità batch: attende risposta completa
                    result = self._llm.create_chat_completion(
                        messages=messages,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        grammar=self._grammar,
                    )
                    raw_response = result["choices"][0]["message"]["content"]

            except Exception as e:
                logger.error(f"Errore inferenza: {e}")
                return {"action": "UNKNOWN", "reason": f"Inference error: {e}"}

        return self._parse_json(raw_response)

    def _parse_json(self, raw: str) -> dict:
        """
        Estrae e parsea il JSON dalla risposta del modello.
        Gestisce casi in cui il modello aggiunge testo fuori dal JSON
        nonostante la grammar (edge case con alcuni modelli).
        """
        raw = raw.strip()

        # Tenta parsing diretto
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        # Fallback: cerca il primo blocco JSON valido nella stringa
        match = re.search(r"\{.*?\}", raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        logger.warning(f"Impossibile parsare JSON dalla risposta: {raw!r}")
        return {"action": "UNKNOWN", "reason": f"Invalid model response: {raw[:100]}"}

    def unload(self) -> None:
        """Libera la memoria del modello (utile per gestire RAM su telefoni)."""
        with self._lock:
            self._llm = None
            import gc
            gc.collect()
