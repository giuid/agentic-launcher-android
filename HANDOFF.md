# Agentic Launcher - Project Handoff

## Project Overview
This project is an Android "Agentic Launcher" built with Python (KivyMD). It uses a local LLM (GGUF format via `llama-cpp-python`) to execute system actions on Android based on natural language commands.

## Current Architecture
- **`main.py`**: KivyMD UI with a real-time log that streams AI "thought" tokens.
- **`ai_engine.py`**: Manages the `llama-cpp-python` instance. Uses GBNF grammars to force outputs into valid JSON.
- **`android_bridge.py`**: Uses `pyjnius` to bridge Python to Android Java APIs (AudioManager, Intent, etc.). Includes a desktop simulation mode.
- **`dispatcher.py`**: Maps AI JSON actions (e.g., `{"action": "SET_VOLUME"}`) to bridge functions.
- **`buildozer.spec` & `recipes/`**: Contains the configuration and a custom recipe to compile `llama-cpp-python` with Android NDK (ready for arm64-v8a and optional Vulkan support).

## Tech Stack
- **UI**: KivyMD (Material Design 3)
- **AI**: llama-cpp-python (GGUF)
- **Bridge**: pyjnius
- **Build**: Buildozer (p4a)

## Setup for the Next Agent
1. **Model**: Download a GGUF model (e.g., Gemma-3-1B) and put it in `assets/model.gguf`.
2. **Environment**: Use `requirements.txt` for desktop testing. For Android, you need a Linux environment with Buildozer.
3. **GPU**: To enable Vulkan on Android, set `export LLAMA_VULKAN=1` before building with Buildozer.

## Planned Features / Missing Tasks
- [ ] **Runtime Permissions**: Add a check for `WRITE_SETTINGS` permission and redirect the user to the Android settings page if missing.
- [ ] **Auto-Download**: Implement a logic to download the GGUF model from Hugging Face directly within the app if `model.gguf` is missing.
- [ ] **Accessibility Service**: (Advanced) Implement an Accessibility Service via `pyjnius` to read the current screen context more accurately.
- [ ] **Voice Activation**: Integrate Android's `SpeechRecognizer` for voice commands.

## How to continue
1. Read the `README.md` for build instructions.
2. Check `android_bridge.py` to add more system actions (e.g., Do Not Disturb, Screen Timeout).
3. Refine the `SYSTEM_PROMPT` in `ai_engine.py` for better instruction following.
