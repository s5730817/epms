import subprocess
import sys
from types import SimpleNamespace

import pytest

import run_llm


@pytest.mark.parametrize("enabled,layers", [(None, "0"), ("0", "0"), ("1", "-1")])
def test_launcher_passes_requested_gpu_layers(monkeypatch, tmp_path, enabled, layers):
    monkeypatch.setattr(run_llm, "ROOT", tmp_path)
    if enabled is None:
        monkeypatch.delenv("EPMS_GPU_OFFLOAD", raising=False)
    else:
        monkeypatch.setenv("EPMS_GPU_OFFLOAD", enabled)
    monkeypatch.delenv("CONFIG_FILE", raising=False)
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        llama_supports_gpu_offload=lambda: True
    ))
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(run_llm.subprocess, "run", run)

    assert run_llm.main() == 0
    command, options = calls[0]
    assert command[command.index("--n_gpu_layers") + 1] == layers
    assert command[1:3] == ["-m", "llama_cpp.server"]
    assert options["cwd"] == tmp_path


def test_launcher_rejects_gpu_without_supported_backend(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(run_llm, "ROOT", tmp_path)
    monkeypatch.setenv("EPMS_GPU_OFFLOAD", "1")
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        llama_supports_gpu_offload=lambda: False
    ))
    monkeypatch.setattr(run_llm.subprocess, "run", lambda *args, **kwargs: pytest.fail("server started"))

    assert run_llm.main() == 1
    assert "GPU offloading is unavailable" in capsys.readouterr().err


def test_launcher_rejects_invalid_flag_and_conflicting_config(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(run_llm, "ROOT", tmp_path)
    monkeypatch.setattr(run_llm.subprocess, "run", lambda *args, **kwargs: pytest.fail("server started"))
    monkeypatch.setenv("EPMS_GPU_OFFLOAD", "invalid")
    assert run_llm.main() == 2
    assert "must be 0 or 1" in capsys.readouterr().err

    monkeypatch.setenv("EPMS_GPU_OFFLOAD", "0")
    monkeypatch.setenv("CONFIG_FILE", "server.json")
    assert run_llm.main() == 2
    assert "CONFIG_FILE overrides" in capsys.readouterr().err


def test_launcher_loads_dotenv_and_propagates_server_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(run_llm, "ROOT", tmp_path)
    monkeypatch.setenv("EPMS_GPU_OFFLOAD", "1")
    monkeypatch.delenv("CONFIG_FILE", raising=False)
    (tmp_path / ".env").write_text("EPMS_GPU_OFFLOAD=0\n", encoding="utf-8")
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.setattr(run_llm.subprocess, "run", run)
    assert run_llm.main() == 7
    assert commands[0][commands[0].index("--n_gpu_layers") + 1] == "0"
