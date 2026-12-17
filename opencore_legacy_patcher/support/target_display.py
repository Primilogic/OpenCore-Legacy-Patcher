"""Experimental iMac14,3 TDM. Building an EFI never installs a service."""
import hashlib
import os
import re
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

MODEL = "iMac14,3"
APPLE_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
AUDIO_ID = "org.oclpcommunity.TDMAudio"
AUDIO_NAME = "TDM Audio.app"
VIDEO_PLIST = Path("/Library/LaunchDaemons/com.apple.dpd.plist")
VIDEO_ROOT = Path("/Library/Application Support/LocalTDM")
DPD_SHA = "cd5f19d7df077ba6d1e034fd59559a59482b2b42597dde537f38720169fc52f1"
PROFILE = b'(version 1) (allow default) (deny mach-lookup (global-name "com.apple.backlightd"))\n'


def supported(constants):
    return (constants.computer.real_model == MODEL and not constants.custom_model
            and constants.detected_os == 24 and not constants.disable_tb)


def configure(config, constants, model):
    """Never override a conflicting user choice or change another target."""
    if not constants.enable_target_display:
        return
    if model != MODEL or not supported(constants):
        return
    nvram = config["NVRAM"]
    add = nvram["Add"][APPLE_GUID]
    args = add["boot-args"]
    selectors = [t for t in args.split() if t.split("=")[0] == "tbdp"]
    if selectors and selectors != ["tbdp=2"]:
        raise ValueError("Conflicting or duplicate tbdp setting. Review the EFI before building.")
    if "boot-args" not in nvram["Delete"].get(APPLE_GUID, []):
        raise ValueError("Target Display Mode expects the OCLP boot-args reset rule.")
    if not selectors:
        add["boot-args"] = (args.rstrip() + " tbdp=2").lstrip()


def run(*args, check=True):
    return subprocess.run(args, capture_output=True, text=True, check=check)


def receiver_plist(root=VIDEO_ROOT):
    return {
        "Label": "com.apple.dpd",
        "ProgramArguments": ["/usr/bin/sandbox-exec", "-f", str(root / "brightness-only.sb"), str(root / "dpd")],
        "KeepAlive": {"AfterInitialDemand": True, "SuccessfulExit": False},
        "ThrottleInterval": 5,
        "LaunchEvents": {"com.apple.iokit.matching": {"com.apple.device-attach": {
            "IOMatchLaunchStream": True, "IONameMatch": "smc-dppt", "IOProviderClass": "IOACPIPlatformDevice",
        }}},
        "MachServices": {"com.apple.dpd": True},
        "POSIXSpawnType": "Adaptive",
    }


def video_status():
    args = run("/usr/sbin/sysctl", "-n", "kern.bootargs").stdout.split()
    sink = run("/usr/sbin/ioreg", "-r", "-c", "AppleThunderboltEDMSink", "-l", "-w0").stdout
    adapter = run("/usr/sbin/ioreg", "-r", "-c", "AppleThunderboltDPOutAdapter", "-d", "1", "-w0").stdout
    job = run("/bin/launchctl", "print", "system/com.apple.dpd", check=False)
    return {
        "Boot argument": [a for a in args if a.startswith("tbdp=")] == ["tbdp=2"],
        "Compatible output": "AppleThunderboltDPOutAdapterGFXPolicy1" in adapter,
        "Receiver hardware": "AppleThunderboltEDMSink" in sink,
        "Scoped brightness profile": VIDEO_PLIST.is_file() and not VIDEO_PLIST.is_symlink()
            and plistlib.loads(VIDEO_PLIST.read_bytes()) == receiver_plist()
            and (VIDEO_ROOT / "brightness-only.sb").is_file(),
        "Video service": job.returncode == 0 and "state = running" in job.stdout and ", dpd" in sink,
    }


def audio_paths():
    return (Path.home() / "Applications" / AUDIO_NAME,
            Path.home() / "Library/LaunchAgents" / (AUDIO_ID + ".plist"))


def audio_job(app):
    return plistlib.dumps({"Label": AUDIO_ID, "RunAtLoad": True,
                           "LimitLoadToSessionType": "Aqua",
                           "ProgramArguments": ["/usr/bin/open", "-gj", str(app)]})


def audio_source():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parents[1] / "Helpers" / AUDIO_NAME
    return Path(__file__).resolve().parents[2] / "build" / AUDIO_NAME


def verify_audio(app):
    if app.is_symlink() or not app.is_dir():
        raise ValueError("Build TDM Audio before enabling it.")
    run("/usr/bin/codesign", "--verify", "--strict", "-R=identifier " + AUDIO_ID, str(app))


def identical_audio(src, dest):
    def manifest(app):
        return {p.relative_to(app): hashlib.sha256(p.read_bytes()).digest()
                for p in app.rglob("*") if p.is_file()}
    return manifest(src) == manifest(dest)


def audio_login(enable):
    """Manage only our own login job. Retain the app and TCC identity on disable."""
    if os.geteuid() == 0:
        raise ValueError("Manage audio while signed in as the console user.")
    app, plist = audio_paths()
    expected = audio_job(app)
    domain = "gui/" + str(os.getuid())
    label = domain + "/" + AUDIO_ID
    if plist.is_symlink() or (plist.exists() and plist.read_bytes() != expected):
        raise ValueError("Existing login task differs. No changes made.")
    loaded = run("/bin/launchctl", "print", label, check=False)
    if loaded.returncode == 0 and (not plist.exists() or f"path = {plist}\n" not in loaded.stdout):
        raise ValueError("An unrelated login task is registered.")
    if not enable:
        if loaded.returncode == 0:
            run("/bin/launchctl", "bootout", domain, str(plist))
        plist.unlink(missing_ok=True)
        if app.is_dir():
            run("/usr/bin/pkill", "-TERM", "-u", str(os.getuid()), "-f",
                "^" + re.escape(str(app / "Contents/MacOS/TDMAudio")) + "$", check=False)
        return
    if not all(video_status().values()):
        raise ValueError("Verify the active video setup before enabling audio.")
    src = audio_source()
    verify_audio(src)
    if app.exists() or app.is_symlink():
        verify_audio(app)
        if not identical_audio(src, app):
            raise ValueError("A different TDM Audio is installed. Disable it and review the old app first.")
    else:
        app.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=app.parent) as stage:
            copy = Path(stage) / AUDIO_NAME
            run("/usr/bin/ditto", str(src), str(copy))
            verify_audio(copy)
            copy.rename(app)
    created = not plist.exists()
    if created:
        plist.parent.mkdir(parents=True, exist_ok=True)
        with plist.open("xb") as f:
            f.write(expected)
    try:
        if loaded.returncode != 0:
            run("/bin/launchctl", "bootstrap", domain, str(plist))
        else:
            run("/usr/bin/open", "-gj", str(app))
    except Exception:
        if created:
            plist.unlink(missing_ok=True)
        raise


def digital_input_rate(*, restore=False):
    """Inspect by default. Repair only a verified 44.1 kHz digital input."""
    tool = audio_source().parent / "TDMInputRate"
    if not tool.is_file() or tool.is_symlink():
        raise ValueError("Build TDMInputRate before checking the digital input.")
    run("/usr/bin/codesign", "--verify", "--strict",
        "-R=identifier org.oclpcommunity.TDMInputRate", str(tool))
    args = ["--restore-48"] if restore else []
    result = run(str(tool), *args, check=False)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Could not access the expected digital input.")
    return int(result.stdout.strip())


def input_status():
    try:
        hz = digital_input_rate()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        return f"Digital input unavailable — {error}"
    if hz == 48000:
        return "Digital input — 48 kHz"
    if hz == 44100:
        return "Digital input — 44.1 kHz. Use Restore 48 kHz for TDM audio."
    return f"Digital input — {hz} Hz. Unsupported rate. No change made."


def restore_input_rate(confirm):
    if digital_input_rate() != 44100:
        return input_status()
    if not confirm():
        return "No change made."
    if digital_input_rate(restore=True) != 48000 or digital_input_rate() != 48000:
        raise ValueError("Could not verify 48 kHz. Check the digital input again.")
    return "TDM digital input verified at 48 kHz."


def report():
    checks = video_status()
    app, agent = audio_paths()
    checks["Audio app"] = app.is_dir()
    checks["Audio at login"] = agent.is_file() and agent.read_bytes() == audio_job(app)
    lines = [f"{key} — {'OK' if valid else 'check setup'}" for key, valid in checks.items()]
    return "\n".join(lines + [input_status()])


def install_video(source):
    """Install only a known Apple binary. Never overwrite an Apple or local job."""
    import base64
    import shlex

    if VIDEO_PLIST.exists() or VIDEO_ROOT.exists():
        raise ValueError("A receiver already exists. Check its status instead.")
    status = video_status()
    if not all(status[key] for key in ("Boot argument", "Compatible output", "Receiver hardware")):
        raise ValueError("Boot the TDM configuration and confirm compatible hardware first.")
    if not source.is_file() or source.is_symlink() or source.stat().st_size != 210464:
        raise ValueError("Select the unmodified Sonoma 14.5 receiver.")
    if hashlib.sha256(source.read_bytes()).hexdigest() != DPD_SHA:
        raise ValueError("This dpd does not match Sonoma 14.5 build 23F79.")
    # The only variable path is a quoted source. Verify the private copy before launch.
    # A failure removes only files created by this invocation.
    def encoded(data):
        return base64.b64encode(data).decode("ascii")

    program = f"""set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
umask 077
p={shlex.quote(str(VIDEO_PLIST))}
d={shlex.quote(str(VIDEO_ROOT))}
for f in "$p" "$d" /usr/libexec/dpd /System/Library/LaunchDaemons/com.apple.dpd.plist; do
    if [ -e "$f" ] || [ -L "$f" ]; then echo 'Existing receiver, stopping' >&2; exit 1; fi
done
if launchctl print system/com.apple.dpd >/dev/null 2>&1; then exit 1; fi
test "$(sysctl -n hw.model)" = iMac14,3
test "$(uname -r | cut -d. -f1)" = 24
test -x /usr/bin/sandbox-exec
mkdir -m 755 "$d"
trap 'if [ -f "$d/job" ] && [ "$d/job" -ef "$p" ]; then unlink "$p"; fi; for name in job dpd brightness-only.sb; do if [ -f "$d/$name" ]; then unlink "$d/$name"; fi; done; rmdir "$d"' EXIT
install -m 500 -o root -g wheel {shlex.quote(str(source.resolve()))} "$d/dpd"
test "$(shasum -a 256 "$d/dpd" | cut -c1-64)" = {DPD_SHA}
codesign --verify --strict '-R=anchor apple and identifier "com.apple.dpd"' "$d/dpd"
echo {encoded(PROFILE)} | base64 -D > "$d/brightness-only.sb"
echo {encoded(plistlib.dumps(receiver_plist()))} | base64 -D > "$d/job"
plutil -lint "$d/job"
chown root:wheel "$d" "$d/job" "$d/brightness-only.sb"
chmod 644 "$d/job"
ln "$d/job" "$p"
launchctl bootstrap system "$p"
trap - EXIT
unlink "$d/job"
"""
    run("/usr/bin/osascript", "-e", "on run argv", "-e",
        'do shell script (item 1 of argv) with prompt "Install the verified Target Display Mode video receiver" with administrator privileges',
        "-e", "end run", program)
    return report()


def local_build():
    if not getattr(sys, "frozen", False):
        return False
    path = Path(sys.executable).resolve().parents[1] / "Info.plist"
    return plistlib.loads(path.read_bytes()).get("CFBundleIdentifier") == "org.oclpcommunity.TDMPatcher"


def open_signed_patcher():
    stock = "/Applications/OpenCore-Patcher.app"
    run("/usr/bin/codesign", "--verify", "--strict",
        '-R=anchor apple generic and certificate leaf[subject.OU] = "S74BDJXQMD" and identifier "com.dortania.opencore-legacy-patcher"', stock)
    run("/usr/bin/open", stock)
