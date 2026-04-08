"""
buildozer_recipe/llama_cpp_python/__init__.py

Recipe personalizzato Buildozer per compilare llama-cpp-python con supporto
Vulkan (GPU) o fallback CPU multi-thread sul target Android arm64-v8a.

Posiziona questo file in:
  <project_root>/recipes/llama_cpp_python/__init__.py
"""

import os
from pythonforandroid.recipe import CythonRecipe, Recipe
from pythonforandroid.toolchain import shprint, current_directory
from os.path import join


class LlamaCppPythonRecipe(Recipe):
    """
    Recipe per llama-cpp-python su Android.

    Compila llama.cpp come libreria condivisa ARM64 con:
      - NEON SIMD ottimizations (sempre attivo su arm64)
      - Vulkan compute (opzionale, se USE_VULKAN=1)
      - OpenMP multi-thread (per parallelismo CPU)
    """

    name = "llama_cpp_python"
    version = "0.2.90"
    url = (
        "https://github.com/abetlen/llama-cpp-python/archive/"
        "refs/tags/v{version}.tar.gz"
    )

    depends = ["setuptools", "python3"]
    patches = []  # Aggiungi patch se necessario per future versioni

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)

        ndk = self.ctx.ndk_dir
        api = self.ctx.android_api
        abi = arch.arch  # "arm64-v8a"

        # Toolchain paths
        toolchain = join(ndk, "toolchains", "llvm", "prebuilt", "linux-x86_64")
        clang = join(toolchain, "bin", f"aarch64-linux-android{api}-clang")
        clangpp = join(toolchain, "bin", f"aarch64-linux-android{api}-clang++")

        env["CC"] = clang
        env["CXX"] = clangpp
        env["AR"] = join(toolchain, "bin", "llvm-ar")
        env["RANLIB"] = join(toolchain, "bin", "llvm-ranlib")

        # Flag di compilazione ottimizzati per arm64
        cmake_args = [
            f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
            f"-DANDROID_ABI={abi}",
            f"-DANDROID_PLATFORM=android-{api}",
            "-DANDROID_STL=c++_shared",
            "-DLLAMA_BUILD_TESTS=OFF",
            "-DLLAMA_BUILD_EXAMPLES=OFF",
            # NEON: attivo di default su arm64, accelera BLAS operations
            "-DLLAMA_NATIVE=OFF",  # Non usare -march=native (cross-compile)
            # Multi-thread via OpenMP
            "-DLLAMA_OPENMP=ON",
            # Modalità GPU:
            # Vulkan (abbastanza universale, Snapdragon/Mali/Exynos):
            "-DLLAMA_VULKAN=OFF",          # Cambia a ON se vuoi Vulkan
            # OpenCL (meno efficiente, ma più compatibile legacy):
            "-DLLAMA_OPENCL=OFF",          # Cambia a ON se vuoi OpenCL
        ]

        # Attiva Vulkan se richiesto dalla variabile d'ambiente
        if os.environ.get("LLAMA_VULKAN", "0") == "1":
            cmake_args = [
                a.replace("-DLLAMA_VULKAN=OFF", "-DLLAMA_VULKAN=ON")
                for a in cmake_args
            ]
            env["LLAMA_VULKAN"] = "1"

        env["CMAKE_ARGS"] = " ".join(cmake_args)

        return env

    def build_arch(self, arch):
        env = self.get_recipe_env(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            shprint(
                self.ctx.python_recipe.python_exe,
                "-m", "pip", "install",
                "--no-build-isolation",
                f"llama-cpp-python=={self.version}",
                _env=env,
            )


recipe = LlamaCppPythonRecipe()
