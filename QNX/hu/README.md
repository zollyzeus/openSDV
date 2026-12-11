# QNX head unit (climate + cruise control), mouse operated

`qnx_hu` is the openSDV head unit for QNX Screen. It runs on a Raspberry Pi 4 with the QNX SDP 8.0 BSP, shows the
climate and cruise-control state and is operated with a mouse (no touch). It is the QNX hardware target of the project. It speaks the same SOME/IP events as the
optional Android head unit (service 0x0007, `tools/hvac_hub.py`), so the panel, the Android HU, this HU and the instrument
cluster always show the same state. The screen shows only what the hub publishes; a click sends an event to the hub.

| File | Role |
|---|---|
| `hu_core.c/.h` | SOME/IP codec, state, button actions, layout and software renderer (no OS dependency) |
| `qnx_hu.c` | main loop: UDP socket, pointer handling, redraw |
| `hu_backend_screen.c` | QNX Screen window (RGBX8888, double buffered) and pointer events |
| `hu_backend_host.c` | host test backend: script of mouse events in, PPM frames out |
| `hu_core_test.c` | C unit test of the core |

## Build

```
source ~/qnx800/qnxsdp-env.sh
make                 # aarch64le: Raspberry Pi 4
make ARCH=x86_64     # QEMU guest
make host            # host test build (system gcc, no display)
```

## Run (on the Pi)

```
qnx_hu --hub <host running tools/start_stack.sh> [--swap-rb]
```
The hub must list the Pi as a unicast sink (`--sink <pi-ip>:30504`), or the Pi must be in the hub's multicast group.
At start the app sends a SYNC event (0x8000); the hub answers with its full state, so the screen is populated at once.
`--swap-rb` fixes red/blue if the pixel byte order of the display differs.

## Tests

`opensdv/tests/test_qnx_hu.py` runs the C unit test and drives the real binary (host backend) against the real hub:
mouse clicks change the hub's state, a press released on another button sends nothing, the first frame is populated
by SYNC, and the layout renders at 1920x1080 and 800x480.

Not covered by automated tests: the QNX Screen backend (needs a display) and the Pi itself.

## Look and fonts
The screen is drawn by the portable software renderer in `hu_core.c`: anti-aliased rounded cards, circular and pill
buttons, a 270° set-speed gauge and a switch for the A/C, on a dark gradient. Text uses Roboto (Apache License 2.0,
Copyright Google), rasterised into `hu_fonts.inc` by `tools/gen_fonts.py` (needs PIL and the Roboto Light/Medium
TTFs; the generated file is committed, so building the head unit needs neither). Glyphs are baked at 1.5x the
1280x720 design size, so a 1920x1080 display shows them 1:1 and smaller displays downsample them.

## Autostart on the Pi
`pi/onboot` is copied to `/boot/onboot` (FAT boot partition); the QNX boot script runs it before `/data` is mounted, so it
waits for `/data/hu/start_hu.sh` (copy of `pi/start_hu.sh`), which starts `qnx_hu` and restarts it whenever it exits
(this also covers Screen not being up yet). The hub address is read from `/data/hu/hub_ip`, default 192.168.1.15.
