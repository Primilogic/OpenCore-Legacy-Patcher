# Experimental opt-in Thunderbolt Target Display Mode on iMac14,3

This branch adds experimental video reception and logged-in audio on Sequoia. One late-2013 21.5-inch iMac displayed a native 1920 × 1080 picture from another Intel iMac over Thunderbolt. This is a single-machine observation outside [Apple’s supported OS combinations](https://support.apple.com/en-us/105126).

## Observation

The receiver ran macOS 15.6.1 (24G90), OCLP 2.5.1 and OpenCore 1.0.6. The 27-inch source kept its original configuration. With software streaming disconnected, the source saw its internal 2560 × 1440 panel and a separate native 1920 × 1080 display during the initial trial and both subsequent cycles.

| Receiver configuration | Observation |
|---|---|
| Stock adapter selection with Sonoma dpd | Brightness setup crashed. |
| Same service with backlight service lookup denied only for dpd | The receiver stayed idle. The only output adapter used GFXPolicy2 and failed the legacy output class check. |
| Same lookup restriction and a single boot with tbdp=2 | GFXPolicy1 loaded on the output and both inputs. The output matched AppleThunderboltDPOutAdapter. The source saw extdisp and a second display. Command–F2 entry and exit worked. |
| Same restriction with tbdp=2 in OpenCore and a launch daemon | After a normal restart without OpenShell, Command–F2 worked at the macOS login window and again after login. Both cycles produced a native 1920 × 1080 display and returned to a single display on exit. |
| Same boot with tbdp=2, same Sonoma dpd, no backlight restriction | A one-run job owned the idle receiver, then crashed in the brightness path at CFArrayGetCount (first dpd frame at image offset 24088). This matched the earlier Sonoma failure. The source observed no extdisp or second display. The restricted job was restored. |

The receiver service was Apple-signed com.apple.dpd from macOS 14.5 (23F79). The earlier synchronous driver return value was not captured. The port class mismatch is a plausible explanation for the earlier failure. The service exited after leaving display mode, so a reusable setup needs to handle relaunch.

## Scope

- Default off. Limit initial testing to iMac14,3 with the Thunderbolt EDM sink and matching hardware. Do not infer other models work.
- Detect conflicting boot arguments and explain that selecting the older DisplayPort path changes both inputs and the output for every OS using the boot configuration.
- Keep the original boot settings recoverable. Validate the resulting OpenCore configuration and guard against duplicate jobs or an existing Apple service.
- Decide how users should supply and verify the Apple-signed component before proposing distribution. No Apple binaries are included. Keep the backlight restriction scoped to the service. Avoid changes to system security or the sealed system volume.

## Verification and limits

The receiver service restarted automatically after each exit. After the second exit the new process owned the idle sink, the local panel was online at 1920 × 1080 and networking over the Thunderbolt bridge worked. Both tests used the same service-specific backlight restriction. A separate comparison on that boot reproduced the brightness crash when the same signed service ran directly. Retain both changes for this configuration. Sleep and wake, extended use, other peripherals, other models and future OS upgrades remain unverified. See below for the separate audio test.

The [read-only port check](scripts/check-tdm-port.c) enumerates Thunderbolt DisplayPort outputs and checks the name of the client class expected by the legacy path. It does not open a user client or request activation.

## Repeating the observation

With the macOS command line tools available, run the following from the repository root.

```sh
workdir=$(mktemp -d) || exit 1
xcrun --sdk macosx clang -Wall -Wextra -Werror -framework IOKit -framework CoreFoundation \
    docs/scripts/check-tdm-port.c -o "$workdir/check-tdm-port" && "$workdir/check-tdm-port"
```

The checker inspects all direct children of each output port. A class match alone does not establish that video works. Exit status 0 indicates a completed scan, 1 a failure to start, and 2 an incomplete scan. A scan with zero outputs cannot demonstrate compatibility.

For an OS update comparison, keep the same OCLP build and record any root patch reapplication or EFI rebuild separately. Compare the OS build, effective `tbdp` value, output class, launch daemon configuration, and sink ownership before and after. With the source logged in, confirm a second native display appears and disappears on the source with Command–F2 entry and exit. Repeat at the receiver login window and after sign-in. Check the receiver service is available for another cycle.

## RC5 branch

The original video trials used an existing manually configured EFI and receiver. The local branch is based on OCLP 3.0.0-rc.5. It keeps the boot setting, video daemon and per-user audio independently managed. The local copy of the app builds an EFI for inspection. Use the signed upstream app for root patching. Rebuilding an EFI with a stock release can drop the boot argument.

### Build and verify

Use the RC5 Python and PyInstaller dependencies, Apple command line tools, and matching RC5 resources. For a local Intel build, install the signed RC5 application in /Applications first. The local build uses its payload disk images and a distinct app identifier. Keep the signed application intact.

```sh
python3 -m unittest discover -s tests
python3 ci_tooling/tdm/build.py
python3 ci_tooling/tdm/build_rate.py
OCLP_TDM_LOCAL=1 python3 -m PyInstaller --noconfirm OpenCore-Patcher-GUI.spec
codesign --verify --strict --deep "dist/OCLP TDM RC5.app"
```

1. On this model running Sequoia, select Settings → TDM → Enable TDM in OpenCore. For a source build use `python3 OpenCore-Patcher-GUI.command --build --target-display`. The option defaults off. It requires the local machine and Thunderbolt enabled. Conflicting selectors and a missing boot-args reset rule fail the build.
2. Back up the correct EFI before changing anything. Identify the disk that supplies OpenCore independently of the OS disk. Inspect the generated config, check it with the matching ocvalidate, and compare with stock. The expected functional difference is one `tbdp=2` in the Apple NVRAM boot arguments. Both RC5 builds on the test host produced the same redundant Windows BlessOverride warning. The branch-generated EFI was compared offline. It has not been installed or booted.
3. After booting with the setting, use Check receiver. Set up video preserves an existing receiver. For a fresh install supply an unmodified Apple dpd from a local copy of Sonoma 14.5 build 23F79. This branch checks the size, SHA-256 and Apple signing requirement before launch. It creates /Library/LaunchDaemons/com.apple.dpd.plist and /Library/Application Support/LocalTDM with a service-specific sandbox profile. An existing receiver was used in the reported tests. The fresh install path still needs independent validation.
4. Enable Audio at login in the same tab. The helper runs in the signed-in user's graphical session. Allow audio input when macOS asks. It opens the known digital input and internal speaker route only during active TDM. It does not record to disk or fall back to a microphone. The receiver needs 48 kHz stereo float digital input and either 44.1 or 48 kHz stereo float speaker output. Other routes and layouts are unsupported. Select the iMac output on the source Mac. Video also works at the login window with the tested daemon. Audio needs login.
5. Press Command–F2 on the receiver to enter and exit. The signed-in trial on 15.6.1 with the bundled helper produced audible sound and video. The helper opened and released audio automatically over 61 seconds. It counted two buffer overruns, zero underruns and zero format errors. The microphone engine stayed idle at the sampled instant. This trial used the existing working video daemon and EFI. It does not establish upgrade compatibility.

### Upgrade to Sequoia 15.8.4 (24H326)

The first login after the update and the first RC5 root patch reboot both retained the selector and GFXPolicy1. A later stock RC5 Build and Install OpenCore replaced the EFI configuration. The next boot showed GFXPolicy2 and no selector. Applying only the branch's boot argument to the new RC5 configuration restored GFXPolicy1 on restart. The existing sandboxed daemon owned the sink, and the automatic audio helper launched with permission.

The receiver entered native TDM, but the digital input was at 44.1 kHz. The helper requires 48 kHz and the audio engines stayed idle. With TDM still active, a standalone CoreAudio tool changed only the hidden digital input to 48 kHz. The helper then started automatically. The speaker output stayed at 44.1 kHz. The user confirmed clear sound and video. We have not established why the rate changed or whether the new rate survives another restart.

**Check receiver** now reports the rate. **Restore 48 kHz** asks before changing a 44.1 kHz input. It leaves other rates alone, checks the device UID, source and format, and verifies the resulting nominal and stream rates. The separate tool preserves the audio app's identity. The live change used the standalone precursor. The packaged tool has been tested read-only at 48 kHz, with simulated confirmation and failure paths. The packaged write and undo actions still need a live trial.

From a source build, run `build/TDMInputRate` to inspect the input. Explicitly use `--restore-48` to change 44.1 to 48 kHz. To reverse that change only, exit TDM and run `build/TDMInputRate --undo-44`. The current audio helper will stay silent at 44.1 kHz input.

### Reversal

Exit TDM first. Use Audio at login again to stop the helper and remove its login job, then optionally remove ~/Applications/TDM Audio.app. The job is ~/Library/LaunchAgents/org.oclpcommunity.TDMAudio.plist. Keep the working video setup when removing only the experimental patcher application. To undo a new receiver installation, check that the paths match this setup, unload the matching system job with launchctl bootout, then move only its plist and LocalTDM directory to a secure backup. Disable the build option for future builds. Restore the verified original EFI on the same physical disk to undo an installed boot change. Recheck boot arguments and device ownership after reboot.
