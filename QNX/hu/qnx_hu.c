/*
 * qnx_hu.c — openSDV head unit (climate + cruise control) for QNX Screen, operated with a mouse.
 *
 * It speaks the same SOME/IP events as the Android head unit (service 0x0007, see tools/hvac_hub.py and
 * hu_core.h): button presses go to the hub as events, the hub publishes the shared state back, and the screen
 * shows only what the hub published (so a change made on the panel, on the Android HU or here is the same
 * change everywhere).
 *
 *   qnx_hu --hub 192.168.1.15 [--hub-port 30504] [--listen-port 30504] [--group 239.0.0.1] [--swap-rb]
 *
 * Build (QNX SDP 8.0):  make            (aarch64le for Raspberry Pi 4; ARCH=x86_64 for the QEMU guest)
 * Host test build:      make host       (display and mouse replaced by a script, see hu_backend_host.c)
 */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "hu_backend.h"
#include "hu_core.h"

static volatile sig_atomic_t g_stop;
static void on_sig(int s) { (void)s; g_stop = 1; }

static double mono_s(void)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(int argc, char **argv)
{
    const char *hub = "127.0.0.1", *group = "239.0.0.1";
    int hub_port = 30504, listen_port = 30504, swap = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--hub") && i + 1 < argc) hub = argv[++i];
        else if (!strcmp(argv[i], "--hub-port") && i + 1 < argc) hub_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--listen-port") && i + 1 < argc) listen_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--group") && i + 1 < argc) group = argv[++i];
        else if (!strcmp(argv[i], "--swap-rb")) swap = 1;
        else { fprintf(stderr, "usage: %s --hub IP [--hub-port N] [--listen-port N] [--group IP] [--swap-rb]\n", argv[0]); return 2; }
    }
    signal(SIGINT, on_sig); signal(SIGTERM, on_sig);

    int rx = socket(AF_INET, SOCK_DGRAM, 0), one = 1;
    setsockopt(rx, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in me = { .sin_family = AF_INET, .sin_port = htons(listen_port), .sin_addr.s_addr = INADDR_ANY };
    if (bind(rx, (struct sockaddr *)&me, sizeof me) < 0) { perror("bind"); return 1; }
    struct ip_mreq mr = { .imr_multiaddr.s_addr = inet_addr(group), .imr_interface.s_addr = INADDR_ANY };
    if (setsockopt(rx, IPPROTO_IP, IP_ADD_MEMBERSHIP, &mr, sizeof mr) < 0)
        fprintf(stderr, "qnx_hu: no multicast membership (%s); unicast from the hub still works\n", strerror(errno));
    fcntl(rx, F_SETFL, fcntl(rx, F_GETFL) | O_NONBLOCK);
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(hub_port), .sin_addr.s_addr = inet_addr(hub) };

    int W, H;
    if (hu_backend_open(&W, &H) != 0) return 1;

    hu_state_t st; memset(&st, 0, sizeof st);
    uint16_t session = 1;
    int pressed = HU_BTN_NONE, cx = -1, cy = -1, down = 0, quit = 0;
    double next_sync = 0, next_draw = 0;
    int scene_dirty = 1, cursor_dirty = 1;
    /* The scene (everything but the pointer) is rendered into a private buffer only when something changes; a
     * pointer move then costs one cursor-sized restore + draw into the display buffer. Each display buffer
     * remembers which scene revision it holds and where its cursor was drawn. */
    uint32_t *scene = malloc((size_t)W * H * 4);
    if (!scene) return 1;
    struct { uint32_t *buf; unsigned rev; int ox, oy; } slot[4]; int nslot = 0; unsigned rev = 0;

    while (!g_stop && !quit) {
        double now = mono_s();
        /* ask the hub for its state until we have both blocks (it only publishes on change otherwise) */
        if ((!st.have_climate || !st.have_cc) && now >= next_sync) {
            uint8_t p[HU_PKT_LEN]; hu_build_event(p, HU_EV_SYNC, 0, session++);
            sendto(rx, p, sizeof p, 0, (struct sockaddr *)&to, sizeof to);
            next_sync = now + 2.0;
        }
        uint8_t pkt[256]; ssize_t n;
        while ((n = recv(rx, pkt, sizeof pkt, 0)) > 0) {
            uint16_t ev; uint8_t v;
            if (hu_parse_event(pkt, (int)n, &ev, &v) && hu_apply_event(&st, ev, v, now)) scene_dirty = 1;
        }
        hu_input_t in = hu_backend_poll(20);
        if (in.kind == 2) quit = 1;
        if (in.kind == 1) {
            int old_pressed = pressed;
            if (in.x != cx || in.y != cy) cursor_dirty = 1;
            cx = in.x; cy = in.y;
            if (in.buttons && !down) pressed = hu_hit_test(in.x, in.y, W, H);          /* press */
            if (!in.buttons && down) {                                                 /* release */
                int over = hu_hit_test(in.x, in.y, W, H);
                uint16_t ev; uint8_t v;
                if (over != HU_BTN_NONE && over == pressed && hu_button_action(over, &st, &ev, &v)) {
                    uint8_t p[HU_PKT_LEN]; hu_build_event(p, ev, v, session++);
                    sendto(rx, p, sizeof p, 0, (struct sockaddr *)&to, sizeof to);
                    fprintf(stderr, "qnx_hu: button %d -> event 0x%04X value %u\n", over, ev, v);
                }
                pressed = HU_BTN_NONE;
            }
            down = in.buttons;
            if (pressed != old_pressed) scene_dirty = 1;
        }
        if (now >= next_draw) scene_dirty = 1;                                         /* 1 Hz, for the age text */
        if (scene_dirty || cursor_dirty) {
            int stride; uint32_t *px = hu_backend_buffer(&stride);
            if (px) {
                if (scene_dirty) {
                    hu_render_scene(scene, W, W, H, &st, pressed, swap, hub, now);
                    rev++; next_draw = now + 1.0;
                }
                int k = 0;
                while (k < nslot && slot[k].buf != px) k++;
                if (k == nslot) { if (nslot == 4) k = nslot = 0; else nslot++; slot[k].buf = px; slot[k].rev = 0; }
                if (slot[k].rev != rev) {                                              /* buffer is stale: copy the scene */
                    for (int y = 0; y < H; y++) memcpy(px + (size_t)y * stride, scene + (size_t)y * W, (size_t)W * 4);
                } else if (slot[k].ox >= 0) {                                          /* just wipe the old cursor */
                    int rx0, ry0, rw, rh; hu_cursor_rect(slot[k].ox, slot[k].oy, &rx0, &ry0, &rw, &rh);
                    for (int y = ry0 < 0 ? 0 : ry0; y < ry0 + rh && y < H; y++) {
                        int x0 = rx0 < 0 ? 0 : rx0, x1 = rx0 + rw < W ? rx0 + rw : W;
                        if (x1 > x0) memcpy(px + (size_t)y * stride + x0, scene + (size_t)y * W + x0, (size_t)(x1 - x0) * 4);
                    }
                }
                hu_draw_cursor(px, stride, W, H, cx, cy, swap);
                slot[k].rev = rev; slot[k].ox = cx; slot[k].oy = cy;
                hu_backend_present();
            }
            scene_dirty = cursor_dirty = 0;
        }
    }
    free(scene);
    hu_backend_close();
    return 0;
}
