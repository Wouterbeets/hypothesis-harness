/* Genesis V4 Virtual Hardware Board — Minimal, Domain-Blind KVM + Exact-RIP IDT. */
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/kvm.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include "board.h"
#include "slf2.h"
#include "world_abi.h"

extern unsigned infer_device(struct infer_box *box, const char *infer_cmd);
extern int      world_open(const char *sock_path);
extern unsigned world_poll_obs(int fd, struct world_mmio *wm);
extern unsigned world_send_cmd(int fd, struct world_mmio *wm);
extern unsigned world_reset(int fd, uint32_t mode);
extern void     world_close(int fd);

#define CHECK(x)                                                               \
    ({                                                                         \
        int rc_ = (x);                                                         \
        if (rc_ < 0)                                                           \
            err(1, "%s", #x);                                                  \
        rc_;                                                                   \
    })

static volatile sig_atomic_t g_watchdog_fired = 0;

static void on_sigalrm(int sig) {
    (void)sig;
    g_watchdog_fired = 1;
}

static void arm_watchdog_ms(unsigned ms) {
    g_watchdog_fired = 0;
    struct itimerval it = {0};
    it.it_value.tv_sec = ms / 1000u;
    it.it_value.tv_usec = (ms % 1000u) * 1000u;
    setitimer(ITIMER_REAL, &it, NULL);
}

static void disarm_watchdog(void) {
    struct itimerval it = {0};
    setitimer(ITIMER_REAL, &it, NULL);
    g_watchdog_fired = 0;
}

static uint32_t load_file(int fd, void *dst, uint32_t limit) {
    struct stat st;
    CHECK(fstat(fd, &st));
    if (!S_ISREG(st.st_mode) || st.st_size < 0 || (uint64_t)st.st_size > limit)
        errx(1, "file invalid or exceeds %u bytes", limit);
    uint32_t n = (uint32_t)st.st_size;
    uint32_t off = 0;
    while (off < n) {
        ssize_t r = pread(fd, (uint8_t *)dst + off, n - off, off);
        if (r <= 0) errx(1, "short read");
        off += (uint32_t)r;
    }
    return n;
}

/* Hardware-enforced SLF2 framing + sequential seq + CRC32 validator.
 * Rejects any corrupt guest PORT_DISK write BEFORE touching disk! */
static bool validate_slf2_buffer(const uint8_t *buf, uint32_t len,
                                 uint32_t start_seq, uint32_t *out_next_seq,
                                 const char **out_err) {
    uint32_t off = 0;
    uint32_t expect = start_seq;
    while (off < len) {
        if (off + sizeof(struct slf2_hdr) > len) {
            if (out_err) *out_err = "truncated header";
            return false;
        }
        struct slf2_hdr h;
        memcpy(&h, buf + off, sizeof(h));
        if (h.magic != SLF2_MAGIC) {
            if (out_err) *out_err = "bad magic";
            return false;
        }
        if (h.seq != expect) {
            if (out_err) *out_err = "non-sequential seq";
            return false;
        }
        if (h.body_len > SLF2_MAX_BODY) {
            if (out_err) *out_err = "body_len too large";
            return false;
        }
        uint32_t fsz = slf2_frame_size(h.body_len);
        if (off + fsz > len) {
            if (out_err) *out_err = "truncated body";
            return false;
        }
        const uint8_t *body = buf + off + sizeof(h);
        if (slf2_compute_crc(&h, body) != h.crc32) {
            if (out_err) *out_err = "crc32 mismatch";
            return false;
        }
        off += fsz;
        expect++;
    }
    if (out_next_seq) *out_next_seq = expect;
    return true;
}

static bool is_in_list(uint32_t seq, const uint32_t *list, unsigned n) {
    for (unsigned i = 0; i < n; i++)
        if (list[i] == seq) return true;
    return false;
}

static uint32_t find_best_kernel(const uint8_t *journal, uint32_t jlen,
                                 const uint32_t *failed, unsigned n_failed,
                                 const uint8_t **out_bin, uint32_t *out_len) {
    uint32_t perm_failed[256];
    unsigned n_perm = 0;
    uint32_t off = 0, expect_seq = 1;
    while (off + sizeof(struct slf2_hdr) <= jlen) {
        struct slf2_hdr h;
        memcpy(&h, journal + off, sizeof(h));
        if (h.magic != SLF2_MAGIC || h.seq != expect_seq || h.body_len > SLF2_MAX_BODY)
            break;
        uint32_t fsz = slf2_frame_size(h.body_len);
        if (off + fsz > jlen) break;
        const uint8_t *body = journal + off + sizeof(h);
        if (slf2_compute_crc(&h, body) != h.crc32) break;
        if (h.kind == SLF2_FAULT && h.reserved > 0 && n_perm < 256)
            perm_failed[n_perm++] = h.reserved;
        off += fsz;
        expect_seq++;
    }

    off = 0;
    expect_seq = 1;
    uint32_t best_seq = 0;
    *out_bin = NULL;
    *out_len = 0;
    while (off + sizeof(struct slf2_hdr) <= jlen) {
        struct slf2_hdr h;
        memcpy(&h, journal + off, sizeof(h));
        if (h.magic != SLF2_MAGIC || h.seq != expect_seq || h.body_len > SLF2_MAX_BODY)
            break;
        uint32_t fsz = slf2_frame_size(h.body_len);
        if (off + fsz > jlen) break;
        const uint8_t *body = journal + off + sizeof(h);
        if (slf2_compute_crc(&h, body) != h.crc32) break;
        if (h.kind == SLF2_KERNEL_BIN && h.body_len > 0 && h.body_len <= KERNEL_LIMIT) {
            if (!is_in_list(h.seq, failed, n_failed) && !is_in_list(h.seq, perm_failed, n_perm)) {
                best_seq = h.seq;
                *out_bin = body;
                *out_len = h.body_len;
            }
        }
        off += fsz;
        expect_seq++;
    }
    return best_seq;
}

/* Install a minimal 64-bit IDT (vectors 0..31) at IDT_BASE so ANY CPU exception
 * (#DE, #UD, #GP, #PF, etc.) executes `outl(PORT_TRAP, vec)` with the exact
 * hardware exception frame still on the stack — giving exact faulting RIP & CR2! */
static void install_default_idt(uint8_t *ram) {
    memset(ram + IDT_BASE, 0, 512);
    memset(ram + IDT_STUBS_BASE, 0xCC, 512);
    for (uint32_t vec = 0; vec < 32u; vec++) {
        uint32_t stub_addr = IDT_STUBS_BASE + vec * 16u;
        uint8_t *st = ram + stub_addr;
        /* mov eax, vec (b8 v 0 0 0); out 0xe8, eax (e7 e8); hlt (f4) */
        st[0] = 0xb8;
        st[1] = (uint8_t)vec;
        st[2] = 0; st[3] = 0; st[4] = 0;
        st[5] = 0xe7; st[6] = (uint8_t)PORT_TRAP;
        st[7] = 0xf4;

        uint8_t *gate = ram + IDT_BASE + vec * 16u;
        uint64_t a = stub_addr;
        gate[0] = (uint8_t)(a & 0xFFu);
        gate[1] = (uint8_t)((a >> 8) & 0xFFu);
        gate[2] = 8;  /* CS selector = 8 */
        gate[3] = 0;
        gate[4] = 0;  /* IST = 0 */
        gate[5] = 0x8E; /* Present | DPL=0 | 64-bit Interrupt Gate */
        gate[6] = (uint8_t)((a >> 16) & 0xFFu);
        gate[7] = (uint8_t)((a >> 24) & 0xFFu);
        /* upper 32 bits + reserved are 0 */
    }
}

static void reset_vcpu(int cpu, uint8_t *ram) {
    uint64_t *pml4 = (void *)(ram + 0x1000);
    uint64_t *pdpt = (void *)(ram + 0x2000);
    uint64_t *pd   = (void *)(ram + 0x3000);
    memset(ram + 0x1000, 0, 0x3000);
    pml4[0] = 0x2003;
    pdpt[0] = 0x3003;
    for (unsigned i = 0; i < (RAM_SIZE >> 21); i++)
        pd[i] = ((uint64_t)i << 21) | 0x83;

    install_default_idt(ram);
    uint64_t *gdt = (uint64_t *)(ram + 0x4400);
    gdt[0] = 0;
    gdt[1] = 0x00AF9A000000FFFFULL; /* 0x08: 64-bit Ring-0 code */
    gdt[2] = 0x00CF92000000FFFFULL; /* 0x10: Ring-0 data */

    struct kvm_sregs s;
    CHECK(ioctl(cpu, KVM_GET_SREGS, &s));
    s.cr3  = 0x1000;
    s.cr4  = (1u << 5) | (1u << 9) | (1u << 10); /* PAE | OSFXSR | OSXMMEXCPT */
    s.cr0  = 0x80000033u;                        /* PG | NE | ET | MP | PE */
    s.efer = (1u << 8) | (1u << 10);             /* LME | LMA */
    s.cs = (struct kvm_segment){
        .selector = 8, .limit = ~0u, .type = 11, .present = 1, .s = 1, .g = 1, .l = 1};
    s.ds = s.es = s.ss = s.fs = s.gs = (struct kvm_segment){
        .selector = 16, .limit = ~0u, .type = 3, .present = 1, .s = 1, .g = 1, .db = 1};
    s.gdt.base = 0x4400;
    s.gdt.limit = 3u * 8u - 1u;
    s.idt.base = IDT_BASE;
    s.idt.limit = 32u * 16u - 1u;
    CHECK(ioctl(cpu, KVM_SET_SREGS, &s));

    struct kvm_fpu fpu = {0};
    fpu.fcw = 0x037f;
    fpu.mxcsr = 0x1f80;
    ioctl(cpu, KVM_SET_FPU, &fpu);

    struct kvm_regs r = {.rip = KERNEL_ENTRY, .rsp = KERNEL_STACK, .rflags = 2};
    CHECK(ioctl(cpu, KVM_SET_REGS, &r));
}

static bool trap_has_errcode(uint32_t vec) {
    return vec == 8 || vec == 10 || vec == 11 || vec == 12 || vec == 13 || vec == 14 || vec == 17;
}

static const char *trap_name(uint32_t vec) {
    switch (vec) {
    case 0:  return "#DE (divide error)";
    case 3:  return "#BP (int3/uninitialized slot)";
    case 6:  return "#UD (invalid opcode)";
    case 8:  return "#DF (double fault)";
    case 12: return "#SS (stack fault)";
    case 13: return "#GP (general protection/align)";
    case 14: return "#PF (page fault)";
    case 19: return "#XM (SIMD FP exception)";
    default: return "CPU_TRAP";
    }
}

static const char *exit_name(uint32_t r) {
    switch (r) {
    case KVM_EXIT_HLT:            return "KVM_EXIT_HLT";
    case KVM_EXIT_SHUTDOWN:       return "KVM_EXIT_SHUTDOWN (triple fault)";
    case KVM_EXIT_FAIL_ENTRY:     return "KVM_EXIT_FAIL_ENTRY";
    case KVM_EXIT_INTERNAL_ERROR: return "KVM_EXIT_INTERNAL_ERROR";
    case KVM_EXIT_MMIO:           return "KVM_EXIT_MMIO (OOB memory)";
    case 0xDEAD0001u:             return "WATCHDOG_TIMEOUT (infinite loop/hang)";
    case 0xDEAD0004u:             return "INVALID_SLF2_WRITE (corrupt magic/seq/len/crc32 rejected)";
    default:                      return "UNEXPECTED_KVM_EXIT";
    }
}

static void format_rip_loc(uint64_t rip, char *buf, size_t cap) {
    if (rip >= L1_ARENA_BASE && rip < L1_ARENA_BASE + L1_ARENA_SPAN) {
        uint32_t rel = (uint32_t)(rip - L1_ARENA_BASE);
        uint32_t sidx, soff;
        if (rel < 0x8000u) {
            sidx = rel / L1_SLOT_SIZE;
            soff = rel % L1_SLOT_SIZE;
        } else if (rel < 0xC000u) {
            sidx = 16u + (rel - 0x8000u) / L1_SLOT_SIZE_8K;
            soff = (rel - 0x8000u) % L1_SLOT_SIZE_8K;
        } else {
            sidx = 18u + (rel - 0xC000u) / L1_SLOT_SIZE_4K;
            soff = (rel - 0xC000u) % L1_SLOT_SIZE_4K;
        }
        snprintf(buf, cap, "0x%llx (slot%u+0x%x)", (unsigned long long)rip, sidx, soff);
    } else if (rip >= KERNEL_ENTRY && rip < KERNEL_ENTRY + KERNEL_LIMIT) {
        snprintf(buf, cap, "0x%llx (kernel+0x%llx)",
                 (unsigned long long)rip, (unsigned long long)(rip - KERNEL_ENTRY));
    } else {
        snprintf(buf, cap, "0x%llx", (unsigned long long)rip);
    }
}

static void record_fault(struct fault_info *fi, int cpu, const uint8_t *ram,
                         uint32_t rolled_back_kind, uint32_t failed_seq,
                         uint32_t exit_reason, uint32_t trap_vec, const char *label) {
    struct kvm_regs r = {0};
    struct kvm_sregs s = {0};
    ioctl(cpu, KVM_GET_REGS, &r);
    ioctl(cpu, KVM_GET_SREGS, &s);

    uint64_t f_rip = r.rip;
    uint64_t f_rsp = r.rsp;
    uint64_t f_err = 0;
    if (trap_vec < 32u && r.rsp + 48 <= RAM_SIZE) {
        const uint64_t *stk = (const uint64_t *)(ram + r.rsp);
        if (trap_has_errcode(trap_vec)) {
            f_err = stk[0];
            f_rip = stk[1];
            f_rsp = stk[4];
        } else {
            f_rip = stk[0];
            f_rsp = stk[3];
        }
    }

    fi->rolled_back = rolled_back_kind;
    fi->failed_seq = failed_seq;
    fi->exit_reason = exit_reason;
    fi->trap_vec = trap_vec;
    fi->trap_err = f_err;
    fi->fault_rip = f_rip;
    fi->fault_rsp = f_rsp;
    fi->fault_cr2 = s.cr2;
    fi->fault_rax = r.rax;

    char loc[64];
    format_rip_loc(f_rip, loc, sizeof(loc));
    if (trap_vec < 32u) {
        snprintf(fi->reason, sizeof(fi->reason),
                 "%s #%u %s vec=%u err=0x%llx rip=%s rsp=0x%llx cr2=0x%llx",
                 label, failed_seq, trap_name(trap_vec), trap_vec,
                 (unsigned long long)f_err, loc,
                 (unsigned long long)f_rsp, (unsigned long long)s.cr2);
    } else {
        snprintf(fi->reason, sizeof(fi->reason),
                 "%s #%u %s rip=%s rsp=0x%llx rax=0x%llx",
                 label, failed_seq, exit_name(exit_reason), loc,
                 (unsigned long long)f_rsp, (unsigned long long)r.rax);
    }
    fprintf(stderr, "[board] ROLLBACK: %s\n", fi->reason);
}

int main(int argc, char **argv) {
    const char *seed_path = NULL;
    const char *hist_path = NULL;
    const char *world_sock = NULL;
    const char *infer_cmd = NULL;
    unsigned watchdog_ms = 2000;
    uint32_t auto_cycles = 0;
    uint32_t max_wakes = 0;
    bool max_wakes_set = false;
    bool force_seed = false;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--world-sock") && i + 1 < argc)
            world_sock = argv[++i];
        else if (!strcmp(argv[i], "--infer-cmd") && i + 1 < argc)
            infer_cmd = argv[++i];
        else if (!strcmp(argv[i], "--watchdog-ms") && i + 1 < argc)
            watchdog_ms = (unsigned)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--cycles") && i + 1 < argc)
            auto_cycles = (uint32_t)atoi(argv[++i]);
        else if (!strcmp(argv[i], "--max-wakes") && i + 1 < argc) {
            max_wakes = (uint32_t)atoi(argv[++i]);
            max_wakes_set = true;
        } else if (!strcmp(argv[i], "--force-seed"))
            force_seed = true;
        else if (!seed_path)
            seed_path = argv[i];
        else if (!hist_path)
            hist_path = argv[i];
        else
            errx(1, "unexpected arg: %s", argv[i]);
    }
    if (!seed_path || !hist_path)
        errx(1, "usage: board [--world-sock S] [--infer-cmd C] [--watchdog-ms MS] [--cycles N] [--max-wakes N] [--force-seed] seed.bin history.slf2");
    if (!max_wakes_set && auto_cycles > 0)
        max_wakes = auto_cycles;

    struct sigaction sa = {0};
    sa.sa_handler = on_sigalrm;
    CHECK(sigaction(SIGALRM, &sa, NULL));

    uint8_t *seed_buf = malloc(KERNEL_LIMIT);
    if (!seed_buf) err(1, "malloc seed");
    int sfd = CHECK(open(seed_path, O_RDONLY));
    uint32_t seed_len = load_file(sfd, seed_buf, KERNEL_LIMIT);
    close(sfd);
    if (!seed_len) errx(1, "empty seed");

    int disk = CHECK(open(hist_path, O_RDWR | O_CREAT | O_APPEND | O_NOFOLLOW, 0600));
    CHECK(flock(disk, LOCK_EX | LOCK_NB));

    int kvm = CHECK(open("/dev/kvm", O_RDWR));
    if (ioctl(kvm, KVM_GET_API_VERSION, 0) != KVM_API_VERSION)
        errx(1, "KVM API mismatch");
    int vm = CHECK(ioctl(kvm, KVM_CREATE_VM, 0));
    CHECK(ioctl(vm, KVM_SET_TSS_ADDR, 0xfffbd000UL));

    uint8_t *ram = mmap(NULL, RAM_SIZE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (ram == MAP_FAILED) err(1, "mmap ram");

    uint32_t jend = load_file(disk, ram + JOURNAL_BASE, JOURNAL_LIMIT);
    uint32_t next_seq = 1;
    const char *jerr = NULL;
    if (jend > 0 && !validate_slf2_buffer(ram + JOURNAL_BASE, jend, 1, &next_seq, &jerr))
        errx(1, "existing journal %s is corrupt: %s", hist_path, jerr ? jerr : "invalid SLF2");

    struct kvm_userspace_memory_region region = {
        .slot = 0, .memory_size = RAM_SIZE, .userspace_addr = (uintptr_t)ram};
    CHECK(ioctl(vm, KVM_SET_USER_MEMORY_REGION, &region));

    int cpu = CHECK(ioctl(vm, KVM_CREATE_VCPU, 0));
    struct {
        struct kvm_cpuid2 header;
        struct kvm_cpuid_entry2 entries[256];
    } features = {.header.nent = 256};
    CHECK(ioctl(kvm, KVM_GET_SUPPORTED_CPUID, &features));
    CHECK(ioctl(cpu, KVM_SET_CPUID2, &features));

    int vcpu_mmap = CHECK(ioctl(kvm, KVM_GET_VCPU_MMAP_SIZE, 0));
    struct kvm_run *run = mmap(NULL, vcpu_mmap, PROT_READ | PROT_WRITE, MAP_SHARED, cpu, 0);
    if (run == MAP_FAILED) err(1, "mmap vcpu");

    int wfd = world_sock ? world_open(world_sock) : -1;
    struct world_mmio *wm = (struct world_mmio *)(ram + WORLD_MMIO_ADDR);
    memset(wm, 0, sizeof(*wm));
    wm->connected = wfd >= 0 ? 1u : 0u;

    uint32_t failed_kernels[256];
    unsigned n_failed_k = 0;
    uint32_t prev_good_seq = 0;
    uint32_t boot_count = 0;
    uint32_t wakes_used = 0;
    struct fault_info fi = {
        .magic = FAULT_MAGIC,
        .auto_cycles = auto_cycles,
        .max_wakes = max_wakes,
    };

    for (;;) {
        boot_count++;
        const uint8_t *kbin = seed_buf;
        uint32_t klen = seed_len;
        uint32_t kseq = 0;

        if (!force_seed) {
            const uint8_t *cand = NULL;
            uint32_t clen = 0;
            uint32_t cseq = find_best_kernel(ram + JOURNAL_BASE, jend,
                                             failed_kernels, n_failed_k, &cand, &clen);
            if (cseq > 0 && cand && clen > 0) {
                kbin = cand;
                klen = clen;
                kseq = cseq;
            }
        }

        memset(ram + KERNEL_ENTRY, 0, L1_ARENA_BASE - KERNEL_ENTRY);
        memcpy(ram + KERNEL_ENTRY, kbin, klen);
        memset(ram + L1_ARENA_BASE, 0xCC, L1_ARENA_SPAN);
        memset(ram + WORK_MEM_BASE, 0, WORK_MEM_LIM);

        fi.magic = FAULT_MAGIC;
        fi.boot_count = boot_count;
        fi.kernel_seq = kseq;
        fi.prev_good_seq = prev_good_seq;
        fi.max_wakes = max_wakes;
        fi.wakes_used = wakes_used;
        memcpy(ram + FAULT_INFO_ADDR, &fi, sizeof(fi));

        fi.rolled_back = 0;
        fi.failed_seq = 0;
        fi.exit_reason = 0;
        fi.trap_vec = 0xFFFFFFFFu;
        fi.trap_err = 0;
        fi.fault_rip = 0;
        fi.fault_rsp = 0;
        fi.fault_cr2 = 0;
        fi.reason[0] = 0;

        reset_vcpu(cpu, ram);

        bool heartbeated = false;
        uint32_t armed_slot_seq = 0;
        if (kseq > 0)
            arm_watchdog_ms(watchdog_ms);
        else
            disarm_watchdog();

        bool do_reboot = false;
        int exit_code = 0;

        for (;;) {
            int rc = ioctl(cpu, KVM_RUN, 0);
            if (rc < 0) {
                if (errno == EINTR) {
                    if (g_watchdog_fired) {
                        disarm_watchdog();
                        if (armed_slot_seq > 0) {
                            struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                            fi.cycles_done = gfi->cycles_done;
                            record_fault(&fi, cpu, ram, 2, armed_slot_seq, 0xDEAD0001u, 0xFFFFFFFFu, "slot");
                            do_reboot = true;
                            break;
                        }
                        if (!heartbeated && kseq > 0) {
                            if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                            record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0001u, 0xFFFFFFFFu, "kernel");
                            do_reboot = true;
                            break;
                        }
                    }
                    continue;
                }
                err(1, "KVM_RUN");
            }

            if (run->exit_reason != KVM_EXIT_IO || run->io.count != 1) {
                disarm_watchdog();
                if (armed_slot_seq > 0) {
                    struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                    fi.cycles_done = gfi->cycles_done;
                    record_fault(&fi, cpu, ram, 2, armed_slot_seq, run->exit_reason, 0xFFFFFFFFu, "slot");
                    do_reboot = true;
                    break;
                }
                if (kseq > 0) {
                    if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                    record_fault(&fi, cpu, ram, 1, kseq, run->exit_reason, 0xFFFFFFFFu, "kernel");
                    do_reboot = true;
                    break;
                }
                struct kvm_regs r = {0};
                ioctl(cpu, KVM_GET_REGS, &r);
                errx(1, "Gen 0 seed faulted: %s at rip=0x%llx rsp=0x%llx",
                     exit_name(run->exit_reason), (unsigned long long)r.rip, (unsigned long long)r.rsp);
            }

            uint8_t *data = (uint8_t *)run + run->io.data_offset;
            unsigned port = run->io.port;
            uint32_t val = 0;

            if (run->io.direction == KVM_EXIT_IO_IN && run->io.size == 4) {
                if (port == PORT_CONSOLE) {
                    int c = getchar();
                    if (ferror(stdin)) err(1, "console");
                    val = c == EOF ? ~0u : (unsigned)c;
                } else if (port == PORT_DISK) {
                    val = jend;
                } else if (port == PORT_CLOCK_US) {
                    struct timespec ts;
                    CHECK(clock_gettime(CLOCK_MONOTONIC, &ts));
                    val = (uint32_t)(ts.tv_sec * 1000000ULL + ts.tv_nsec / 1000ULL);
                } else if (port == PORT_INFER) {
                    if (max_wakes > 0 && wakes_used >= max_wakes) {
                        fprintf(stderr, "[board] WAKE BUDGET EXHAUSTED (%u/%u); halting cleanly.\n",
                                wakes_used, max_wakes);
                        val = 0;
                        memcpy(data, &val, sizeof(val));
                        exit_code = 0;
                        do_reboot = false;
                        break;
                    }
                    wakes_used++;
                    struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                    gfi->wakes_used = wakes_used;
                    val = infer_device((struct infer_box *)(ram + INFER_BOX_ADDR), infer_cmd);
                } else if (port == PORT_WORLD) {
                    val = world_poll_obs(wfd, wm);
                } else {
                    disarm_watchdog();
                    if (armed_slot_seq > 0) {
                        struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                        fi.cycles_done = gfi->cycles_done;
                        record_fault(&fi, cpu, ram, 2, armed_slot_seq, 0xDEAD0002u, 0xFFFFFFFFu, "slot");
                        do_reboot = true;
                        break;
                    }
                    if (kseq > 0) {
                        if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                        record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0002u, 0xFFFFFFFFu, "kernel");
                        do_reboot = true;
                        break;
                    }
                    errx(1, "invalid input port 0x%x", port);
                }
                memcpy(data, &val, sizeof(val));
            } else if (run->io.direction == KVM_EXIT_IO_OUT) {
                if (port == PORT_CONSOLE && run->io.size == 1) {
                    if (write(1, data, 1) != 1) err(1, "console");
                    continue;
                }
                if (run->io.size != 4)
                    errx(1, "invalid output size %u on port 0x%x", run->io.size, port);
                memcpy(&val, data, sizeof(val));
                if (port == PORT_TRAP) {
                    disarm_watchdog();
                    uint32_t vec = val & 0xFFu;
                    if (armed_slot_seq > 0) {
                        struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                        fi.cycles_done = gfi->cycles_done;
                        record_fault(&fi, cpu, ram, 2, armed_slot_seq, 0xDEAD0010u, vec, "slot");
                        do_reboot = true;
                        break;
                    }
                    if (kseq > 0) {
                        if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                        record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0010u, vec, "kernel");
                        do_reboot = true;
                        break;
                    }
                    record_fault(&fi, cpu, ram, 0, 0, 0xDEAD0010u, vec, "gen0");
                    errx(1, "Gen 0 seed trapped: %s", fi.reason);
                } else if (port == PORT_POWER) {
                    disarm_watchdog();
                    if (val == POWER_KEXEC) {
                        struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                        fi.cycles_done = gfi->cycles_done;
                        do_reboot = true;
                        break;
                    }
                    if (kseq > 0 && !heartbeated) {
                        if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                        record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0006u, val, "kernel");
                        fprintf(stderr, "[board] ROLLBACK kernel=#%u: PORT_POWER halt before PORT_HEARTBEAT\n", kseq);
                        do_reboot = true;
                        break;
                    }
                    exit_code = (int)(val & 255u);
                    do_reboot = false;
                    break;
                } else if (port == PORT_HEARTBEAT) {
                    heartbeated = true;
                    prev_good_seq = kseq;
                    disarm_watchdog();
                    if (kseq > 0)
                        fprintf(stderr, "[board] HEARTBEAT kernel=#%u\n", kseq);
                } else if (port == PORT_WATCHDOG) {
                    if (val == 0) {
                        armed_slot_seq = 0;
                        disarm_watchdog();
                    } else {
                        armed_slot_seq = val >> 16;
                        unsigned ms = val & 0xFFFFu;
                        arm_watchdog_ms(ms ? ms : 500u);
                    }
                } else if (port == PORT_WORLD) {
                    if (val == WORLD_RESET_NOMINAL || val == WORLD_RESET_GAUNTLET ||
                        (val > WORLD_RESET_VAR_BASE && val <= WORLD_RESET_VAR_BASE + 9u))
                        world_reset(wfd, val);
                    else
                        world_send_cmd(wfd, wm);
                } else if (port == PORT_DISK) {
                    uint32_t new_next_seq = next_seq;
                    const char *verr = NULL;
                    if (!val || val > JOURNAL_LIMIT - jend ||
                        !validate_slf2_buffer(ram + JOURNAL_BASE + jend, val, next_seq, &new_next_seq, &verr)) {
                        disarm_watchdog();
                        if (val > 0 && val <= JOURNAL_LIMIT - jend)
                            memset(ram + JOURNAL_BASE + jend, 0, val);
                        fprintf(stderr, "[board] REJECTED invalid PORT_DISK write (len=%u, reason=%s)\n",
                                val, verr ? verr : "invalid size");
                        if (armed_slot_seq > 0) {
                            struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                            fi.cycles_done = gfi->cycles_done;
                            record_fault(&fi, cpu, ram, 2, armed_slot_seq, 0xDEAD0004u, 0xFFFFFFFFu, "slot");
                            do_reboot = true;
                            break;
                        }
                        if (kseq > 0) {
                            if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                            record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0004u, 0xFFFFFFFFu, "kernel");
                            do_reboot = true;
                            break;
                        }
                        errx(1, "Gen 0 invalid disk write size %u (%s)", val, verr ? verr : "bad");
                    }
                    if (write(disk, ram + JOURNAL_BASE + jend, val) != (ssize_t)val)
                        err(1, "disk write failed");
                    CHECK(fdatasync(disk));
                    jend += val;
                    next_seq = new_next_seq;
                } else {
                    disarm_watchdog();
                    if (armed_slot_seq > 0) {
                        struct fault_info *gfi = (struct fault_info *)(ram + FAULT_INFO_ADDR);
                        fi.cycles_done = gfi->cycles_done;
                        record_fault(&fi, cpu, ram, 2, armed_slot_seq, 0xDEAD0003u, 0xFFFFFFFFu, "slot");
                        do_reboot = true;
                        break;
                    }
                    if (kseq > 0) {
                        if (n_failed_k < 256) failed_kernels[n_failed_k++] = kseq;
                        record_fault(&fi, cpu, ram, 1, kseq, 0xDEAD0003u, 0xFFFFFFFFu, "kernel");
                        do_reboot = true;
                        break;
                    }
                    errx(1, "invalid output port 0x%x", port);
                }
            } else {
                errx(1, "invalid IO");
            }
        }

        if (!do_reboot) {
            if (wfd >= 0) world_close(wfd);
            free(seed_buf);
            return exit_code;
        }
    }
}
