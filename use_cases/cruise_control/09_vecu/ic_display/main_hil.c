/*
 * main_hil.c — Instrument Cluster application entry point for the real
 * Embest Sabre Lite HIL target: plain Linux userspace (no OSEK/MCAL), a raw
 * SocketCAN socket on can0, and the backend_fbdev.c /dev/fb0 backend.
 *
 * Reuses ic_layout.c / can_decode.c / signals.h completely unmodified from
 * the QEMU SIL target (main.c) — only the signal-input and display-output
 * plumbing differ, exactly like the project's existing SIL/HIL split.
 *
 * (The original ic_hil_openhmi binary running on the board was built in an
 * earlier session without a surviving build script; this main + the
 * reconstructed backend_fbdev.c/.h were rebuilt from the binary's own
 * symbol names and log strings — see backend_fbdev.h's header comment.)
 */
#include <errno.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <linux/can.h>
#include <linux/kd.h>
#include <net/if.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <unistd.h>

#include "backend_fbdev.h"
#include "can_decode.h"
#include "ic_layout.h"
#include "pyqt_cluster_layout.h"
#include "signals.h"
#include "someip_udp_recv.h"

IcSignals g_signals = {
    .v_speed = 0, .a_speed = 0, .set_speed = 0, .rpm = 0,
    .cc_state = 0, .brake = 0, .pid_out = 0,
    .hu_label = "IDLE",
    .door_open = 0, .fuel_low = 0, .left_turn = 0, .right_turn = 0, .high_beam = 0,
    .gear = -1,
    .tt_mask = 0,
    .nav_mode = -1,
    .music_on = 1,
    .eco_on = 1,
    .dtc_active = 0,
    .tt_mask2 = 0,
    .nav_speed_limit = 0,
    .nav_eta_s = 0,
    .ev_range_km = 212,
    .ev_ready = 1,
    .ev_regen_kw = 0,
    .hvac_setpoint_c = 22,
    .hvac_fan_speed = 2,
    .hvac_ac_on = 1,
    .ambient_temp_c = 26,
    .nav_distance_m = 200,
    .dirty = 0,
};
HmiCanvas g_canvas;

static int open_can(const char *ifname)
{
    int s = socket(PF_CAN, SOCK_RAW, CAN_RAW);
    if (s < 0) { perror("socket(PF_CAN)"); return -1; }

    struct ifreq ifr;
    strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
    if (ioctl(s, SIOCGIFINDEX, &ifr) < 0) { perror("SIOCGIFINDEX"); close(s); return -1; }

    struct sockaddr_can addr = {0};
    addr.can_family = AF_CAN;
    addr.can_ifindex = ifr.ifr_ifindex;
    if (bind(s, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind can0"); close(s); return -1;
    }

    struct timeval tv = { .tv_sec = 0, .tv_usec = 20000 };  /* 20ms read timeout */
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    return s;
}

static uint32_t now_ms(void)
{
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (uint32_t)(tv.tv_sec * 1000 + tv.tv_usec / 1000);
}

/* Switch the active virtual terminal to KD_GRAPHICS so the kernel's own
 * fbcon stops drawing (and blinking) its text cursor over our framebuffer
 * writes. Best effort: if there's no console to grab (not running on tty0,
 * no permission), the cluster still renders fine, just with the console
 * cursor visible, so a failure here must never be fatal. */
static void hide_console_cursor(void)
{
    int fd = open("/dev/tty0", O_RDWR);
    if (fd < 0)
        fd = open("/dev/console", O_RDWR);
    if (fd < 0) {
        perror("open console (cursor will stay visible)");
        return;
    }
    if (ioctl(fd, KDSETMODE, KD_GRAPHICS) < 0)
        perror("KDSETMODE KD_GRAPHICS (cursor will stay visible)");
    close(fd);
}

int main(int argc, char **argv)
{
    const char *ifname = argc > 1 ? argv[1] : "can0";
    const char *fbpath = argc > 2 ? argv[2] : "/dev/fb0";

    hide_console_cursor();
    HmiFbdev fb = hmi_fbdev_init(fbpath, HMI_CLUSTER_WIDTH, HMI_CLUSTER_HEIGHT, HMI_COL_PYQT_BG);
    g_canvas = fb.canvas;

    int can_sock = open_can(ifname);
    if (can_sock < 0)
        fprintf(stderr, "warning: %s unavailable, running with no live signals\n", ifname);

    ic_layout_init();

    /* Start SOME/IP BCM receiver — joins 239.0.0.1:30504, waits for UDOO Neo */
    if (someip_udp_recv_start() != 0)
        fprintf(stderr, "warning: SOME/IP receiver thread failed to start\n");

    uint32_t t0 = now_ms();
    uint32_t next_render = t0;
    while (1) {
        if (can_sock >= 0) {
            struct can_frame cf;
            ssize_t n = read(can_sock, &cf, sizeof(cf));
            if (n == (ssize_t)sizeof(cf)) {
                CanFrameType frame;
                frame.id = cf.can_id & CAN_SFF_MASK;
                frame.extended = (cf.can_id & CAN_EFF_FLAG) ? 1 : 0;
                frame.dlc = cf.can_dlc;
                memcpy(frame.data, cf.data, frame.dlc > 8 ? 8 : frame.dlc);
                Can_DecodeFrame(&frame, &g_signals);
            } else if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {
                perror("read can0");
            }
        } else {
            usleep(20000);
        }

        uint32_t t = now_ms();
        if (t >= next_render) {
            /* Merge BCM signals from UDOO Neo (SOME/IP) before rendering */
            someip_udp_merge_signals(&g_signals);
            ic_layout_service(t - t0);
            ic_layout_render(&g_canvas, &g_signals);
            hmi_fbdev_blit(&fb);
            next_render = t + 50;  /* ~20 Hz, matches the QEMU SIL render rate */
        }
    }

    hmi_fbdev_close(&fb);
    return 0;
}
