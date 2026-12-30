/* Binary 500 Hz World device over Unix domain socket (PORT_WORLD).
 * Zero JSON parsing inside board.c or the bare-metal guest. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#include "world_abi.h"

static int read_exact(int fd, void *buf, size_t n) {
    uint8_t *p = buf;
    while (n > 0) {
        ssize_t r = read(fd, p, n);
        if (r < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        if (r == 0)
            return 0;
        p += r;
        n -= (size_t)r;
    }
    return 1;
}

static int write_exact(int fd, const void *buf, size_t n) {
    const uint8_t *p = buf;
    while (n > 0) {
        ssize_t w = write(fd, p, n);
        if (w < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        p += w;
        n -= (size_t)w;
    }
    return 1;
}

int world_open(const char *sock_path) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0)
        return -1;
    struct sockaddr_un addr = {0};
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, sock_path, sizeof(addr.sun_path) - 1);
    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

unsigned world_poll_obs(int fd, struct world_mmio *wm) {
    if (fd < 0) {
        wm->connected = 0;
        wm->obs_ready = 0;
        return 0;
    }
    uint8_t req = 'O';
    if (write_exact(fd, &req, 1) != 1) {
        wm->connected = 0;
        wm->obs_ready = 0;
        return 0;
    }
    int r = read_exact(fd, &wm->obs, sizeof(wm->obs));
    if (r != 1) {
        wm->connected = 0;
        wm->obs_ready = 0;
        return 0;
    }
    wm->connected = 1;
    wm->obs_ready = 1;
    return 1;
}

unsigned world_send_cmd(int fd, struct world_mmio *wm) {
    if (fd < 0)
        return 0;
    uint8_t req = 'C';
    if (write_exact(fd, &req, 1) != 1)
        return 0;
    if (write_exact(fd, &wm->cmd, sizeof(wm->cmd)) != 1)
        return 0;
    wm->cmd_sent++;
    return 1;
}

unsigned world_reset(int fd, uint32_t mode) {
    if (fd < 0)
        return 0;
    uint8_t ack = 0;
    if (mode > WORLD_RESET_VAR_BASE && mode <= WORLD_RESET_VAR_BASE + 9u) {
        uint8_t req[2] = {'V', (uint8_t)(mode - WORLD_RESET_VAR_BASE)};
        if (write_exact(fd, req, 2) != 1)
            return 0;
    } else {
        uint8_t req = (mode == WORLD_RESET_GAUNTLET) ? 'G' : 'R';
        if (write_exact(fd, &req, 1) != 1)
            return 0;
    }
    if (read_exact(fd, &ack, 1) != 1)
        return 0;
    return ack == 'K' ? 1u : 0u;
}

void world_close(int fd) {
    if (fd >= 0)
        close(fd);
}
