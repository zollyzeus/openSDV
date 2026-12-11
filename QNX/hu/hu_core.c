#include "hu_core.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned short cp; unsigned char w, h; short ox, oy, adv; unsigned int off; } hu_glyph_t;
#include "hu_fonts.inc"   /* Roboto (Apache 2.0), anti-aliased glyphs baked at 1.5x design size; see tools/gen_fonts.py */

/* Buttons in design coordinates (1280x720). Climate card on the left, cruise card on the right.
 * The +/- buttons are circles: the rectangle is the bounding square of the circle. */
const hu_btn_t HU_BUTTONS[HU_BTN_COUNT] = {
    [HU_BTN_TEMP_DN]   = {  86, 226,  88,  88, "-" },
    [HU_BTN_TEMP_UP]   = { 486, 226,  88,  88, "+" },
    [HU_BTN_AC]        = {  76, 396, 508,  72, "AC" },
    [HU_BTN_FAN_DN]    = {  86, 540,  72,  72, "-" },
    [HU_BTN_FAN_UP]    = { 502, 540,  72,  72, "+" },
    [HU_BTN_CC_DEC]    = { 692, 566,  76,  76, "-5" },
    [HU_BTN_CC_SET]    = { 776, 566,  96,  76, "SET" },
    [HU_BTN_CC_RES]    = { 880, 566,  96,  76, "RES" },
    [HU_BTN_CC_CANCEL] = { 984, 566, 140,  76, "CANCEL" },
    [HU_BTN_CC_INC]    = {1132, 566,  76,  76, "+5" },
};

/* ---- SOME/IP codec -------------------------------------------------------------------------- */
int hu_build_event(uint8_t o[HU_PKT_LEN], uint16_t ev, uint8_t v, uint16_t session)
{
    o[0] = HU_SVC >> 8; o[1] = HU_SVC & 0xFF; o[2] = ev >> 8; o[3] = ev & 0xFF;
    o[4] = o[5] = o[6] = 0; o[7] = 9;                 /* length: 8 header bytes after the length field + 1 payload */
    o[8] = 0; o[9] = 1;                               /* client id */
    o[10] = session >> 8; o[11] = session & 0xFF;
    o[12] = 1; o[13] = 1; o[14] = 0x02; o[15] = 0x00; /* protocol, interface, NOTIFICATION, OK */
    o[16] = v;
    return HU_PKT_LEN;
}

int hu_parse_event(const uint8_t *p, int n, uint16_t *ev, uint8_t *v)
{
    if (n < HU_PKT_LEN || p[14] != 0x02 || (uint16_t)((p[0] << 8) | p[1]) != HU_SVC) return 0;
    *ev = (uint16_t)((p[2] << 8) | p[3]);
    *v = p[16];
    return 1;
}

int hu_apply_event(hu_state_t *s, uint16_t ev, uint8_t v, double now)
{
    hu_state_t old = *s;
    switch (ev) {
    case HU_EV_TEMP:
        if (v < HU_TEMP_MIN || v > HU_TEMP_MAX) return 0;
        s->temp = v; s->have_climate = 1; break;
    case HU_EV_AC:  s->ac = v & 1; s->have_climate = 1; break;
    case HU_EV_FAN: s->fan = v > HU_FAN_MAX ? HU_FAN_MAX : v; s->have_climate = 1; break;
    case HU_EV_CC_STATE: s->cc_state = v ? 1 : 0; s->have_cc = 1; break;
    case HU_EV_CC_SPD:   s->cc_set = v; s->have_cc = 1; break;
    default: return 0;
    }
    s->last_rx_s = now;
    return s->temp != old.temp || s->ac != old.ac || s->fan != old.fan || s->cc_state != old.cc_state ||
           s->cc_set != old.cc_set || s->have_climate != old.have_climate || s->have_cc != old.have_cc;
}

int hu_button_action(int b, const hu_state_t *s, uint16_t *ev, uint8_t *v)
{
    int t = s->have_climate ? s->temp : 22, f = s->have_climate ? s->fan : 0;
    switch (b) {
    case HU_BTN_TEMP_DN: *ev = HU_EV_TEMP; *v = t > HU_TEMP_MIN ? t - 1 : HU_TEMP_MIN; return 1;
    case HU_BTN_TEMP_UP: *ev = HU_EV_TEMP; *v = t < HU_TEMP_MAX ? t + 1 : HU_TEMP_MAX; return 1;
    case HU_BTN_AC:      *ev = HU_EV_AC;   *v = s->ac ? 0 : 1; return 1;
    case HU_BTN_FAN_DN:  *ev = HU_EV_FAN;  *v = f > 0 ? f - 1 : 0; return 1;
    case HU_BTN_FAN_UP:  *ev = HU_EV_FAN;  *v = f < HU_FAN_MAX ? f + 1 : HU_FAN_MAX; return 1;
    case HU_BTN_CC_SET:    *ev = HU_EV_CC_CMD; *v = 1; return 1;
    case HU_BTN_CC_RES:    *ev = HU_EV_CC_CMD; *v = 2; return 1;
    case HU_BTN_CC_CANCEL: *ev = HU_EV_CC_CMD; *v = 3; return 1;
    case HU_BTN_CC_INC:    *ev = HU_EV_CC_CMD; *v = 4; return 1;
    case HU_BTN_CC_DEC:    *ev = HU_EV_CC_CMD; *v = 5; return 1;
    }
    return 0;
}

/* ---- layout helpers: design coordinates -> physical, centred with uniform scale ---------------- */
typedef struct { float s; int ox, oy, W, H; uint32_t *px; int stride, swap; } ctx_t;

static void ctx_init(ctx_t *c, uint32_t *px, int stride, int W, int H, int swap)
{
    float sx = (float)W / HU_DESIGN_W, sy = (float)H / HU_DESIGN_H;
    c->s = sx < sy ? sx : sy;
    c->ox = (int)((W - HU_DESIGN_W * c->s) / 2); c->oy = (int)((H - HU_DESIGN_H * c->s) / 2);
    c->W = W; c->H = H; c->px = px; c->stride = stride; c->swap = swap;
}

int hu_hit_test(int x, int y, int W, int H)
{
    ctx_t c; ctx_init(&c, 0, 0, W, H, 0);
    float dx = (x - c.ox) / c.s, dy = (y - c.oy) / c.s;
    for (int i = 0; i < HU_BTN_COUNT; i++) {
        const hu_btn_t *b = &HU_BUTTONS[i];
        if (dx >= b->x && dx < b->x + b->w && dy >= b->y && dy < b->y + b->h) return i;
    }
    return HU_BTN_NONE;
}

static uint32_t pk(const ctx_t *c, uint32_t rgb)   /* 0xRRGGBB -> pixel; memory order R,G,B,X unless swapped */
{
    uint32_t r = (rgb >> 16) & 0xFF, g = (rgb >> 8) & 0xFF, b = rgb & 0xFF;
    return c->swap ? (0xFFu << 24) | (r << 16) | (g << 8) | b : (0xFFu << 24) | (b << 16) | (g << 8) | r;
}

/* ---- renderer: anti-aliased rounded shapes, arcs and Roboto text, all in design coordinates ------ */
#define BG0     0x0A0E17
#define BG1     0x131B2C
#define BARBG   0x0C111C
#define CARD    0x141C2D
#define BORDER  0x26324D
#define TXT     0xE8EEF8
#define MUTED   0x7F8EA8
#define ACCENT  0x4C8DFF
#define GOOD    0x2DD4A7
#define DANGER  0xEF5350
#define BTNFILL 0x1B2640
#define BTNRING 0x2C3B5E
#define TRACK   0x243049

static inline float clampf(float v) { return v < 0.f ? 0.f : v > 1.f ? 1.f : v; }

static uint32_t mix(uint32_t a, uint32_t b, float t)
{
    uint32_t o = 0;
    for (int sh = 16; sh >= 0; sh -= 8) {
        float x = (float)((a >> sh) & 255), y = (float)((b >> sh) & 255);
        o |= (uint32_t)(x + (y - x) * t + 0.5f) << sh;
    }
    return o;
}

static void blend(ctx_t *c, int x, int y, uint32_t rgb, float a)
{
    if (a <= 0.f || x < 0 || y < 0 || x >= c->W || y >= c->H) return;
    uint32_t *p = &c->px[y * c->stride + x], v = *p;
    if (a >= 0.999f) { *p = pk(c, rgb); return; }
    uint32_t cur = c->swap ? (v & 0xFFFFFF) : ((v & 0xFF) << 16) | (v & 0xFF00) | ((v >> 16) & 0xFF);
    *p = pk(c, mix(cur, rgb, a > 1.f ? 1.f : a));
}

typedef struct { float cx, cy, hw, hh, r; } rr_t;

/* Rounded rectangle. ring > 0 draws only an outline of that thickness; soft > 0 draws a blurred shadow shape. */
static void rrect(ctx_t *c, float x, float y, float w, float h, float r, uint32_t rgb, float alpha,
                  float ring, float soft)
{
    float s = c->s, pad = soft * s + 2.f;
    rr_t q = { c->ox + (x + w / 2) * s, c->oy + (y + h / 2) * s, w * s / 2, h * s / 2, r * s };
    if (q.r > q.hw) q.r = q.hw;
    if (q.r > q.hh) q.r = q.hh;
    int x0 = (int)floorf(q.cx - q.hw - pad), x1 = (int)ceilf(q.cx + q.hw + pad);
    int y0 = (int)floorf(q.cy - q.hh - pad), y1 = (int)ceilf(q.cy + q.hh + pad);
    /* The interior of a large shape is the bulk of the work. On rows that cross its straight part the interior is one
     * contiguous span: fill it directly for solid shapes, skip it for outlines and shadows (a shadow's interior is
     * hidden by the shape drawn over it). Only the edge pixels pay for the distance computation. */
    int solid = ring <= 0 && soft <= 0;
    float skip_in = ring > 0 ? ring * s + 0.5f : soft > 0 ? (soft * 0.5f + 10.f) * s : 0.5f;
    float ix = q.hw - q.r, iy = q.hh - q.r, lim = q.hw - skip_in;
    for (int j = y0; j < y1; j++) {
        float fy = fabsf(j + 0.5f - q.cy) - iy;
        int ilo = 1, ihi = 0;                                           /* empty span */
        if (fy <= 0 && skip_in < q.r) { ilo = (int)ceilf(q.cx - lim - 0.5f); ihi = (int)floorf(q.cx + lim - 0.5f); }
        if (solid && j >= 0 && j < c->H) {
            int a = ilo < x0 ? x0 : ilo, b = ihi < x1 - 1 ? ihi : x1 - 1;
            if (a < 0) a = 0;
            if (b >= c->W) b = c->W - 1;
            if (alpha >= 0.999f) { uint32_t v = pk(c, rgb), *row = &c->px[j * c->stride]; for (int i = a; i <= b; i++) row[i] = v; }
            else for (int i = a; i <= b; i++) blend(c, i, j, rgb, alpha);
        }
        for (int i = x0; i < x1; i++) {
            if (i >= ilo && i <= ihi) { i = ihi; continue; }
            float fx = fabsf(i + 0.5f - q.cx) - ix, d;
            if (fx <= 0 && fy <= 0) d = (fx > fy ? fx : fy) - q.r;
            else { float mx = fx > 0 ? fx : 0, my = fy > 0 ? fy : 0;
                   d = sqrtf(mx * mx + my * my) + fminf(fmaxf(fx, fy), 0.f) - q.r; }
            float cov;
            if (soft > 0) { if (d < -skip_in) continue; cov = clampf(0.5f - d / (soft * s)); }
            else if (ring > 0) { if (d < -skip_in) continue; cov = clampf(0.5f - d) - clampf(0.5f - (d + ring * s)); }
            else cov = clampf(0.5f - d);
            blend(c, i, j, rgb, cov * alpha);
        }
    }
}

static void circle(ctx_t *c, float cx, float cy, float d, uint32_t rgb, float alpha)
{
    rrect(c, cx - d / 2, cy - d / 2, d, d, d / 2, rgb, alpha, 0, 0);
}

static void arc(ctx_t *c, float cx, float cy, float rmid, float thick, float a0, float sweep, uint32_t rgb)
{
    float s = c->s, px = c->ox + cx * s, py = c->oy + cy * s, rm = rmid * s, th = thick * s;
    int x0 = (int)(px - rm - th), x1 = (int)(px + rm + th) + 1, y0 = (int)(py - rm - th), y1 = (int)(py + rm + th) + 1;
    for (int j = y0; j < y1; j++)
        for (int i = x0; i < x1; i++) {
            float dx = i + 0.5f - px, dy = j + 0.5f - py, r2 = dx * dx + dy * dy;
            float lo = rm - th / 2 - 1.f, hi = rm + th / 2 + 1.f;
            if (r2 < lo * lo || r2 > hi * hi) continue;
            float rr = sqrtf(r2);
            float cov = clampf(0.5f - (fabsf(rr - rm) - th / 2));
            if (cov <= 0.f) continue;
            float t = fmodf(atan2f(dy, dx) * 57.29578f - a0 + 720.f, 360.f);
            if (t > 180.f + sweep / 2) t -= 360.f;
            cov *= clampf(0.5f + fminf(t, sweep - t) * 0.0174533f * rr);
            blend(c, i, j, rgb, cov);
        }
    for (int e = 0; e < 2; e++) {                              /* round end caps */
        float a = (a0 + (e ? sweep : 0)) * 0.0174533f;
        circle(c, cx + rmid * cosf(a), cy + rmid * sinf(a), thick, rgb, 1.f);
    }
}

/* ---- text ---- */
typedef struct { int asc; const hu_glyph_t *g; int n; const char *b64; unsigned blobn; uint8_t *a; } face_t;
enum { F_SMALL, F_MED, F_LARGE, F_HERO, F_HERO2, F_COUNT };
static face_t faces[F_COUNT];

static uint8_t *b64dec(const char *s, unsigned n)
{
    int t[256]; memset(t, -1, sizeof t);
    const char *al = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    for (int i = 0; i < 64; i++) t[(unsigned char)al[i]] = i;
    uint8_t *o = malloc(n + 4); unsigned k = 0; uint32_t acc = 0; int bits = 0;
    for (; *s; s++) {
        int v = t[(unsigned char)*s]; if (v < 0) continue;
        acc = (acc << 6) | (uint32_t)v; bits += 6;
        if (bits >= 8) { bits -= 8; if (k < n) o[k++] = (uint8_t)(acc >> bits); }
    }
    return o;
}

#define FACE(F, NAME) faces[F] = (face_t){ FACE_##NAME##_ASC, FACE_##NAME##_G, \
    (int)(sizeof FACE_##NAME##_G / sizeof FACE_##NAME##_G[0]), FACE_##NAME##_B64, FACE_##NAME##_BLOB, 0 }

static void faces_init(void)
{
    if (faces[0].a) return;
    FACE(F_SMALL, SMALL); FACE(F_MED, MED); FACE(F_LARGE, LARGE); FACE(F_HERO, HERO); FACE(F_HERO2, HERO2);
    for (int i = 0; i < F_COUNT; i++) faces[i].a = b64dec(faces[i].b64, faces[i].blobn);
}

static const hu_glyph_t *gfind(const face_t *f, unsigned cp)
{
    for (int i = 0; i < f->n; i++) if (f->g[i].cp == cp) return &f->g[i];
    return 0;
}

static unsigned next_cp(const char **s)     /* UTF-8 (1 or 2 byte) -> code point */
{
    const unsigned char *p = (const unsigned char *)*s;
    if (p[0] >= 0xC2 && p[0] < 0xE0 && p[1]) { *s += 2; return ((p[0] & 0x1Fu) << 6) | (p[1] & 0x3Fu); }
    *s += 1; return p[0];
}

static float text_w(ctx_t *c, int fi, const char *s, float track)          /* design units */
{
    float w = 0, K = c->s / 1.5f; int n = 0;
    while (*s) {
        const hu_glyph_t *g = gfind(&faces[fi], next_cp(&s));
        w += (g ? g->adv : 8) * K / c->s; n++;
    }
    return w + (n > 1 ? (n - 1) * track : 0);
}

static float gpix(const uint8_t *a, int w, int h, int x, int y)
{
    return (x < 0 || y < 0 || x >= w || y >= h) ? 0.f : a[y * w + x];
}

static void glyph_blit(ctx_t *c, const face_t *f, const hu_glyph_t *g, float penx, float basey, uint32_t rgb, float alpha)
{
    if (!g->w || !g->h) return;
    float K = c->s / 1.5f, x0 = penx + g->ox * K, y0 = basey + g->oy * K;
    int ix0 = (int)floorf(x0), iy0 = (int)floorf(y0), ix1 = (int)ceilf(x0 + g->w * K), iy1 = (int)ceilf(y0 + g->h * K);
    int ns = K < 0.75f ? (int)ceilf(1.f / K) : 1; if (ns > 4) ns = 4;
    const uint8_t *a = f->a + g->off;
    for (int y = iy0; y < iy1; y++)
        for (int x = ix0; x < ix1; x++) {
            float acc = 0;
            for (int sy = 0; sy < ns; sy++)
                for (int sx = 0; sx < ns; sx++) {
                    float fx = ((x + (sx + .5f) / ns) - x0) / K - .5f, fy = ((y + (sy + .5f) / ns) - y0) / K - .5f;
                    int ax = (int)floorf(fx), ay = (int)floorf(fy); float tx = fx - ax, ty = fy - ay;
                    acc += (gpix(a, g->w, g->h, ax, ay) * (1 - tx) + gpix(a, g->w, g->h, ax + 1, ay) * tx) * (1 - ty) +
                           (gpix(a, g->w, g->h, ax, ay + 1) * (1 - tx) + gpix(a, g->w, g->h, ax + 1, ay + 1) * tx) * ty;
                }
            blend(c, x, y, rgb, acc / (ns * ns * 255.f) * alpha);
        }
}

/* align: 0 = x is the left edge, 1 = centred on x, 2 = x is the right edge. base = baseline y. */
static void dtext(ctx_t *c, int fi, float x, float base, const char *s, uint32_t rgb, int align, float track)
{
    float w = text_w(c, fi, s, track);
    float pen = c->ox + (align == 1 ? x - w / 2 : align == 2 ? x - w : x) * c->s, K = c->s / 1.5f;
    float by = c->oy + base * c->s;
    while (*s) {
        const hu_glyph_t *g = gfind(&faces[fi], next_cp(&s));
        if (g) glyph_blit(c, &faces[fi], g, pen, by, rgb, 1.f);
        pen += (g ? g->adv : 8) * K + track * c->s;
    }
}

/* ---- widgets ---- */
static void card(ctx_t *c, float x, float y, float w, float h)
{
    rrect(c, x, y + 10, w, h, 30, 0x000000, 0.45f, 0, 22);
    rrect(c, x, y, w, h, 30, CARD, 1.f, 0, 0);
    rrect(c, x, y, w, h, 30, BORDER, 1.f, 1.5f, 0);
}

static void round_button(ctx_t *c, int i, int pressed, int plus)
{
    const hu_btn_t *b = &HU_BUTTONS[i];
    float cx = b->x + b->w / 2.f, cy = b->y + b->h / 2.f, d = (float)b->w;
    circle(c, cx, cy, d, pressed ? ACCENT : BTNFILL, 1.f);
    rrect(c, cx - d / 2, cy - d / 2, d, d, d / 2, pressed ? 0x8DB5FF : BTNRING, 1.f, 1.5f, 0);
    float arm = d * 0.15f;
    rrect(c, cx - arm, cy - 2, arm * 2, 4, 2, TXT, 1.f, 0, 0);
    if (plus) rrect(c, cx - 2, cy - arm, 4, arm * 2, 2, TXT, 1.f, 0, 0);
}

static void pill_button(ctx_t *c, int i, int pressed, const char *label, int primary, int danger)
{
    const hu_btn_t *b = &HU_BUTTONS[i];
    uint32_t fill = primary ? ACCENT : BTNFILL, ring = primary ? 0x8DB5FF : danger ? DANGER : BTNRING;
    uint32_t fg = danger ? DANGER : TXT;
    if (pressed) { fill = primary ? 0x78A8FF : danger ? 0x3A1F29 : ACCENT; ring = 0x8DB5FF; fg = TXT; }
    rrect(c, (float)b->x, (float)b->y, (float)b->w, (float)b->h, b->h / 2.f, fill, 1.f, 0, 0);
    rrect(c, (float)b->x, (float)b->y, (float)b->w, (float)b->h, b->h / 2.f, ring, 1.f, 1.5f, 0);
    dtext(c, F_MED, b->x + b->w / 2.f, b->y + b->h / 2.f + 10, label, fg, 1, 0.5f);
}

void hu_render_scene(uint32_t *px, int stride, int W, int H, const hu_state_t *s, int pressed,
                     int swap, const char *hub_label, double now)
{
    ctx_t c; ctx_init(&c, px, stride, W, H, swap);
    faces_init();
    char t[64];
    for (int y = 0; y < H; y++) {                                       /* vertical gradient background */
        uint32_t v = pk(&c, mix(BG0, BG1, H > 1 ? (float)y / (H - 1) : 0.f));
        for (int x = 0; x < W; x++) px[y * stride + x] = v;
    }

    /* title bar */
    rrect(&c, 0, 0, HU_DESIGN_W, 72, 0, BARBG, 1.f, 0, 0);
    rrect(&c, 0, 72, HU_DESIGN_W, 1, 0, BORDER, 1.f, 0, 0);
    dtext(&c, F_LARGE, 40, 52, "openSDV", TXT, 0, 0);
    float bx = 40 + text_w(&c, F_LARGE, "openSDV", 0) + 14;
    dtext(&c, F_MED, bx, 51, "Head Unit", MUTED, 0, 0);
    float px0 = bx + text_w(&c, F_MED, "Head Unit", 0) + 26, pw = text_w(&c, F_SMALL, "QNX 8.0", 1.f) + 30;
    rrect(&c, px0, 20, pw, 32, 16, ACCENT, 0.16f, 0, 0);
    rrect(&c, px0, 20, pw, 32, 16, ACCENT, 1.f, 1.5f, 0);
    dtext(&c, F_SMALL, px0 + pw / 2, 43, "QNX 8.0", ACCENT, 1, 1.f);

    double age = s->last_rx_s > 0 ? now - s->last_rx_s : -1;
    snprintf(t, sizeof t, "Hub %s", hub_label);
    dtext(&c, F_SMALL, 1240, 31, t, MUTED, 2, 0);
    if (age < 0) snprintf(t, sizeof t, "Waiting for hub"); else snprintf(t, sizeof t, "Updated %d s ago", (int)age);
    uint32_t sc = age < 0 ? 0xF5A524 : GOOD;
    dtext(&c, F_SMALL, 1240, 57, t, sc, 2, 0);
    circle(&c, 1240 - text_w(&c, F_SMALL, t, 0) - 14, 51, 9, sc, 1.f);

    /* climate card */
    card(&c, 40, 96, 580, 568);
    dtext(&c, F_SMALL, 76, 142, "CLIMATE", MUTED, 0, 2.5f);
    if (s->have_climate) snprintf(t, sizeof t, "%d", s->temp); else snprintf(t, sizeof t, "--");
    float nw = text_w(&c, F_HERO, t, 0), uw = text_w(&c, F_LARGE, "\xC2\xB0" "C", 0), left = 330 - (nw + 10 + uw) / 2;
    dtext(&c, F_HERO, left, 330, t, TXT, 0, 0);
    dtext(&c, F_LARGE, left + nw + 10, 262, "\xC2\xB0" "C", MUTED, 0, 0);
    dtext(&c, F_SMALL, 330, 362, "TARGET TEMPERATURE", MUTED, 1, 1.5f);
    round_button(&c, HU_BTN_TEMP_DN, pressed == HU_BTN_TEMP_DN, 0);
    round_button(&c, HU_BTN_TEMP_UP, pressed == HU_BTN_TEMP_UP, 1);

    const hu_btn_t *ab = &HU_BUTTONS[HU_BTN_AC];
    rrect(&c, (float)ab->x, (float)ab->y, (float)ab->w, (float)ab->h, 22, pressed == HU_BTN_AC ? 0x233252 : 0x192238, 1.f, 0, 0);
    rrect(&c, (float)ab->x, (float)ab->y, (float)ab->w, (float)ab->h, 22, BTNRING, 1.f, 1.5f, 0);
    dtext(&c, F_MED, ab->x + 26, ab->y + ab->h / 2 + 10, "Air conditioning", TXT, 0, 0);
    dtext(&c, F_SMALL, 466, ab->y + ab->h / 2 + 7, s->ac ? "ON" : "OFF", s->ac ? GOOD : MUTED, 2, 1.f);
    float ty = ab->y + ab->h / 2.f;
    rrect(&c, 484, ty - 22, 84, 44, 22, s->ac ? GOOD : 0x2B3650, 1.f, 0, 0);
    circle(&c, s->ac ? 546.f : 506.f, ty, 36, s->ac ? 0xF4F7FC : 0x93A1BC, 1.f);

    dtext(&c, F_SMALL, 76, 526, "FAN SPEED", MUTED, 0, 2.5f);
    if (s->have_climate && s->fan > 0) snprintf(t, sizeof t, "%d / %d", s->fan, HU_FAN_MAX); else snprintf(t, sizeof t, "OFF");
    dtext(&c, F_SMALL, 584, 526, t, s->have_climate && s->fan > 0 ? TXT : MUTED, 2, 0);
    round_button(&c, HU_BTN_FAN_DN, pressed == HU_BTN_FAN_DN, 0);
    round_button(&c, HU_BTN_FAN_UP, pressed == HU_BTN_FAN_UP, 1);
    for (int i = 0; i < HU_FAN_MAX; i++) {
        float h = 18.f + i * 10.f;
        rrect(&c, 192.f + i * 58, 606.f - h, 44, h, 9, (s->have_climate && i < s->fan) ? GOOD : 0x2A3550, 1.f, 0, 0);
    }

    /* cruise card */
    card(&c, 660, 96, 580, 568);
    dtext(&c, F_SMALL, 696, 142, "CRUISE CONTROL", MUTED, 0, 2.5f);
    int on = s->have_cc && s->cc_state;
    const char *chip = !s->have_cc ? "NO DATA" : on ? "ACTIVE" : "STANDBY";
    uint32_t cc = on ? GOOD : MUTED;
    float cw = text_w(&c, F_SMALL, chip, 1.5f) + 50;
    rrect(&c, 1204 - cw, 116, cw, 36, 18, cc, 0.16f, 0, 0);
    rrect(&c, 1204 - cw, 116, cw, 36, 18, cc, 1.f, 1.5f, 0);
    circle(&c, 1204 - cw + 20, 134, 9, cc, 1.f);
    dtext(&c, F_SMALL, 1204 - cw + 34, 141, chip, cc, 0, 1.5f);

    arc(&c, 950, 372, 156, 18, 135, 270, TRACK);
    if (s->have_cc && s->cc_set > 0) {
        float f = clampf((s->cc_set - 30) / 170.f);
        arc(&c, 950, 372, 156, 18, 135, 4 + 266 * f, on ? GOOD : 0x4A5A7C);
    }
    dtext(&c, F_SMALL, 950, 318, "SET SPEED", MUTED, 1, 2.f);
    if (s->have_cc && s->cc_set > 0) snprintf(t, sizeof t, "%d", s->cc_set); else snprintf(t, sizeof t, "--");
    dtext(&c, F_HERO2, 950, 410, t, on ? TXT : 0xB9C4D8, 1, 0);
    dtext(&c, F_MED, 950, 450, "km/h", MUTED, 1, 1.f);
    dtext(&c, F_SMALL, 836, 520, "30", MUTED, 1, 0);
    dtext(&c, F_SMALL, 1064, 520, "200", MUTED, 1, 0);

    pill_button(&c, HU_BTN_CC_DEC, pressed == HU_BTN_CC_DEC, "-5", 0, 0);
    pill_button(&c, HU_BTN_CC_SET, pressed == HU_BTN_CC_SET, "SET", 1, 0);
    pill_button(&c, HU_BTN_CC_RES, pressed == HU_BTN_CC_RES, "RES", 0, 0);
    pill_button(&c, HU_BTN_CC_CANCEL, pressed == HU_BTN_CC_CANCEL, "CANCEL", 0, 1);
    pill_button(&c, HU_BTN_CC_INC, pressed == HU_BTN_CC_INC, "+5", 0, 0);
}

/* Software cursor (the compositor's own pointer is not guaranteed on every Screen configuration). */
void hu_cursor_rect(int cx, int cy, int *x, int *y, int *w, int *h)
{
    *x = cx; *y = cy; *w = 10; *h = 18;
}

void hu_draw_cursor(uint32_t *px, int stride, int W, int H, int cx, int cy, int swap)
{
    ctx_t c; ctx_init(&c, px, stride, W, H, swap);
    if (cx < 0) return;
    for (int r = 0; r < 18; r++) for (int q = 0; q < 1 + r / 2; q++) blend(&c, cx + q, cy + r, 0x000000, 1.f);
    for (int r = 1; r < 16; r++) for (int q = 0; q < r / 2; q++) blend(&c, cx + 1 + q, cy + r, 0xFFFFFF, 1.f);
}

void hu_render(uint32_t *px, int stride, int W, int H, const hu_state_t *s, int pressed, int cx, int cy,
               int swap, const char *hub_label, double now)
{
    hu_render_scene(px, stride, W, H, s, pressed, swap, hub_label, now);
    hu_draw_cursor(px, stride, W, H, cx, cy, swap);
}
