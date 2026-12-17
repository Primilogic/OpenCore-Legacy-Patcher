# -*- mode: python ; coding: utf-8 -*-

import os
import sys
import time
import subprocess

from pathlib import Path

from PyInstaller.building.api import PYZ, EXE, COLLECT
from PyInstaller.building.osx import BUNDLE
from PyInstaller.building.build_main import Analysis

sys.path.append(os.path.abspath(os.getcwd()))

from opencore_legacy_patcher import constants

block_cipher = None
tdm_local = os.environ.get("OCLP_TDM_LOCAL") == "1"
if tdm_local:
    resources = Path("/Applications/OpenCore-Patcher.app/Contents/Resources")
    output_name = "OCLP TDM RC5.app"
else:
    resources = Path(".")
    output_name = "OpenCore-Patcher.app"


datas = [
   (str(resources / 'payloads.dmg'), '.'),
   (str(resources / 'Universal-Binaries.dmg'), '.'),
   ('opencore_legacy_patcher/wx_gui/credits.html', 'opencore_legacy_patcher/wx_gui'),
]

if Path("DortaniaInternalResources.dmg").exists():
   datas.append(('DortaniaInternalResources.dmg', '.'))


a = Analysis(['OpenCore-Patcher-GUI.command'],
             pathex=[],
             binaries=[],
             datas=datas,
             hiddenimports=[],
             hookspath=[],
             hooksconfig={},
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)

pyz = PYZ(a.pure,
          a.zipped_data,
          cipher=block_cipher)

exe = EXE(pyz,
          a.scripts,
          [],
          exclude_binaries=True,
          name='OpenCore-Patcher',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          console=False,
          disable_windowed_traceback=False,
          target_arch="x86_64" if tdm_local else "universal2",
          codesign_identity=None,
          entitlements_file=None)

coll = COLLECT(exe,
               a.binaries,
               a.zipfiles,
               a.datas,
               strip=False,
               upx=True,
               upx_exclude=[],
               name='OpenCore-Patcher')

app = BUNDLE(coll,
             name=output_name,
             icon="payloads/Icon/AppIcons/OC-Patcher.icns",
             bundle_identifier="org.oclpcommunity.TDMPatcher" if tdm_local else "com.dortania.opencore-legacy-patcher",
             info_plist={
                "CFBundleName": "OCLP TDM RC5" if tdm_local else "OpenCore Legacy Patcher",
                "CFBundleVersion": constants.Constants().patcher_version,
                "CFBundleShortVersionString": constants.Constants().patcher_version,
                "NSHumanReadableCopyright": constants.Constants().copyright_date,
                "LSMinimumSystemVersion": "10.10.0",
                "NSRequiresAquaSystemAppearance": False,
                "NSHighResolutionCapable": True,
                "Build Date": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
                "BuildMachineOSBuild": subprocess.run(["/usr/bin/sw_vers", "-buildVersion"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode().strip(),
                "NSPrincipalClass": "NSApplication",
                "CFBundleIconName": "oclp",
             })

# Keep the audio helper as a separate bundle so consent follows the helper.
from shutil import copytree, copy2
contents = Path(DISTPATH) / output_name / "Contents"
if not tdm_local or not Path("build/TDM Audio.app").is_dir():
    subprocess.run([sys.executable, "ci_tooling/tdm/build.py"], check=True)
subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "build/TDM Audio.app"], check=True)
copytree("build/TDM Audio.app", contents / "Helpers" / "TDM Audio.app")
subprocess.run([sys.executable, "ci_tooling/tdm/build_rate.py"], check=True)
copy2("build/TDMInputRate", contents / "Helpers" / "TDMInputRate")
if tdm_local:
    for icon in resources.glob("*.icns"):
        copy2(icon, contents / "Resources" / icon.name)
subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(contents.parent)], check=True)
