from __future__ import annotations

from free_video_studio.infrastructure import hardware


def test_inspect_hardware_detects_intel_lspci(monkeypatch, tmp_path):
    def fake_run(cmd, timeout=10.0):
        class R:
            returncode = 0
            stdout = "00:02.0 VGA compatible controller: Intel Corporation Kaby Lake-R GT2 [UHD Graphics 620] (rev 07)\n"
            stderr = ""
        if cmd and cmd[0].endswith("lspci"):
            return R()
        if cmd and "nvidia-smi" in cmd[0]:
            return type("R", (), {"returncode": 1, "stdout": "", "stderr": ""})()
        if cmd and cmd[0].endswith("python3"):
            return type("R", (), {"returncode": 0, "stdout": '{"available":false,"detail":"ModuleNotFoundError","message":"No module named \'torch\'"}\n', "stderr": ""})()
        return type("R", (), {"returncode": 1, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(hardware, "_run", fake_run)
    monkeypatch.setattr(hardware.shutil, "which", lambda name: "/usr/bin/lspci" if name == "lspci" else ("/usr/bin/python3" if name == "python3" else None))
    info = hardware.inspect_hardware(tmp_path)
    assert info.gpu_vendor == "intel"
    assert info.gpu_name and "Intel" in info.gpu_name
    assert info.vram_total_mib is None
    assert info.torch["available"] is False


def test_inspect_hardware_detects_nvidia(monkeypatch, tmp_path):
    def fake_run(cmd, timeout=10.0):
        if "nvidia-smi" in cmd[0]:
            return type("R", (), {"returncode": 0, "stdout": "NVIDIA RTX 3060, 12288, 550.54\n", "stderr": ""})()
        if cmd and cmd[0].endswith("lspci"):
            return type("R", (), {"returncode": 0, "stdout": "01:00.0 VGA compatible controller: NVIDIA Corporation GA106 [GeForce RTX 3060]\n", "stderr": ""})()
        return type("R", (), {"returncode": 0, "stdout": '{"available":true,"version":"2.4.0","cuda_available":true,"cuda_version":"12.4","hip_version":null,"mps_available":false}\n', "stderr": ""})()

    monkeypatch.setattr(hardware, "_run", fake_run)
    monkeypatch.setattr(hardware.shutil, "which", lambda name: f"/usr/bin/{name}")
    info = hardware.inspect_hardware(tmp_path)
    assert info.gpu_vendor == "nvidia"
    assert info.vram_total_mib == 12288
    assert info.torch["cuda_available"] is True
