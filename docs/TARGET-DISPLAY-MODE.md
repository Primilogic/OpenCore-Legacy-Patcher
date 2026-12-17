# Proposal for opt-in Thunderbolt Target Display Mode on iMac14,3

Would the maintainers consider a model-specific experimental option for video reception on Sequoia? One late-2013 21.5-inch iMac displayed a native 1920 × 1080 picture from another Intel iMac over Thunderbolt. This is a single-machine observation outside [Apple’s supported OS combinations](https://support.apple.com/en-us/105126).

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

## Suggested scope

- Default off. Limit initial testing to iMac14,3 with the Thunderbolt EDM sink and matching hardware. Do not infer other models work.
- Detect conflicting boot arguments and explain that selecting the older DisplayPort path changes both inputs and the output for every OS using the boot configuration.
- Keep the original boot settings recoverable. Validate the resulting OpenCore configuration and guard against duplicate jobs or an existing Apple service.
- Decide how users should supply and verify the Apple-signed component before proposing distribution. No Apple binaries are included. Keep the backlight restriction scoped to the service. Avoid changes to system security or the sealed system volume.

## Verification and limits

The receiver service restarted automatically after each exit. After the second exit the new process owned the idle sink, the local panel was online at 1920 × 1080 and networking over the Thunderbolt bridge worked. Both tests used the same service-specific backlight restriction. A separate comparison on that boot reproduced the brightness crash when the same signed service ran directly. Retain both changes for this configuration. Sleep and wake, other peripherals, other models and long-term use remain unverified.

The [read-only port check](scripts/check-tdm-port.c) enumerates Thunderbolt DisplayPort outputs and checks the name of the client class expected by the legacy path. It does not open a user client or request activation.

## Update and audio observations on Sequoia 15.8.4

The same iMac14,3 moved to build 24H326 with OCLP 3.0.0 RC5. We recorded distinct stages to separate the effects of the OS update, root patching and rebuilding OpenCore.

| Receiver checkpoint | Observation |
|---|---|
| First login after the OS update | The existing EFI still supplied `tbdp=2`. GFXPolicy1 was present before root patches. |
| Restart after the first RC5 root patches | The selector and GFXPolicy1 remained present. The sandboxed daemon owned the sink. |
| Restart after a stock RC5 OpenCore rebuild and install | Both the saved and effective boot arguments lacked the selector. The output used GFXPolicy2. |
| Same RC5 configuration with only `tbdp=2` added | GFXPolicy1 returned. The receiver went from idle to active, and the tester confirmed an extended desktop over Thunderbolt. |

Audio was a separate problem. In a logged-in session, an experimental helper routed the hidden digital input to the built-in speakers during TDM. The helper expected 48 kHz input and stayed idle at 44.1 kHz. With video still active, changing just the digital input to 48 kHz started playback. The speakers stayed at 44.1 kHz and the tester heard clear sound. This describes our helper's requirement. It does not establish a universal TDM rate requirement or the reason that the rate changed.

These results are from a single pair of late-2013 Intel iMacs. The 15.8.4 test used receiver-side observations and human confirmation. Independent source-side resolution measurements came from the earlier 15.6.1 tests. The new configuration has not yet been retested before sign-in.

## Repeating the observation

With the macOS command line tools available, run the following from the repository root.

```sh
workdir=$(mktemp -d) || exit 1
xcrun --sdk macosx clang -Wall -Wextra -Werror -framework IOKit -framework CoreFoundation \
    docs/scripts/check-tdm-port.c -o "$workdir/check-tdm-port" && "$workdir/check-tdm-port"
```

The checker inspects all direct children of each output port. A class match alone does not establish that video works. Exit status 0 indicates a completed scan, 1 a failure to start, and 2 an incomplete scan. A scan with zero outputs cannot demonstrate compatibility.

For an OS update comparison, keep the same OCLP build and record any root patch reapplication or EFI rebuild separately. Compare the OS build, effective `tbdp` value, output class, launch daemon configuration, and sink ownership before and after. With the source logged in, confirm a second native display appears and disappears on the source with Command–F2 entry and exit. Repeat at the receiver login window and after sign-in. Check the receiver service is available for another cycle.

This proposal includes only documentation and the read-only checker. The experimental receiver, EFI integration and audio helper are separate. No Apple binaries, machine configurations or automatic changes are included.
