/* Stateless completion peripheral (PORT_INFER) — 256 KiB prompt / 64 KiB reply.
 * Delegates to an external stateless completion command (e.g. local Qwen4,
 * frontier CLI, or test fixture) via stdin/stdout pipes. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "board.h"

unsigned infer_device(struct infer_box *box, const char *infer_cmd) {
    box->reply_len = 0;
    box->reply[0] = 0;
    if (!infer_cmd || !*infer_cmd)
        return 0; /* unavailable */
    if (box->prompt_len >= INFER_PROMPT_MAX)
        return 2;

    int in_p[2], out_p[2];
    if (pipe(in_p) < 0 || pipe(out_p) < 0)
        return 3;

    pid_t pid = fork();
    if (pid < 0) {
        close(in_p[0]); close(in_p[1]);
        close(out_p[0]); close(out_p[1]);
        return 3;
    }
    if (pid == 0) {
        dup2(in_p[0], 0);
        dup2(out_p[1], 1);
        close(in_p[0]); close(in_p[1]);
        close(out_p[0]); close(out_p[1]);
        execl("/bin/sh", "sh", "-c", infer_cmd, (char *)NULL);
        _exit(127);
    }

    close(in_p[0]);
    close(out_p[1]);

    size_t off = 0;
    while (off < box->prompt_len) {
        ssize_t w = write(in_p[1], box->prompt + off, box->prompt_len - off);
        if (w <= 0) {
            if (w < 0 && errno == EINTR) continue;
            break;
        }
        off += (size_t)w;
    }
    close(in_p[1]);

    uint32_t n = 0;
    while (n + 1 < INFER_REPLY_MAX) {
        ssize_t r = read(out_p[0], box->reply + n, (INFER_REPLY_MAX - 1) - n);
        if (r < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (r == 0)
            break;
        n += (uint32_t)r;
    }
    close(out_p[0]);

    int st = 0;
    waitpid(pid, &st, 0);
    if (!WIFEXITED(st) || WEXITSTATUS(st) != 0)
        return 3;

    /* Optional single-line truncation if bit 0 of flags is set. */
    if (box->flags & 1u) {
        for (uint32_t i = 0; i < n; i++) {
            if (box->reply[i] == '\n') {
                n = i;
                break;
            }
        }
    }
    box->reply[n] = 0;
    box->reply_len = n;
    return n > 0 ? 1u : 2u;
}
