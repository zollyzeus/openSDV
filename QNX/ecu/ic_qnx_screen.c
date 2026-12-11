/*
 * ic_qnx_screen.c — Instrument Cluster HMI on QNX Screen API
 *
 * Demonstrates QNX Screen API usage on a virtual display (stdbuf+sw backend):
 *   screen_create_context, screen_create_pixmap, screen_create_pixmap_buffer,
 *   screen_get_pixmap_property_pv (SCREEN_PROPERTY_POINTER),
 *   screen_get_pixmap_property_iv (SCREEN_PROPERTY_STRIDE),
 *   screen_post_pixmap, screen_destroy_pixmap, screen_destroy_context
 *
 * Renders vehicle data to an 800x480 RGBX8888 buffer in a QNX Screen pixmap.
 * Dumps the rendered frame to /tmp/ic_qnx_frame.raw for host retrieval:
 *
 *   ssh root@localhost -p 2222 "cat /tmp/ic_qnx_frame.raw" | \
 *     python3 -c "
 *       import sys; from PIL import Image
 *       d=sys.stdin.buffer.read()
 *       Image.frombuffer('RGBX',(800,480),d,'raw','RGBX',0,1).convert('RGB').save('ic_qnx.png')"
 *
 * Env vars (all optional): IC_SPEED, IC_RPM, IC_GEAR
 * Default signal state: speed=85 km/h, rpm=2500, gear=5(D)
 *
 * Build:
 *   qcc -Vgcc_ntox86_64 -Wall -O2 -o ic_qnx_screen ic_qnx_screen.c -lscreen -lslog2 -lsocket
 */

#include <screen/screen.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/slog2.h>
#include <errno.h>
#include <pthread.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#define IC_WIDTH  800
#define IC_HEIGHT 480

/* SOME/IP live signal state — updated by receiver thread, read by render loop */
#define SOMEIP_PORT      30500
#define CC_SERVICE_ID    0x0CC0
#define CC_METHOD_ID     0x8001
#define CC_NOTIF_LEN     22   /* 16-byte header + 6-byte payload */

static volatile int g_speed    = 85;
static volatile int g_cc_state = 0;
static volatile int g_target   = 0;
static pthread_mutex_t g_mtx   = PTHREAD_MUTEX_INITIALIZER;

/* Background thread: receive SOME/IP notifications from ADAS domain */
static void *someip_recv_thread(void *arg)
{
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) return NULL;

    struct sockaddr_in sa = {
        .sin_family      = AF_INET,
        .sin_port        = htons(SOMEIP_PORT),
        .sin_addr.s_addr = INADDR_ANY,
    };
    if (bind(sock, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
        close(sock); return NULL;
    }

    slog2f(NULL, 0, SLOG2_INFO,
           "ic_qnx_screen: SOME/IP receiver on :%d (waiting for ADAS svc 0x%04X)",
           SOMEIP_PORT, CC_SERVICE_ID);

    uint8_t pkt[64];
    while (1) {
        ssize_t n = recv(sock, pkt, sizeof(pkt), 0);
        if (n < (ssize_t)CC_NOTIF_LEN) continue;

        uint16_t svc = ((uint16_t)pkt[0] << 8) | pkt[1];
        uint16_t mid = ((uint16_t)pkt[2] << 8) | pkt[3];
        if (svc != CC_SERVICE_ID || mid != CC_METHOD_ID) continue;

        int speed  = ((uint16_t)pkt[16] << 8) | pkt[17];
        int cc_act = pkt[18] & 0x01;
        int target = ((uint16_t)pkt[19] << 8) | pkt[20];

        pthread_mutex_lock(&g_mtx);
        g_speed    = speed;
        g_cc_state = cc_act;
        g_target   = target;
        pthread_mutex_unlock(&g_mtx);
    }
    close(sock);
    return NULL;
}

/* RGBX8888: R=bits31-24, G=bits23-16, B=bits15-8, X=bits7-0 */
#define RGB(r,g,b) (((uint32_t)(r)<<24)|((uint32_t)(g)<<16)|((uint32_t)(b)<<8)|0xFFu)

/* palette */
#define COL_BG       RGB(0x12,0x14,0x20)
#define COL_PANEL    RGB(0x1A,0x1E,0x28)
#define COL_LABEL    RGB(0x80,0x97,0xB8)
#define COL_SPEED    RGB(0xE0,0xF0,0xFF)
#define COL_RPM      RGB(0x38,0xD9,0xA9)
#define COL_GEAR     RGB(0xF0,0xA8,0x30)
#define COL_ACCENT   RGB(0x4F,0x8E,0xF7)
#define COL_WARN     RGB(0xEF,0x44,0x44)
#define COL_BAR_BG   RGB(0x1E,0x2F,0x4A)
#define COL_STATUS   RGB(0x0D,0x11,0x20)
#define COL_MUTED    RGB(0x50,0x60,0x80)

/* ---- 5x7 bitmap font (row-major, bit4=leftmost pixel) ---- */
static const uint8_t FONT_DIGITS[10][7] = {
    {0x0E,0x11,0x11,0x11,0x11,0x11,0x0E}, /* 0 */
    {0x04,0x0C,0x04,0x04,0x04,0x04,0x0E}, /* 1 */
    {0x0E,0x11,0x01,0x06,0x08,0x10,0x1F}, /* 2 */
    {0x0E,0x11,0x01,0x06,0x01,0x11,0x0E}, /* 3 */
    {0x02,0x06,0x0A,0x12,0x1F,0x02,0x02}, /* 4 */
    {0x1F,0x10,0x1E,0x01,0x01,0x11,0x0E}, /* 5 */
    {0x06,0x08,0x10,0x1E,0x11,0x11,0x0E}, /* 6 */
    {0x1F,0x01,0x02,0x04,0x08,0x08,0x08}, /* 7 */
    {0x0E,0x11,0x11,0x0E,0x11,0x11,0x0E}, /* 8 */
    {0x0E,0x11,0x11,0x0F,0x01,0x02,0x0C}, /* 9 */
};

/* uppercase A-Z */
static const uint8_t FONT_ALPHA[26][7] = {
    {0x0E,0x11,0x11,0x1F,0x11,0x11,0x11}, /* A */
    {0x1E,0x11,0x11,0x1E,0x11,0x11,0x1E}, /* B */
    {0x0E,0x11,0x10,0x10,0x10,0x11,0x0E}, /* C */
    {0x1E,0x11,0x11,0x11,0x11,0x11,0x1E}, /* D */
    {0x1F,0x10,0x10,0x1E,0x10,0x10,0x1F}, /* E */
    {0x1F,0x10,0x10,0x1E,0x10,0x10,0x10}, /* F */
    {0x0E,0x11,0x10,0x17,0x11,0x11,0x0F}, /* G */
    {0x11,0x11,0x11,0x1F,0x11,0x11,0x11}, /* H */
    {0x0E,0x04,0x04,0x04,0x04,0x04,0x0E}, /* I */
    {0x07,0x02,0x02,0x02,0x02,0x12,0x0C}, /* J */
    {0x11,0x12,0x14,0x18,0x14,0x12,0x11}, /* K */
    {0x10,0x10,0x10,0x10,0x10,0x10,0x1F}, /* L */
    {0x11,0x1B,0x15,0x11,0x11,0x11,0x11}, /* M */
    {0x11,0x19,0x15,0x13,0x11,0x11,0x11}, /* N */
    {0x0E,0x11,0x11,0x11,0x11,0x11,0x0E}, /* O */
    {0x1E,0x11,0x11,0x1E,0x10,0x10,0x10}, /* P */
    {0x0E,0x11,0x11,0x11,0x15,0x12,0x0D}, /* Q */
    {0x1E,0x11,0x11,0x1E,0x14,0x12,0x11}, /* R */
    {0x0F,0x10,0x10,0x0E,0x01,0x01,0x1E}, /* S */
    {0x1F,0x04,0x04,0x04,0x04,0x04,0x04}, /* T */
    {0x11,0x11,0x11,0x11,0x11,0x11,0x0E}, /* U */
    {0x11,0x11,0x11,0x11,0x11,0x0A,0x04}, /* V */
    {0x11,0x11,0x11,0x15,0x15,0x1B,0x11}, /* W */
    {0x11,0x11,0x0A,0x04,0x0A,0x11,0x11}, /* X */
    {0x11,0x11,0x0A,0x04,0x04,0x04,0x04}, /* Y */
    {0x1F,0x01,0x02,0x04,0x08,0x10,0x1F}, /* Z */
};

static const uint8_t FONT_SPACE[7]  = {0,0,0,0,0,0,0};
static const uint8_t FONT_SLASH[7]  = {0x01,0x01,0x02,0x04,0x08,0x10,0x10};
static const uint8_t FONT_PIPE[7]   = {0x04,0x04,0x04,0x04,0x04,0x04,0x04};
static const uint8_t FONT_DOT[7]    = {0x00,0x00,0x00,0x00,0x00,0x00,0x04};

static const uint8_t *glyph_for(char c) {
    if (c >= '0' && c <= '9') return FONT_DIGITS[c - '0'];
    if (c >= 'A' && c <= 'Z') return FONT_ALPHA[c - 'A'];
    if (c >= 'a' && c <= 'z') return FONT_ALPHA[c - 'a'];
    if (c == '/') return FONT_SLASH;
    if (c == '|') return FONT_PIPE;
    if (c == '.') return FONT_DOT;
    return FONT_SPACE;
}

/* ---- pixel primitives ---- */
static inline void fill_rect(uint32_t *px, int stride_px, int x, int y, int w, int h, uint32_t c) {
    for (int row = y; row < y + h; row++)
        for (int col = x; col < x + w; col++)
            if (row >= 0 && row < IC_HEIGHT && col >= 0 && col < IC_WIDTH)
                px[row * stride_px + col] = c;
}

static void draw_char(uint32_t *px, int stride_px, int x, int y, char ch, int scale, uint32_t fg) {
    const uint8_t *g = glyph_for(ch);
    for (int row = 0; row < 7; row++) {
        for (int col = 0; col < 5; col++) {
            if (g[row] & (0x10u >> col))
                fill_rect(px, stride_px, x + col * scale, y + row * scale, scale, scale, fg);
        }
    }
}

static void draw_string(uint32_t *px, int stride_px, int x, int y, const char *s, int scale, uint32_t fg) {
    int advance = (5 + 1) * scale;
    for (; *s; s++, x += advance)
        draw_char(px, stride_px, x, y, *s, scale, fg);
}

static void draw_number(uint32_t *px, int stride_px, int x, int y, int value, int digits, int scale, uint32_t fg) {
    int advance = (5 + 1) * scale;
    for (int i = digits - 1; i >= 0; i--) {
        draw_char(px, stride_px, x + i * advance, y, '0' + (value % 10), scale, fg);
        value /= 10;
    }
}

static void draw_circle(uint32_t *px, int stride_px, int cx, int cy, int r, uint32_t c) {
    for (int dy = -r; dy <= r; dy++)
        for (int dx = -r; dx <= r; dx++)
            if (dx * dx + dy * dy <= r * r)
                fill_rect(px, stride_px, cx + dx, cy + dy, 1, 1, c);
}

/* ---- IC cluster render ---- */
static void render_cluster(uint32_t *px, int stride_px, int speed, int rpm, int gear) {
    /* background */
    fill_rect(px, stride_px, 0, 0, IC_WIDTH, IC_HEIGHT, COL_BG);

    /* ---- speed panel ---- */
    fill_rect(px, stride_px, 20, 20, 240, 200, COL_PANEL);
    draw_string(px, stride_px, 30, 30, "SPEED", 2, COL_LABEL);
    draw_number(px, stride_px, 40, 60, speed, 3, 8, COL_SPEED);
    draw_string(px, stride_px, 55, 165, "km/h", 2, COL_ACCENT);
    fill_rect(px, stride_px, 25, 200, 230, 8, COL_ACCENT);

    /* ---- rpm panel ---- */
    fill_rect(px, stride_px, 300, 20, 240, 200, COL_PANEL);
    draw_string(px, stride_px, 310, 30, "RPM", 2, COL_LABEL);
    draw_number(px, stride_px, 310, 60, rpm, 4, 6, COL_RPM);
    /* rpm bar track */
    fill_rect(px, stride_px, 310, 170, 180, 8, COL_BAR_BG);
    /* rpm bar fill */
    int bar_w = (rpm * 180) / 8000;
    if (bar_w > 0) fill_rect(px, stride_px, 310, 170, bar_w, 8, COL_RPM);

    /* ---- gear panel ---- */
    fill_rect(px, stride_px, 580, 20, 180, 200, COL_PANEL);
    draw_string(px, stride_px, 590, 30, "GEAR", 2, COL_LABEL);
    {
        char g_char;
        switch (gear) {
            case 0:  g_char = 'P'; break;
            case 1:  g_char = 'R'; break;
            case 2:  g_char = 'N'; break;
            case 5:  g_char = 'D'; break;
            default: g_char = (char)('0' + (gear > 0 && gear < 10 ? gear : 0)); break;
        }
        draw_char(px, stride_px, 614, 65, g_char, 12, COL_GEAR);
    }

    /* ---- telltale row ---- */
    fill_rect(px, stride_px, 20, 250, 740, 80, COL_PANEL);
    static const char *tt_labels[] = {"ABS","ESC","TPMS","HSA","FOG","BEAM"};
    int tt_x[] = {50, 140, 230, 320, 410, 500};
    for (int i = 0; i < 6; i++) {
        draw_circle(px, stride_px, tt_x[i], 285, 20, COL_WARN);
        int lw = (int)strlen(tt_labels[i]) * 6; /* approx label width at scale=1 */
        draw_string(px, stride_px, tt_x[i] - lw / 2, 312, tt_labels[i], 1, COL_LABEL);
    }

    /* ---- status bar ---- */
    fill_rect(px, stride_px, 0, 436, IC_WIDTH, 44, COL_STATUS);
    fill_rect(px, stride_px, 0, 432, IC_WIDTH, 4, COL_ACCENT);
    draw_string(px, stride_px, 110, 450, "openSDV | QNX Screen API | SIL", 2, COL_ACCENT);
}

int main(void) {
    int speed = 85, rpm = 2500, gear = 5;
    const char *ev;
    if ((ev = getenv("IC_SPEED"))) { speed = atoi(ev); g_speed = speed; }
    if ((ev = getenv("IC_RPM")))   rpm   = atoi(ev);
    if ((ev = getenv("IC_GEAR")))  gear  = atoi(ev);

    /* Start SOME/IP receiver thread for live data from ADAS domain */
    pthread_t recv_tid;
    pthread_create(&recv_tid, NULL, someip_recv_thread, NULL);

    /* ---- QNX Screen context ---- */
    screen_context_t ctx;
    if (screen_create_context(&ctx, SCREEN_APPLICATION_CONTEXT) != 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "ic_qnx_screen: screen_create_context failed: %s", strerror(errno));
        fprintf(stderr, "ic_qnx_screen: screen_create_context failed: %s\n", strerror(errno));
        return 1;
    }
    slog2f(NULL, 0, SLOG2_INFO, "ic_qnx_screen: Screen context created (stdbuf backend)");

    /* ---- Create pixmap for offscreen rendering ---- */
    screen_pixmap_t pix;
    if (screen_create_pixmap(&pix, ctx) != 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "ic_qnx_screen: screen_create_pixmap failed: %s", strerror(errno));
        screen_destroy_context(ctx);
        return 1;
    }

    int fmt   = SCREEN_FORMAT_RGBX8888;
    int usage = SCREEN_USAGE_WRITE | SCREEN_USAGE_NATIVE;
    int size[2] = {IC_WIDTH, IC_HEIGHT};

    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_FORMAT, &fmt);
    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_USAGE,  &usage);
    screen_set_pixmap_property_iv(pix, SCREEN_PROPERTY_SIZE,   size);

    if (screen_create_pixmap_buffer(pix) != 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "ic_qnx_screen: screen_create_pixmap_buffer failed: %s", strerror(errno));
        screen_destroy_pixmap(pix);
        screen_destroy_context(ctx);
        return 1;
    }

    /* Get buffer pointer and stride */
    screen_buffer_t buf;
    if (screen_get_pixmap_property_pv(pix, SCREEN_PROPERTY_RENDER_BUFFERS, (void **)&buf) != 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "ic_qnx_screen: get render buffers failed: %s", strerror(errno));
        screen_destroy_pixmap(pix);
        screen_destroy_context(ctx);
        return 1;
    }

    void *ptr = NULL;
    int stride = 0;
    screen_get_buffer_property_pv(buf, SCREEN_PROPERTY_POINTER, &ptr);
    screen_get_buffer_property_iv(buf, SCREEN_PROPERTY_STRIDE,  &stride);

    if (!ptr || stride <= 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "ic_qnx_screen: null buffer pointer or zero stride");
        screen_destroy_pixmap(pix);
        screen_destroy_context(ctx);
        return 1;
    }

    int stride_px = stride / (int)sizeof(uint32_t);
    uint32_t *px  = (uint32_t *)ptr;

    slog2f(NULL, 0, SLOG2_INFO, "ic_qnx_screen: pixmap buffer ready — %dx%d stride=%d speed=%d rpm=%d gear=%d",
           IC_WIDTH, IC_HEIGHT, stride, speed, rpm, gear);

    /* ---- Render loop — 200 ms tick, picks up SOME/IP live data ---- */
    for (;;) {
        /* Prefer SOME/IP live values; fall back to env / defaults */
        pthread_mutex_lock(&g_mtx);
        speed = g_speed;
        pthread_mutex_unlock(&g_mtx);

        /* env-var overrides still respected if set explicitly */
        if ((ev = getenv("IC_RPM")))  rpm  = atoi(ev);
        if ((ev = getenv("IC_GEAR"))) gear = atoi(ev);

        render_cluster(px, stride_px, speed, rpm, gear);

        /* Dump raw frame for host capture (atomic write via tmp file) */
        FILE *f = fopen("/tmp/ic_qnx_frame.raw.tmp", "wb");
        if (f) {
            for (int row = 0; row < IC_HEIGHT; row++)
                fwrite(px + row * stride_px, sizeof(uint32_t), IC_WIDTH, f);
            fclose(f);
            rename("/tmp/ic_qnx_frame.raw.tmp", "/tmp/ic_qnx_frame.raw");
        }

        usleep(200000); /* 200 ms — responsive without hammering CPU */
    }

    screen_destroy_pixmap(pix);
    screen_destroy_context(ctx);
    return 0;
}
