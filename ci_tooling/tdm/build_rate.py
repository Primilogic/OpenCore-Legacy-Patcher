"""Build the standalone rate tool without replacing the consented audio app."""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parents[1] / "build" / "TDMInputRate"


def build():
    TOOL.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "/usr/bin/xcrun", "clang", "-arch", "x86_64", "-mmacosx-version-min=15.0",
        "-O2", "-Wall", "-Werror", str(HERE / "input_rate.c"), "-framework", "CoreAudio",
        "-framework", "CoreFoundation", "-o", str(TOOL),
    ], check=True)
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", "--identifier",
                    "org.oclpcommunity.TDMInputRate", str(TOOL)], check=True)


if __name__ == "__main__":
    build()
