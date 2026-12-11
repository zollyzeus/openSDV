#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>
int main() {
    int fd = open("/dev/fb0", O_RDONLY);
    struct fb_var_screeninfo v;
    ioctl(fd, FBIOGET_VSCREENINFO, &v);
    printf("bpp=%d\n", v.bits_per_pixel);
    printf("R: offset=%d len=%d\n", v.red.offset, v.red.length);
    printf("G: offset=%d len=%d\n", v.green.offset, v.green.length);
    printf("B: offset=%d len=%d\n", v.blue.offset, v.blue.length);
    close(fd);
    return 0;
}
