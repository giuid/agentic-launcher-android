[app]
title = Agentic Launcher
package.name = agenticlauncher
package.domain = org.agenticai

# Versione app
version = 0.1.0

# Entry point
source.dir = .
source.main = main.py
source.include_exts = py,kv,json,gguf,task,so

# Includi il modello GGUF e le librerie native
source.include_patterns =
    assets/*.gguf,
    assets/*.task,
    assets/libllama.so

# Escludi file non necessari per ridurre dimensione APK
source.exclude_patterns =
    tests/*,
    docs/*,
    *.pyc,
    __pycache__/*,
    .git/*,
    recipes/*

# ─── Dipendenze Python ─────────────────────────────────────────────────────
# NOTA: llama-cpp-python NON è nella lista perché viene compilato
# tramite la recipe personalizzata in ./recipes/llama_cpp_python/
requirements =
    python3,
    kivy==2.3.0,
    kivymd==1.2.0,
    pyjnius==1.6.1,
    certifi,
    charset-normalizer,
    requests,
    pillow

# Recipe personalizzata per llama-cpp
p4a.local_recipes = ./recipes

# ─── Android SDK/NDK ────────────────────────────────────────────────────────
# Usa NDK r25c+ per supporto C++17 richiesto da llama.cpp
android.ndk = 25c
android.sdk = 33
android.api = 33
android.minapi = 28          # Android 9.0+ (Pie) per Vulkan support stabile

# Architettura target: arm64-v8a OBBLIGATORIA per SIMD/Vulkan
# Rimuovi armeabi-v7a se vuoi APK più piccolo (a costo di compatibilità)
android.arch = arm64-v8a

# ─── Permessi Android ───────────────────────────────────────────────────────
android.permissions =
    # Rete: SOLO per download iniziale del modello
    android.permission.INTERNET,
    android.permission.ACCESS_NETWORK_STATE,
    # Storage: per salvare il file .gguf scaricato
    android.permission.READ_EXTERNAL_STORAGE,
    android.permission.WRITE_EXTERNAL_STORAGE,
    # Volume/Audio
    android.permission.MODIFY_AUDIO_SETTINGS,
    # Luminosità e impostazioni di sistema
    android.permission.WRITE_SETTINGS,
    # Bluetooth (Android 12+ usa BLUETOOTH_CONNECT invece di BLUETOOTH_ADMIN)
    android.permission.BLUETOOTH,
    android.permission.BLUETOOTH_ADMIN,
    android.permission.BLUETOOTH_CONNECT,
    android.permission.BLUETOOTH_SCAN,
    # Query app installate (per launch_app)
    android.permission.QUERY_ALL_PACKAGES

# ─── Manifest extra ─────────────────────────────────────────────────────────
# Necesssario per WRITE_SETTINGS su Android 6+:
# L'app deve aprire il pannello Settings > Modifica impostazioni di sistema
android.manifest.application =
    android:requestLegacyExternalStorage="true"

# ─── Librerie native (.so) ──────────────────────────────────────────────────
# Se usi una libllama.so pre-compilata (ARM64), aggiungila qui.
# Buildozer la copia in lib/arm64-v8a/ dell'APK.
# Decommenta se hai il file pre-compilato:
# android.add_libs_arm64_v8a = assets/libllama.so

# Per Vulkan: aggiungi la libreria Vulkan loader (già presente su Android 8+)
# android.add_libs_arm64_v8a = path/to/libvulkan.so

# ─── Gradle/Build ───────────────────────────────────────────────────────────
android.gradle_dependencies =
    com.android.support:appcompat-v7:28.0.0

# Build tools version
android.build_tools = 34.0.0

# Usa CMake per compilare le recipe C/C++
# (richiesto da llama-cpp-python)
android.cmake_version = 3.22.1

# ─── Features dichiarate nel Manifest ───────────────────────────────────────
# Dichiara che Vulkan è OPZIONALE (l'app funziona anche senza GPU)
android.manifest.features = android.hardware.vulkan.level;required=false;version=0x00010000

# ─── Debug / Release ────────────────────────────────────────────────────────
[buildozer]
log_level = 2
warn_on_root = 1

# ─── Note per la compilazione Vulkan ────────────────────────────────────────
# Per abilitare il backend GPU Vulkan in llama.cpp, aggiungi prima della build:
#
#   export LLAMA_VULKAN=1
#   buildozer android debug
#
# L'header vulkan.h si trova nel NDK:
#   $ANDROID_NDK/sysroot/usr/include/vulkan/vulkan.h
#
# Assicurati che il tuo telefono supporti Vulkan 1.1+:
#   adb shell getprop ro.hardware.vulkan
#
# Se il dispositivo non supporta Vulkan, il modello girerà in CPU mode
# con OpenMP multi-thread (4 thread di default, modificabile in main.py).
