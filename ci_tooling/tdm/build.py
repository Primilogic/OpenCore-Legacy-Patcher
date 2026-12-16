"""Build the Sequoia-only user-session audio app without installing it."""
import plistlib
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "build" / "TDM Audio.app"
BUNDLE_ID = "org.oclpcommunity.TDMAudio"


def build():
    dest = APP / "Contents/MacOS"
    dest.mkdir(parents=True, exist_ok=True)
    info = {
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": "TDM Audio",
        "CFBundleExecutable": "TDMAudio",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "0.1",
        "CFBundlePackageType": "APPL",
        "LSUIElement": True,
        "LSMinimumSystemVersion": "15.0",
        "NSMicrophoneUsageDescription": (
            "Play the iMac’s hidden digital Target Display Mode input through its internal "
            "speakers. The microphone is never selected and no audio is saved."
        ),
    }
    (dest.parent / "Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run([
        "/usr/bin/xcrun", "clang", "-arch", "x86_64", "-mmacosx-version-min=15.0",
        "-O2", "-Wall", "-Werror", "-fobjc-arc", str(HERE / "TDM.m"),
        "-framework", "AppKit", "-framework", "CoreAudio", "-framework", "AVFoundation",
        "-framework", "IOKit", "-o", str(dest / "TDMAudio"),
    ], check=True)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(APP)], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(APP)], check=True)


if __name__ == "__main__":
    build()
