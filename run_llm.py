import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "epms" / "modules" / "weights" / "Qwen2.5-7B-Instruct-Q3_K_M.gguf"


def main():
    load_dotenv(ROOT / ".env", override=True)
    gpu_offload = os.environ.get("EPMS_GPU_OFFLOAD", "0").strip()
    if gpu_offload not in {"0", "1"}:
        print("EPMS_GPU_OFFLOAD must be 0 or 1.", file=sys.stderr)
        return 2

    if gpu_offload == "1":
        import llama_cpp

        if not llama_cpp.llama_supports_gpu_offload():
            print(
                "GPU offloading is unavailable. Install a GPU-enabled llama-cpp-python build "
                "and check that the GPU backend can access your device.",
                file=sys.stderr,
            )
            return 1

    if os.environ.get("CONFIG_FILE"):
        print(
            "CONFIG_FILE overrides the launcher settings; unset it before starting the server.",
            file=sys.stderr,
        )
        return 2

    command = [
        sys.executable, "-m", "llama_cpp.server",
        "--model", str(MODEL),
        "--chat_format", "chatml",
        "--n_gpu_layers", "-1" if gpu_offload == "1" else "0",
        "--port", "8080",
    ]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
