/* syscalls.c — minimal newlib syscall stubs for bare-metal QEMU.
 *
 * Without these, printf → _write → SVC → HardFault on bare-metal.
 * With --semihosting QEMU routes writes to host stdout.
 * Without semihosting this stub silently discards output — no fault.
 */
#include <sys/stat.h>
#include <errno.h>
#include <stdint.h>

/* ITM stimulus port 0 — present on Cortex-M4, QEMU may ignore safely */
#define ITM_STIM0 (*((volatile uint32_t *)0xE0000000u))
#define ITM_TCR   (*((volatile uint32_t *)0xE0000E80u))

int _write(int fd, const char *buf, int len)
{
    (void)fd;
    /* Try ITM — if TCR bit 0 is set ITM is enabled, otherwise no-op */
    if (ITM_TCR & 1u) {
        for (int i = 0; i < len; i++) {
            while ((ITM_STIM0 & 1u) == 0u) {}
            *((volatile uint8_t *)0xE0000000u) = (uint8_t)buf[i];
        }
    }
    return len;
}

int _read(int fd, char *buf, int len)   { (void)fd; (void)buf; (void)len; return 0; }
int _close(int fd)                       { (void)fd; return -1; }
int _fstat(int fd, struct stat *st)      { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _isatty(int fd)                      { (void)fd; return 1; }
int _lseek(int fd, int off, int whence)  { (void)fd; (void)off; (void)whence; return 0; }
