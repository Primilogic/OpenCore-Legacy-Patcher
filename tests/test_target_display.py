"""Run with python3 -m unittest discover -s tests. Never load a job or alter an EFI."""
import copy
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "opencore_legacy_patcher/support"))
import target_display as t


class TDMBootTests(unittest.TestCase):
    def setUp(self):
        self.c = SimpleNamespace(computer=SimpleNamespace(real_model=t.MODEL),
                                 detected_os=24, custom_model=None, disable_tb=False,
                                 enable_target_display=True)
        self.efi = plistlib.loads((ROOT / "payloads/Config/config.plist").read_bytes())
        self.args = self.efi["NVRAM"]["Add"][t.APPLE_GUID]

    def test_only_one_argument(self):
        expected = copy.deepcopy(self.efi)
        expected["NVRAM"]["Add"][t.APPLE_GUID]["boot-args"] += " tbdp=2"
        t.configure(self.efi, self.c, t.MODEL)
        t.configure(self.efi, self.c, t.MODEL)
        self.assertEqual(self.efi, expected)

    def test_ignored(self):
        original = copy.deepcopy(self.efi)
        for key, value in [("enable_target_display", False), ("custom_model", t.MODEL),
                           ("disable_tb", True), ("detected_os", 23), ("detected_os", 25),
                           ("computer", SimpleNamespace(real_model="iMac14,2"))]:
            c = copy.copy(self.c)
            setattr(c, key, value)
            t.configure(self.efi, c, t.MODEL)
            self.assertEqual(self.efi, original)
        t.configure(self.efi, self.c, "iMac14,2")
        self.assertEqual(self.efi, original)

    def test_conflict(self):
        for bad in ["tbdp=1", "tbdp=2 tbdp=2", "tbdp"]:
            self.args["boot-args"] = bad
            with self.assertRaises(ValueError):
                t.configure(self.efi, self.c, t.MODEL)
            self.assertEqual(self.args["boot-args"], bad)

    def test_missing_delete(self):
        self.efi["NVRAM"]["Delete"][t.APPLE_GUID].remove("boot-args")
        with self.assertRaises(ValueError):
            t.configure(self.efi, self.c, t.MODEL)


class TDMServices(unittest.TestCase):
    def test_receiver(self):
        config = t.receiver_plist()
        self.assertEqual(config["Label"], "com.apple.dpd")
        self.assertEqual(config["ProgramArguments"][:2], ["/usr/bin/sandbox-exec", "-f"])
        self.assertNotIn("dpaudiothru", str(config))
        self.assertEqual(t.hashlib.sha256(t.PROFILE).hexdigest(),
                         "91c4a1d1f44007154208d8248daec5c14f642f40beb4af9da380be725fae122b")

    def test_foreign_job(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "job.plist"
            path.write_bytes(b"other")
            with patch.object(t, "audio_paths", return_value=(Path(td)/"app", path)), patch.object(t, "run") as call:
                with self.assertRaises(ValueError):
                    t.audio_login(False)
                call.assert_not_called()
                self.assertEqual(path.read_bytes(), b"other")

    def test_login_scope(self):
        app = Path("/example/TDM Audio.app")
        info = plistlib.loads(t.audio_job(app))
        self.assertEqual(info["LimitLoadToSessionType"], "Aqua")
        self.assertEqual(info["ProgramArguments"], ["/usr/bin/open", "-gj", str(app)])
        self.assertFalse(info.get("KeepAlive", False))

    def test_fresh_receiver_checks_before_privilege(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)/"dpd"
            f.write_bytes(b"x"*210464)
            with patch.object(t, "VIDEO_PLIST", Path(td)/"service"), patch.object(t, "VIDEO_ROOT", Path(td)/"none"), \
                 patch.object(t, "video_status", return_value=dict.fromkeys(
                     ["Boot argument", "Compatible output", "Receiver hardware"], True)), patch.object(t, "run") as call:
                with self.assertRaises(ValueError):
                    t.install_video(f)
                call.assert_not_called()
