# Client-side Android execution impact report

The Android architecture is now client-side. Android Studio, Android SDK, ADB, emulator processes and ARTEMIS consume resources on the user's registered Windows computer. BUGNUKE Cloud stores project data, typed jobs, execution history, evidence and AI proposals; it never starts an Android emulator.

## Existing components that can be reused

- `runner/` already contains private runner identity storage, pairing, bearer credentials, hello/heartbeat and a synthetic claim/renew/event/complete protocol.
- `backend/django_app/runner_views.py` already exposes runner pairing, claims, lease renewal, job events and completion.
- `backend/execution.py` already persists typed execution manifests, leases, event sequences, retries and an outbox.
- Existing evidence and project-scoping rules can retain Android screenshots, traces and logs after a local agent upload.
- Existing test case, defect, retest and memory records remain the shared product model.

## Gaps required for Android

1. Runner protocol currently accepts Linux plus `fixture_noop`; Windows enrollment and Android capability declarations are not yet supported.
2. There is no local ADB discovery, device inventory, emulator lifecycle, SDK health or ARTEMIS adapter.
3. The database has no Android device, AVD, capability, reservation or provisioning-job records.
4. Execution admission currently accepts only the synthetic adapter and returns `execution_enabled: false`.
5. No cloud endpoint exists for inventory events, device health checks, preview sessions or Android artifacts.
6. The UI must wait for real inventory APIs; it must not display demo devices or emulator readiness.

## Proof-of-concept boundary

Phase A implements `runner.android_agent` for Windows-compatible local inspection:

- Detects `adb`, `emulator`, Android SDK roots, ARTEMIS Python availability and host platform.
- Runs bounded `adb devices -l` discovery when ADB is installed.
- Classifies serials as `device`, `unauthorized`, `offline` or `unknown`.
- Reads safe properties only for authorized devices.
- Emits JSON with truthful capability and device states.
- Never starts an emulator, installs an APK, clears data, accepts an ADB key, calls an ARTEMIS task or reports a device as executable.

The POC is intentionally local and read-only. The next phase can add authenticated inventory events after the schema and authorization contract are reviewed.

## Target phases

| Phase | Scope | Acceptance |
| --- | --- | --- |
| A | Windows local inspection POC | Tool health and real ADB states are reported without fake readiness |
| B | Cloud inventory contract | Authenticated, project-scoped device/runner capability records and stale-state handling |
| C | Physical execution | One approved Android case runs locally through a pinned ARTEMIS client and uploads evidence |
| D | Emulator provisioning | Explicit SDK/image/license approval, AVD lifecycle and boot/smoke checks |
| E | Preview and Linux | Short-lived preview where supported, Linux/KVM validation and reconnect recovery |

Android Studio remains optional. Appium is not used as the primary Android engine in this architecture; ARTEMIS is the automation adapter and ADB remains the transport/discovery layer.
