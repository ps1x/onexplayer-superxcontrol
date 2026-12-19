# onexplayer-superxcontrol

Linux control stack for **OneXPlayer Super X** with:

- in-tree `oxpec` kernel driver integration
- fan control service
- GNOME Shell extension
- RGB control
- TDP control
- [GPU memory (UMA) allocation](contrib/uma/README.md) through amdgpu, applied after reboot
- display rotation calibration for sensors and camera
- selectable CPU power policies
- battery charge-limit and bypass backend

If you are searching for **OneXPlayer Super X Linux fan control**, **OneXPlayer
Super X RGB control**, **OneXPlayer Super X TDP control**, or a **GNOME
extension for OneXPlayer Super X**, this repository is intended for that use
case.

## WARNING

**THIS SOFTWARE CAN CHANGE LOW-LEVEL HARDWARE BEHAVIOR. IT MAY CAUSE SYSTEM
INSTABILITY, OVERHEATING, DATA LOSS, OR PERMANENT HARDWARE DAMAGE.**

**YOU USE THIS PROJECT ENTIRELY AT YOUR OWN RISK. I ACCEPT NO RESPONSIBILITY
OR LIABILITY FOR ANY DAMAGE, FAILURE, OR LOSS CAUSED BY ITS USE, MISUSE, OR
MODIFICATION.**

**ANYTHING ABOVE 75W TDP IS STRICTLY AT YOUR OWN RISK AND SHOULD ONLY BE USED
WITH ADEQUATE THERMAL HEADROOM AND, IN PRACTICE, A WATER COOLER.**

Public repository scope:

- userspace stack for the in-tree `oxpec` platform driver
- legacy `oxp-sensors` DKMS module for older kernels
- fan-control daemon and profile manager
- GNOME Shell extension
- client helpers for RGB, TDP, GPU memory, and battery controls used by the extension

Local reverse-engineering artifacts, dumps, and experimental tools are kept
under `local/` and are excluded from Git.

## Features

- fan and EC-backed controls through the in-tree `oxpec` driver
- systemd fan-control daemon with switchable profiles
- GNOME Shell top-bar plugin for daily use
- RGB preset and color control helpers
- TDP presets through `ryzenadj`
- switchable CPU temperature limit through `ryzenadj`
- GPU memory (UMA) allocation with firmware-provided sizes and reboot confirmation
- configurable Turbo-button commands, power/TDP/LED switching or volume/brightness switching
- Adaptive and Ultra Saver CPU power modes
- detachable-keyboard tablet-mode reporting (legacy module only; the
  tablet-mode patch is still pending upstream)
- accelerometer and camera mounting calibration for automatic rotation
- battery status and charge-limit backend used by the plugin

## Compatibility

This repository is focused on **OneXPlayer Super X**.

Other OneXPlayer, AOKZOE, AYANEO, mini, or older board variants are not the
target of this public tree.

## Upstream Base

This project is based on the original `oxp-sensors` work:

- <https://gitlab.com/Samsagax/oxp-sensors>

## Included Components

- `oxp-sensors.c`: legacy out-of-tree driver for older kernels
- `oxp-fan-control.py`: fan-control daemon
- `oxp-fan-profile.py`: profile CLI used by the daemon and the plugin
- `gnome-extension/`: GNOME Shell top-bar plugin
- `oxp-rgb`, `oxp-rgb-hid.py`: RGB control helpers
- `oxp-tdp`: TDP helper based on `ryzenadj`
- `oxp-vram.py`: GPU memory allocation helper using the amdgpu UMA interface
- `contrib/power/`: CPU policy, configurable Turbo-button, and idle-power helpers
- `contrib/sensors/`: Super X accelerometer hardware database entry
- `contrib/camera/`: Super X camera mounting quirk for libcamera
- `oxp-battery-probe.py`, `oxp-battery-ec-probe.c`: battery status /
  charge-limit backend for the plugin (see
  [Battery Charge Control](#battery-charge-control))

## Kernel Driver

Fan and EC controls are provided by the in-tree `oxpec` platform driver, which
auto-loads on kernels that carry the Super X DMI match (Fedora kernel 7.2.4
here). It registers the fan hwmon device as `oxp_ec` with `fan1_input`, `pwm1`,
and `pwm1_enable`, where `pwm1_enable` accepts `0` (manual full speed), `1`
(manual PWM), and `2` (EC automatic control). The fan daemon detects both the
in-tree `oxp_ec` and the legacy `oxpec` hwmon names.

### Legacy DKMS module (older kernels)

For kernels without the Super X `oxpec` DMI match, the out-of-tree
`oxp-sensors` module in this repository can still be built and installed:

```shell
make          # build for the running kernel
make dkms     # install through DKMS
```

### Secure Boot

DKMS signs `oxp-sensors`, but Secure Boot will reject it until the DKMS Machine
Owner Key is enrolled. On Fedora, check the key after `make dkms` with:

```shell
sudo mokutil --test-key /var/lib/dkms/mok.pub
```

If it is not enrolled, queue it with `sudo mokutil --import
/var/lib/dkms/mok.pub`, reboot, and choose **Enroll MOK** in the firmware screen.
The one-time password entered at the `mokutil` prompt is required there. The OXP
services limit their retries if the key is missing, so this condition does not
create a boot-time restart storm.

## Install On Linux

Install the client tools, fan-control service, and GNOME extension:

```shell
./install.sh
```

The TDP helpers require `ryzenadj` to be installed and available in `PATH`.
The CPU temperature-limit helper expects it at `/usr/local/bin/ryzenadj`.
Under Secure Boot, kernel lockdown blocks `ryzenadj`'s direct hardware access,
so the `ryzen_smu` DKMS module must also be built, signed, and loaded
(`ryzen_smu` 0.1.7 currently needs `#include <asm/cpuid/api.h>` added to
`smu.c` to build on recent kernels).
The CPU power menu requires `power-profiles-daemon` and `powerprofilesctl`.

## GPU Memory (UMA)

Change the memory reserved for the integrated GPU from **OXP Control → GPU
Memory (UMA)**. This provides the allocation control available in OneXConsole
on Windows through the native Linux amdgpu interface.

1. Install or update with `./install.sh`, then log out and back into GNOME.
2. Open **GPU Memory (UMA)** and select a size.
3. Confirm with **Apply**, then reboot when convenient.
4. Check **Active VRAM** in the menu after reboot.

The tested Super X exposes **512 MiB, 1, 2, 4, 8, 16 and 32 GiB**. Options
are read from firmware, so another BIOS may offer different sizes. Reserving
more VRAM leaves less ordinary system RAM. This controls the firmware UMA
reservation, not the shared GTT limit. The menu distinguishes active VRAM from
the requested size awaiting reboot; it never restarts the computer itself.

**Confirmed working on OneXPlayer Super X, BIOS V1.01, Fedora kernel
7.2.4-100.fc43.x86_64 and GNOME 49.** A change from 16 GiB to 512 MiB was
confirmed by the user and verified after reboot through amdgpu
(`mem_info_vram_total = 536870912`). Other advertised sizes have not all been
individually tested.

Requires Python 3, polkit, and an amdgpu driver/firmware combination exposing
`/sys/class/drm/card*/device/uma/carveout_options` and `uma/carveout`. No extra
DKMS module is needed for this feature. If that interface is absent, the menu
reports UMA control as unavailable. The installer permits active local
`wheel` users to apply changes through polkit without another password prompt.

For CLI use, inspect the options first, then pass the selected **index**:

```shell
/usr/local/bin/oxp-vram status
pkexec /usr/local/bin/oxp-vram set INDEX
```

Indices are firmware-specific; do not use a size in GiB as the index.
Uninstalling the utility does not reset the firmware allocation.
See [UMA implementation and validation notes](contrib/uma/README.md).

### Shared GPU memory (GTT)

GTT lets the GPU allocate ordinary system RAM beyond the firmware UMA
reservation. It is already enabled by default; increase its limit if a GPU
workload needs more shared memory. On current kernels, use the kernel parameter
`ttm.pages_limit`, measured in **pages**, not bytes or MiB:

```text
pages_limit = desired_GiB * 1024 * 1024 * 1024 / page_size
```

Check the page size with `getconf PAGESIZE`. With 4096-byte pages, a **40 GiB**
limit is `ttm.pages_limit=10485760`. Choose a limit that leaves RAM for the OS
and applications after subtracting the UMA reservation. This is an allocation
limit, not a reservation or a guarantee that every application can use it all.

On Fedora, apply this example to the default boot entry, then reboot:

```shell
sudo grubby --update-kernel=DEFAULT --remove-args="amdgpu.gttsize ttm.pages_limit" --args="ttm.pages_limit=10485760"
sudo reboot
```

For other bootloaders, add `ttm.pages_limit=10485760` to the kernel command
line using the distribution's bootloader configuration procedure.
Older kernels may additionally require `amdgpu.gttsize=40960` (MiB) for the
same 40 GiB limit. Current amdgpu derives GTT size from `ttm.pages_limit`;
`amdgpu.gttsize` is deprecated and an existing override can mask the new limit.
See the upstream [amdgpu GTT initialization](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/amd/amdgpu/amdgpu_ttm.c)
and [TTM parameters](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/ttm/ttm_tt.c).

Verify after reboot (memory totals are in bytes):

```shell
cat /proc/cmdline
cat /sys/module/ttm/parameters/pages_limit
grep -H . /sys/class/drm/card*/device/mem_info_{vram,gtt}_total
```

On the tested Super X with kernel `7.2.4-100.fc43.x86_64`,
`ttm.pages_limit=10485760` alone reports `mem_info_gtt_total = 42949672960`
(40 GiB). This verifies the advertised limit, not a full-size allocation test.

To restore automatic limits for the default boot entry, remove the overrides
and reboot:

```shell
sudo grubby --update-kernel=DEFAULT --remove-args="ttm.pages_limit amdgpu.gttsize"
sudo reboot
```

## Turbo Button Configuration

The system service reads `/etc/oxp-turbo-button.conf`. The installer creates
this file only when it does not already exist, so later installs and upgrades
preserve local changes. Open **OXP Control → Settings…** from the top-bar menu
to edit the button behavior graphically. The preferences window validates and
saves the system configuration through polkit, then restarts the Turbo service.

For manual edits, validate and activate the file with:

```shell
sudo /usr/local/bin/oxp-turbo-tdp --check-config
sudo systemctl restart oxp-turbo-tdp.service
```

`behavior = toggle` alternates exactly two user-named states. Each state can
select any standard or custom OXP CPU power profile, set independent STAPM,
fast, and slow TDP limits, select an RGB preset, and run an optional command:

```ini
[general]
behavior = toggle
firmware_action = true
states = battery, boost
initial_state = battery

[state battery]
power_profile = power-saver
tdp = 10, 15, 10
led = blue
command = logger -t oxp-turbo "battery mode"

[state boost]
power_profile = performance
tdp = 45, 45, 45
led = red
command = logger -t oxp-turbo "boost mode"
```

Valid power profiles are `power-saver`, `balanced`, `performance`, `adaptive`,
`ultra`, and `unchanged`. TDP accepts three values from 3 through 80 watts, or
`unchanged`. `led` accepts any preset supported by `/usr/local/bin/oxp-rgb`, or
`unchanged`. The selected state persists in
`/var/lib/oxp-turbo-button-state`. State commands run after the power profile,
TDP, and LED have been applied; they do not run merely because the service was
restarted.

Manual CPU and TDP selections made after a Turbo toggle take precedence at
startup. TDP limits are saved in `/var/lib/oxp-tdp.json` and restored at boot
and after sleep, after the selected CPU policy has been applied. Restoring on
battery caps each limit at 80 W without replacing the saved AC selection.

To use the button only as a command launcher:

```ini
[general]
behavior = command
firmware_action = false
command = /usr/local/bin/my-turbo-action
```

Commands run as root through `/bin/sh`. Toggle-state commands receive
`OXP_TURBO_STATE`, `OXP_TURBO_POWER_PROFILE`, `OXP_TURBO_LED`, and the three
`OXP_TURBO_TDP_*` environment variables. Only put root-owned, trusted commands
in this configuration.

When `firmware_action = true`, the factory firmware TDP/Turbo-LED action occurs
first and the configured action then overrides the requested software limits.
Set it to `false` for complete software ownership of the button; in that mode
the factory Turbo LED does not change unless a configured LED preset or command
changes lighting. (With the legacy module, the button still reaches userspace
as a `KEY_PROG1` event either way.)

### Volume and brightness

Choose **Turbo Button → Action → Volume / Brightness (+/−)** and apply,
or set `behavior = volume-brightness` under `[general]`. The service starts
in volume mode. Each Turbo press switches the built-in +/− keys between
volume and screen brightness. External keyboards keep their normal controls.
This mode ignores `firmware_action`, commands and power states while retaining
them for later use. It disables the factory ACPI power action.

The in-tree `oxpec` driver alone has no Turbo input device. On Super X,
`install.sh` builds the optional `contrib/oxp-turbo` module when DKMS and
matching kernel development files are installed and `oxpec` provides
`tt_toggle`. Secure Boot requires an enrolled DKMS signing key. The service
loads the module on demand and sets `tt_toggle=0` for EC query 0x49.
Do not combine it with the legacy `oxp-sensors` driver.

## Battery Charge Control

The setuid helper `oxp-battery-ec-probe` backs the plugin's battery menu. On
kernels with the in-tree `oxpec` driver it goes through the standard
power-supply attributes on `BAT0`:

- `charge_control_end_threshold` — charge limit in percent
- `charge_behaviour` — `auto`, `inhibit-charge`, or `inhibit-charge-awake`

This path works under Secure Boot kernel lockdown, where the helper's legacy
direct EC memory access (`/dev/mem`) is denied even to root. The widget's
bypass modes map onto the charge behaviours as `off` → `auto`,
`mode1` → `inhibit-charge`, and `mode2` → `inhibit-charge-awake`. On kernels
without the driver attributes the helper falls back to direct EC access.

## Uninstall

Remove the installed userland components with:

```shell
./uninstall.sh
```

Full removal including `/etc/oxp-fan-control.conf` and user plugin state:

```shell
./uninstall.sh --purge
```

## Fan Control Profiles

The fan daemon uses `/etc/oxp-fan-control.conf` and supports named profiles.
Stock profiles are:

- `silent`
- `balanced`
- `watercool`
- `aggressive`

Useful commands:

```shell
/usr/local/bin/oxp-fan-profile list
/usr/local/bin/oxp-fan-profile current
sudo /usr/local/bin/oxp-fan-profile set balanced
```

## GNOME Shell Extension

The GNOME Shell extension adds a top-bar menu for:

- fan profile switching
- CPU power modes
- RGB presets and custom color
- TDP presets
- CPU temperature limit (75, 80, 85, 90, 95 °C or Default)
- battery charge-limit / bypass controls when the backend is available
- a settings window for configurable Turbo-button behavior

Enable it after install:

```shell
gnome-extensions enable oxp-fan-profiles@ps1x
```

Menu actions that need root (fan profiles, CPU power modes, TDP presets, CPU
temperature limit, and Turbo-button configuration) run through `pkexec`; the
bundled polkit rule makes them passwordless for local active `wheel` users.

### CPU Temperature Limit

Open **OXP Control → CPU Temperature** to select a CPU thermal limit from 75 to
95 °C in 5 °C steps. The helper sets Ryzen's Tctl limit through `ryzenadj` and
checks the value reported by the firmware. The selected limit is saved in
`/var/lib/oxp-temp-limit.json` and restored at boot by
`oxp-temp-limit.service`.

**Default** restores the Tctl limit that was active before the first selection
after the previous reset, then clears the saved setting.
If no limit is saved, **Default** leaves the current limit as it is. This
setting controls the CPU thermal limit; it does not change the fan profile or
TDP preset.

The same controls are available from the command line:

```shell
/usr/local/bin/oxp-temp-limit status
sudo /usr/local/bin/oxp-temp-limit set 85
sudo /usr/local/bin/oxp-temp-limit off
```

## RGB And TDP Commands

Examples:

```shell
/usr/local/bin/oxp-rgb rainbow
/usr/local/bin/oxp-rgb red
sudo /usr/local/bin/oxp-tdp 15
sudo /usr/local/bin/oxp-tdp 20
```

## License

This repository is distributed under **GPL-2.0-or-later**. See `LICENSE`.
