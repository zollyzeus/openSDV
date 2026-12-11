/* Display + pointer backend: QNX Screen on the target, a file/script stub for host tests. */
#ifndef HU_BACKEND_H
#define HU_BACKEND_H
#include <stdint.h>
typedef struct { int kind; int x, y, buttons; } hu_input_t;   /* kind: 0 none, 1 pointer, 2 quit */
int       hu_backend_open(int *w, int *h);
uint32_t *hu_backend_buffer(int *stride_px);        /* next buffer to draw into */
void      hu_backend_present(void);
hu_input_t hu_backend_poll(int timeout_ms);
void      hu_backend_close(void);
#endif
