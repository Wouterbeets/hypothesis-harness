/* Genesis V4 Gen 0 Seed — Minimal, Domain-Blind Freestanding x86-64 Self-OS Monitor.
 *
 * ZERO G1 code. ZERO promotion schemas. ZERO slot-range hacks. ZERO compiler port.
 * Only:
 *   - Append-only CRC32 SLF2 journal @ 0x08000000 (synced with guest PORT_DISK writes)
 *   - 32 KiB unified L1 code arena (20 equal slots @ 0x400000..0x40DFFF)
 *   - Primitives: want, close, hear, metis, chisel, forge, call, upgrade, brief, log
 *   - Neutral wake loop (`--cycles N`) until the organism KEXECs (`upgrade`) into
 *     its own bare-metal `self` + `embody` + `hh` kernel @ 0x00100000. */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "board.h"
#include "slf2.h"

extern uint8_t __bss_start[], __bss_end[];

static inline void outb(uint16_t port, uint8_t v) {
    __asm__ volatile("outb %0, %1" : : "a"(v), "Nd"(port));
}
static inline void outl(uint16_t port, uint32_t v) {
    __asm__ volatile("outl %0, %1" : : "a"(v), "Nd"(port));
}
static inline uint32_t inl(uint16_t port) {
    uint32_t v;
    __asm__ volatile("inl %1, %0" : "=a"(v) : "Nd"(port));
    return v;
}
static inline uint64_t rdtsc64(void) {
    uint32_t lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

void *memset(void *dst, int c, size_t n) {
    uint8_t *d = dst;
    for (size_t i = 0; i < n; i++) d[i] = (uint8_t)c;
    return dst;
}
void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = dst;
    const uint8_t *s = src;
    for (size_t i = 0; i < n; i++) d[i] = s[i];
    return dst;
}
static size_t slen(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}
static bool seq(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}
static bool starts(const char *s, const char *p) {
    while (*p) { if (*s++ != *p++) return false; }
    return true;
}
static void scopy(char *dst, const char *src, size_t cap) {
    size_t i = 0;
    while (i + 1 < cap && src[i]) { dst[i] = src[i]; i++; }
    dst[i] = 0;
}

/* Output buffer redirection (console vs prompt capture). */
static char *g_cap = NULL;
static char *g_cap_end = NULL;

static void putc_out(char c) {
    if (g_cap) {
        if (g_cap + 1 < g_cap_end) { *g_cap++ = c; *g_cap = 0; }
        return;
    }
    outb(PORT_CONSOLE, (uint8_t)c);
}
static void prints(const char *s) { while (*s) putc_out(*s++); }
static void printn(const char *s, size_t n) { for (size_t i = 0; i < n; i++) putc_out(s[i]); }
static void println(const char *s) { prints(s); putc_out('\n'); }
static void print_u64(uint64_t v) {
    char b[24]; int n = 0;
    do { b[n++] = (char)('0' + (v % 10)); v /= 10; } while (v);
    while (n--) putc_out(b[n]);
}
static void print_hex(uint64_t v) {
    static const char hx[] = "0123456789abcdef";
    prints("0x");
    bool started = false;
    for (int sh = 60; sh >= 0; sh -= 4) {
        uint8_t d = (uint8_t)((v >> sh) & 0xf);
        if (d || started || sh == 0) { started = true; putc_out(hx[d]); }
    }
}

static int read_line(char *buf, size_t cap) {
    size_t n = 0;
    for (;;) {
        uint32_t c = inl(PORT_CONSOLE);
        if (c == ~0u) { buf[n] = 0; return n ? (int)n : -1; }
        if (c == '\r') continue;
        if (c == '\n') { buf[n] = 0; return (int)n; }
        if (n + 1 < cap) buf[n++] = (char)c;
    }
}

static char *take_tok(char **pp) {
    char *p = *pp;
    while (*p == ' ' || *p == '\t') p++;
    char *s = p;
    while (*p && *p != ' ' && *p != '\t') p++;
    if (*p) *p++ = 0;
    while (*p == ' ' || *p == '\t') p++;
    *pp = p;
    return s;
}

static bool parse_u64(const char *s, uint64_t *out) {
    if (!*s) return false;
    uint64_t v = 0;
    if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
        s += 2;
        if (!*s) return false;
        while (*s) {
            int d = -1;
            if (*s >= '0' && *s <= '9') d = *s - '0';
            else if (*s >= 'a' && *s <= 'f') d = 10 + (*s - 'a');
            else if (*s >= 'A' && *s <= 'F') d = 10 + (*s - 'A');
            else return false;
            v = (v << 4) | (uint64_t)d;
            s++;
        }
        *out = v;
        return true;
    }
    while (*s) {
        if (*s < '0' || *s > '9') return false;
        v = v * 10 + (uint64_t)(*s - '0');
        s++;
    }
    *out = v;
    return true;
}

static int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
    if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
    return -1;
}

/* Folded SLF2 state (pure substrate — zero domain schemas). */
#define MAX_METIS   256
#define MAX_INTENTS 64
#define MAX_FAULTS  256

struct metis_item  { bool active; uint32_t seq; char name[64]; const char *text; uint32_t len; };
struct intent_item { bool open;   uint32_t seq; char name[64]; const char *text; uint32_t len; };
struct slot_info {
    bool           present;
    uint32_t       seq;
    char           name[64];
    const uint8_t *data;
    uint32_t       len;
    const char    *src;
    uint32_t       src_len;
};

static uint32_t g_jend = 0;
static uint32_t g_seq = 0;
static struct metis_item  g_metis[MAX_METIS];
static uint32_t g_metis_n = 0;
static struct intent_item g_intents[MAX_INTENTS];
static uint32_t g_intents_n = 0;
static struct slot_info   g_slots[L1_SLOTS];
static uint32_t g_failed_seqs[MAX_FAULTS];
static uint32_t g_failed_n = 0;

static const uint8_t *g_asset_ptr = NULL;
static uint32_t g_asset_len = 0;
static char     g_asset_name[64];

static uint32_t g_latest_kernel_seq = 0;
static uint32_t g_kernel_count = 0;

static const char *g_pending_src[L1_SLOTS];
static uint32_t    g_pending_src_len[L1_SLOTS];

static uint8_t g_raw_buf[65536];
static char    g_src_buf[65536];
static bool    g_last_err = false;
static char    g_last_err_msg[256];

static bool is_failed_seq(uint32_t s) {
    for (uint32_t i = 0; i < g_failed_n; i++)
        if (g_failed_seqs[i] == s) return true;
    return false;
}

static uint32_t total_l1_bytes(void) {
    uint32_t t = 0;
    for (uint32_t i = 0; i < L1_SLOTS; i++)
        if (g_slots[i].present) t += g_slots[i].len;
    return t;
}

static void load_l1_slot(uint32_t s, const uint8_t *bin, uint32_t len) {
    uint8_t *dst = (uint8_t *)(uintptr_t)l1_slot_addr(s);
    uint32_t cap = l1_slot_cap(s);
    memset(dst, 0xCC, cap);
    if (len > cap) len = cap;
    memcpy(dst, bin, len);
}

static const char *kind_str(uint32_t k) {
    switch (k) {
    case SLF2_METIS:        return "metis";
    case SLF2_METIS_RETIRE: return "metis.retire";
    case SLF2_INTENT:       return "intent";
    case SLF2_INTENT_CLOSE: return "intent.close";
    case SLF2_FACT:         return "fact";
    case SLF2_SOURCE:       return "source";
    case SLF2_SLOT_BIN:     return "slot.bin";
    case SLF2_KERNEL_BIN:   return "kernel.bin";
    case SLF2_ASSET:        return "asset";
    case SLF2_MIND_ASK:     return "mind.ask";
    case SLF2_MIND_CALL:    return "mind.call";
    case SLF2_MIND_SLEEP:   return "mind.sleep";
    case SLF2_FAULT:        return "fault";
    case SLF2_STAT:         return "stat";
    default:                return "unknown";
    }
}

static void index_record(const struct slf2_hdr *h, const uint8_t *body) {
    if (h->kind == SLF2_METIS) {
        for (uint32_t i = 0; i < g_metis_n; i++) {
            if (seq(g_metis[i].name, h->name)) {
                g_metis[i].active = true; g_metis[i].seq = h->seq;
                g_metis[i].text = (const char *)body; g_metis[i].len = h->body_len;
                return;
            }
        }
        if (g_metis_n < MAX_METIS) {
            struct metis_item *m = &g_metis[g_metis_n++];
            m->active = true; m->seq = h->seq;
            scopy(m->name, h->name, sizeof(m->name));
            m->text = (const char *)body; m->len = h->body_len;
        }
    } else if (h->kind == SLF2_METIS_RETIRE) {
        for (uint32_t i = 0; i < g_metis_n; i++)
            if (seq(g_metis[i].name, h->name)) g_metis[i].active = false;
    } else if (h->kind == SLF2_INTENT) {
        for (uint32_t i = 0; i < g_intents_n; i++) {
            if (seq(g_intents[i].name, h->name)) {
                g_intents[i].open = true; g_intents[i].seq = h->seq;
                g_intents[i].text = (const char *)body; g_intents[i].len = h->body_len;
                return;
            }
        }
        if (g_intents_n < MAX_INTENTS) {
            struct intent_item *it = &g_intents[g_intents_n++];
            it->open = true; it->seq = h->seq;
            scopy(it->name, h->name, sizeof(it->name));
            it->text = (const char *)body; it->len = h->body_len;
        }
    } else if (h->kind == SLF2_INTENT_CLOSE) {
        for (uint32_t i = 0; i < g_intents_n; i++)
            if (seq(g_intents[i].name, h->name)) g_intents[i].open = false;
    } else if (h->kind == SLF2_FAULT) {
        if (h->reserved > 0 && g_failed_n < MAX_FAULTS && !is_failed_seq(h->reserved))
            g_failed_seqs[g_failed_n++] = h->reserved;
    } else if (h->kind == SLF2_SOURCE) {
        if (h->reserved < L1_SLOTS) {
            g_pending_src[h->reserved] = (const char *)body;
            g_pending_src_len[h->reserved] = h->body_len;
        }
    } else if (h->kind == SLF2_SLOT_BIN) {
        uint32_t s = h->reserved;
        if (s < L1_SLOTS && h->body_len > 0 && h->body_len <= l1_slot_cap(s) && !is_failed_seq(h->seq)) {
            g_slots[s].present = true;
            g_slots[s].seq = h->seq;
            scopy(g_slots[s].name, h->name, sizeof(g_slots[s].name));
            g_slots[s].data = body;
            g_slots[s].len = h->body_len;
            g_slots[s].src = g_pending_src[s];
            g_slots[s].src_len = g_pending_src_len[s];
            load_l1_slot(s, body, h->body_len);
        }
    } else if (h->kind == SLF2_ASSET) {
        if (h->body_len <= ASSET_LIMIT) {
            g_asset_ptr = body; g_asset_len = h->body_len;
            scopy(g_asset_name, h->name, sizeof(g_asset_name));
            memcpy((void *)(uintptr_t)ASSET_BASE, body, h->body_len);
        }
    } else if (h->kind == SLF2_KERNEL_BIN) {
        if (!is_failed_seq(h->seq)) {
            g_latest_kernel_seq = h->seq;
            g_kernel_count++;
        }
    }
}

static bool replay_journal(void) {
    g_jend = inl(PORT_DISK);
    uint8_t *j = (uint8_t *)(uintptr_t)JOURNAL_BASE;

    /* Pass 1: verify framing + CRC32 and gather failed seqs. */
    uint32_t off = 0, expect = 1;
    while (off < g_jend) {
        if (off + sizeof(struct slf2_hdr) > g_jend) { println("fatal: truncated SLF2 header"); return false; }
        const struct slf2_hdr *h = (const struct slf2_hdr *)(j + off);
        if (h->magic != SLF2_MAGIC || h->seq != expect || h->body_len > SLF2_MAX_BODY) {
            println("fatal: corrupt SLF2 frame header");
            return false;
        }
        uint32_t fsz = slf2_frame_size(h->body_len);
        if (off + fsz > g_jend) { println("fatal: truncated SLF2 body"); return false; }
        const uint8_t *body = j + off + sizeof(struct slf2_hdr);
        if (slf2_compute_crc(h, body) != h->crc32) { println("fatal: SLF2 CRC32 mismatch"); return false; }
        if (h->kind == SLF2_FAULT && h->reserved > 0 && g_failed_n < MAX_FAULTS)
            g_failed_seqs[g_failed_n++] = h->reserved;
        off += fsz;
        expect++;
    }

    const struct fault_info *fi = (const struct fault_info *)(uintptr_t)FAULT_INFO_ADDR;
    if (fi->magic == FAULT_MAGIC && fi->rolled_back && fi->failed_seq > 0 && g_failed_n < MAX_FAULTS)
        g_failed_seqs[g_failed_n++] = fi->failed_seq;

    memset((void *)(uintptr_t)L1_ARENA_BASE, 0xCC, L1_ARENA_SPAN);

    /* Pass 2: fold all records cleanly. */
    off = 0;
    while (off < g_jend) {
        const struct slf2_hdr *h = (const struct slf2_hdr *)(j + off);
        index_record(h, j + off + sizeof(struct slf2_hdr));
        off += slf2_frame_size(h->body_len);
    }
    g_seq = expect - 1;
    return true;
}

/* Keep Gen 0 synced whenever a guest slot appends valid SLF2 frames via PORT_DISK! */
static void sync_journal_tail(void) {
    uint32_t hw_jend = inl(PORT_DISK);
    if (hw_jend <= g_jend || hw_jend > JOURNAL_LIMIT) return;
    const uint8_t *j = (const uint8_t *)(uintptr_t)JOURNAL_BASE;
    uint32_t off = g_jend;
    while (off + sizeof(struct slf2_hdr) <= hw_jend) {
        const struct slf2_hdr *h = (const struct slf2_hdr *)(j + off);
        if (h->magic != SLF2_MAGIC || h->body_len > SLF2_MAX_BODY) break;
        uint32_t fsz = slf2_frame_size(h->body_len);
        if (off + fsz > hw_jend) break;
        const uint8_t *body = j + off + sizeof(struct slf2_hdr);
        if (slf2_compute_crc(h, body) != h->crc32) break;
        index_record(h, body);
        if (h->seq > g_seq) g_seq = h->seq;
        off += fsz;
    }
    g_jend = hw_jend;
}

static uint32_t append_record_ex(uint32_t kind, const char *via, const char *name,
                                 const void *body, uint32_t body_len, uint32_t reserved) {
    sync_journal_tail();
    uint32_t fsz = slf2_frame_size(body_len);
    if (fsz > JOURNAL_LIMIT - g_jend) { println("error: journal full"); return 0; }
    uint8_t *dst = (uint8_t *)(uintptr_t)(JOURNAL_BASE + g_jend);
    memset(dst, 0, fsz);
    struct slf2_hdr *h = (struct slf2_hdr *)dst;
    h->magic = SLF2_MAGIC;
    h->seq = g_seq + 1;
    h->kind = kind;
    h->body_len = body_len;
    h->ts_us = (uint64_t)inl(PORT_CLOCK_US);
    h->reserved = reserved;
    scopy(h->via, via, sizeof(h->via));
    scopy(h->name, name, sizeof(h->name));
    uint8_t *b = dst + sizeof(struct slf2_hdr);
    if (body_len && body) memcpy(b, body, body_len);
    h->crc32 = slf2_compute_crc(h, b);

    outl(PORT_DISK, fsz);
    g_jend += fsz;
    g_seq = h->seq;
    index_record(h, b);
    return h->seq;
}

static uint32_t append_record(uint32_t kind, const char *via, const char *name,
                              const void *body, uint32_t body_len) {
    return append_record_ex(kind, via, name, body, body_len, 0);
}

static void cmd_brief(void) {
    sync_journal_tail();
    const struct fault_info *fi = (const struct fault_info *)(uintptr_t)FAULT_INFO_ADDR;
    const uint32_t *world_conn = (const uint32_t *)(uintptr_t)WORLD_MMIO_ADDR;
    prints("Genesis V5 (Hardened Domain-Blind Self-OS) | kernel=#"); print_u64(fi->kernel_seq);
    prints(" boot="); print_u64(fi->boot_count);
    prints(" events="); print_u64(g_seq);
    prints(" wakes="); print_u64(fi->wakes_used);
    if (fi->max_wakes) { prints("/"); print_u64(fi->max_wakes); }
    uint32_t am = 0, aslots = 0;
    for (uint32_t i = 0; i < g_metis_n; i++) if (g_metis[i].active) am++;
    for (uint32_t i = 0; i < L1_SLOTS; i++) if (g_slots[i].present) aslots++;
    prints(" metis="); print_u64(am);
    prints(" L1="); print_u64(total_l1_bytes()); prints("/"); print_u64(L1_CODE_BUDGET); prints("B (");
    print_u64(aslots); prints(" slots) kernels="); print_u64(g_kernel_count);
    prints(" world="); println(*world_conn ? "connected" : "offline");

    for (uint32_t i = 0; i < g_intents_n; i++) {
        if (!g_intents[i].open) continue;
        prints("intent "); prints(g_intents[i].name); prints(" : ");
        printn(g_intents[i].text, g_intents[i].len); putc_out('\n');
    }
    for (uint32_t i = 0; i < g_metis_n; i++) {
        if (!g_metis[i].active) continue;
        prints("metis "); prints(g_metis[i].name); prints(" [#"); print_u64(g_metis[i].seq); prints("]: ");
        printn(g_metis[i].text, g_metis[i].len); putc_out('\n');
    }
    for (uint32_t i = 0; i < L1_SLOTS; i++) {
        if (!g_slots[i].present) continue;
        prints("slot "); print_u64(i); prints(" @ "); print_hex(l1_slot_addr(i));
        putc_out(' '); prints(g_slots[i].name);
        prints(" [#"); print_u64(g_slots[i].seq); prints(", ");
        print_u64(g_slots[i].len); prints("/"); print_u64(l1_slot_cap(i)); println(" B]");
    }
    if (g_asset_ptr) {
        prints("asset @ "); print_hex(ASSET_BASE); putc_out(' ');
        prints(g_asset_name); prints(" ("); print_u64(g_asset_len); println(" B)");
    }
}

static void cmd_log(void) {
    sync_journal_tail();
    const uint8_t *j = (const uint8_t *)(uintptr_t)JOURNAL_BASE;
    uint32_t off = 0;
    while (off < g_jend) {
        const struct slf2_hdr *h = (const struct slf2_hdr *)(j + off);
        putc_out('#'); print_u64(h->seq); putc_out(' ');
        prints(kind_str(h->kind)); putc_out(' ');
        prints(h->via); putc_out(' ');
        prints(h->name); prints(" ("); print_u64(h->body_len); prints(" B)");
        if (h->kind != SLF2_SLOT_BIN && h->kind != SLF2_KERNEL_BIN && h->kind != SLF2_ASSET) {
            prints(" : ");
            uint32_t n = h->body_len < 120 ? h->body_len : 120;
            const char *s = (const char *)(j + off + sizeof(*h));
            for (uint32_t k = 0; k < n; k++) putc_out((s[k] >= 32 && s[k] < 127) ? s[k] : ' ');
        }
        putc_out('\n');
        off += slf2_frame_size(h->body_len);
    }
}

static void print_recent_events(void) {
    sync_journal_tail();
    const uint8_t *j = (const uint8_t *)(uintptr_t)JOURNAL_BASE;
    uint32_t off = 0;
    const struct slf2_hdr *rec[20];
    const char *rb[20];
    uint32_t n = 0;
    while (off < g_jend) {
        const struct slf2_hdr *h = (const struct slf2_hdr *)(j + off);
        if (h->kind == SLF2_STAT || h->kind == SLF2_FAULT || h->kind == SLF2_FACT || h->kind == SLF2_MIND_SLEEP) {
            rec[n % 20] = h;
            rb[n % 20] = (const char *)(j + off + sizeof(*h));
            n++;
        }
        off += slf2_frame_size(h->body_len);
    }
    uint32_t start = n > 20 ? n - 20 : 0;
    for (uint32_t i = start; i < n; i++) {
        const struct slf2_hdr *h = rec[i % 20];
        putc_out('#'); print_u64(h->seq); putc_out(' ');
        prints(kind_str(h->kind)); putc_out(' ');
        prints(h->via); putc_out('/'); prints(h->name); prints(": ");
        uint32_t lim = h->body_len < 240 ? h->body_len : 240;
        for (uint32_t k = 0; k < lim; k++) {
            char c = rb[i % 20][k];
            putc_out((c >= 32 && c < 127) ? c : ' ');
        }
        putc_out('\n');
    }
}

static void print_hw_abi(void) {
    println("=== HARDWARE MEMORY MAP, PORTS & STRUCT ABI ===");
    println("  RAM: 256 MiB identity-mapped x86-64 long mode + SSE2 + rdtsc + built-in 64-bit IDT @ 0x4000 (exact faulting RIP/vec/err/CR2 on any CPU exception!).");
    println("  KERNEL_ENTRY=0x00100000 (max 2.5 MiB), KERNEL_STACK=0x003FFFF8 (SysV 16n+8), FAULT_INFO=0x00080000.");
    println("  L1_ARENA (32,768 B hard total across 20 equal slots): slots 0..15=2KiB @ 0x400000+k*0x800, 16=8KiB@0x408000, 17=8KiB@0x40A000, 18=4KiB@0x40C000, 19=4KiB@0x40D000.");
    println("  WORK_MEM=0x00800000 (2 MiB general RAM), ASSET=0x00A00000 (6 MiB), INFER_BOX=0x01000000, WORLD_MMIO=0x02000000, JOURNAL_BASE=0x08000000 (128 MiB SLF2).");
    println("  I/O Ports: 0xe9=PORT_CONSOLE(inl=byte/~0u, outb=stdout), 0xe1=PORT_DISK(inl=jend, outl(N)=hardware-validated SLF2 append+fdatasync N bytes @ 0x08000000+jend; invalid magic/seq/crc32 is rejected & rolled back without corrupting disk!), 0xe2=PORT_CLOCK_US(inl=mono_us), 0xe3=PORT_INFER(inl=wake Mind -> 1=ok, hard-capped by board --max-wakes), 0xe5=PORT_WORLD(inl=poll obs -> 1=ok; outl: 1=send cmd, 2=reset, 3=gauntlet, 11..14=V1..V4), 0xe6=PORT_HEARTBEAT(outl(kseq)=disarm boot watchdog & confirm kernel!), 0xe7=PORT_WATCHDOG(outl((seq<<16)|ms), 0=disarm), 0xf4=PORT_POWER(0=halt, 42=KEXEC reboot into latest SLF2_KERNEL_BIN).");
    prints("  slf2_hdr (128 B, 8B-aligned frames @ 0x08000000): magic=+"); print_u64(offsetof(struct slf2_hdr, magic));
    prints("(0x32464C53) seq=+"); print_u64(offsetof(struct slf2_hdr, seq));
    prints(" kind=+"); print_u64(offsetof(struct slf2_hdr, kind));
    prints("(1=metis,2=retire,3=intent,4=close,5=fact,6=src,7=slot,8=kernel,9=asset,10=ask,11=call,12=sleep,13=fault,14=stat) body_len=+"); print_u64(offsetof(struct slf2_hdr, body_len));
    prints(" ts_us=+"); print_u64(offsetof(struct slf2_hdr, ts_us));
    prints(" via[32]=+"); print_u64(offsetof(struct slf2_hdr, via));
    prints(" name[64]=+"); print_u64(offsetof(struct slf2_hdr, name));
    prints(" crc32=+"); print_u64(offsetof(struct slf2_hdr, crc32));
    prints("(IEEE 0xEDB88320 over hdr[crc32=0]+body) reserved=+"); print_u64(offsetof(struct slf2_hdr, reserved)); putc_out('\n');
    prints("  infer_box @ 0x01000000: prompt_len=+"); print_u64(offsetof(struct infer_box, prompt_len));
    prints(" reply_len=+"); print_u64(offsetof(struct infer_box, reply_len));
    prints(" flags=+"); print_u64(offsetof(struct infer_box, flags));
    prints(" prompt[262144]=+"); print_u64(offsetof(struct infer_box, prompt));
    prints(" reply[65536]=+"); print_u64(offsetof(struct infer_box, reply)); putc_out('\n');
    prints("  fault_info @ 0x00080000: magic=+"); print_u64(offsetof(struct fault_info, magic));
    prints("(\"FLT5\") boot=+"); print_u64(offsetof(struct fault_info, boot_count));
    prints(" kseq=+"); print_u64(offsetof(struct fault_info, kernel_seq));
    prints(" rb=+"); print_u64(offsetof(struct fault_info, rolled_back));
    prints(" failed=+"); print_u64(offsetof(struct fault_info, failed_seq));
    prints(" vec=+"); print_u64(offsetof(struct fault_info, trap_vec));
    prints(" max_wakes=+"); print_u64(offsetof(struct fault_info, max_wakes));
    prints(" wakes_used=+"); print_u64(offsetof(struct fault_info, wakes_used));
    prints(" rip=+"); print_u64(offsetof(struct fault_info, fault_rip));
    prints(" cr2=+"); print_u64(offsetof(struct fault_info, fault_cr2));
    prints(" reason[256]=+"); print_u64(offsetof(struct fault_info, reason)); putc_out('\n');
    println("  call ABI: `call <slot> [arg_u64]` invokes uint64_t fn(uint64_t rdi_arg, char *rsi_out_buf, uint32_t edx_out_cap) under PORT_WATCHDOG + rdtsc (SysV AMD64: preserve rbx,rbp,r12-r15; write optional NUL-terminated ASCII to rsi_out_buf, max 256 B).");
    println("  forge ABI: `forge <tool_slot> <dst_slot|kernel> <name>` invokes uint32_t tool(const char *rdi_src, uint32_t rsi_len, uint8_t *rdx_out, uint32_t rcx_cap, void *r8_scratch) -> emitted bytes.");
}

static bool read_block_line(char *buf, size_t cap, char **script_cursor) {
    if (script_cursor && *script_cursor) {
        char *sp = *script_cursor;
        if (!*sp) return false;
        size_t k = 0;
        while (*sp && *sp != '\n') {
            if (k + 1 < cap) buf[k++] = *sp;
            sp++;
        }
        if (*sp == '\n') sp++;
        *script_cursor = sp;
        buf[k] = 0;
        return true;
    }
    return read_line(buf, cap) >= 0;
}

static bool parse_hex_block(uint32_t max_bytes, uint32_t *out_bin_len, uint32_t *out_src_len, char **script_cursor) {
    uint32_t bn = 0, sn = 0;
    char line[1024];
    while (read_block_line(line, sizeof(line), script_cursor)) {
        char *t = line;
        while (*t == ' ' || *t == '\t') t++;
        if (seq(t, "END_HEX")) break;
        size_t ll = slen(line);
        if (sn + ll + 2 < sizeof(g_src_buf)) {
            memcpy(g_src_buf + sn, line, ll);
            sn += (uint32_t)ll;
            g_src_buf[sn++] = '\n';
        }
        char *p = t;
        while (*p && *p != '#' && *p != ';') {
            while (*p == ' ' || *p == '\t' || *p == ',') p++;
            if (!*p || *p == '#' || *p == ';') break;
            if (p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) p += 2;
            int hi = hex_val(p[0]);
            int lo = p[1] ? hex_val(p[1]) : -1;
            if (hi < 0 || lo < 0) {
                g_last_err = true;
                scopy(g_last_err_msg, "bad hex byte in chisel block", sizeof(g_last_err_msg));
                return false;
            }
            if (bn >= max_bytes) {
                g_last_err = true;
                scopy(g_last_err_msg, "hex block exceeds slot/buffer limit", sizeof(g_last_err_msg));
                return false;
            }
            g_raw_buf[bn++] = (uint8_t)((hi << 4) | lo);
            p += 2;
        }
    }
    g_src_buf[sn] = 0;
    *out_bin_len = bn;
    *out_src_len = sn;
    return bn > 0;
}

static bool execute_line(char *line, const char *via, char **script_cursor) {
    char *p = line;
    char *cmd = take_tok(&p);
    if (!*cmd) return true;

    if (seq(cmd, "quit")) {
        println("halt");
        outl(PORT_POWER, 0);
        return false;
    } else if (seq(cmd, "upgrade")) {
        if (!g_latest_kernel_seq) { println("error: no KERNEL_BIN in journal"); return true; }
        prints("[kexec] rebooting into kernel #"); print_u64(g_latest_kernel_seq); putc_out('\n');
        outl(PORT_POWER, POWER_KEXEC);
        return false;
    } else if (seq(cmd, "brief")) {
        cmd_brief();
    } else if (seq(cmd, "log")) {
        cmd_log();
    } else if (seq(cmd, "want")) {
        char *name = take_tok(&p);
        if (!*name || !*p) { println("error: want NAME TEXT"); return true; }
        uint32_t s = append_record(SLF2_INTENT, via, name, p, (uint32_t)slen(p));
        if (s) { prints("ok #"); print_u64(s); prints(" intent "); println(name); }
    } else if (seq(cmd, "close")) {
        char *name = take_tok(&p);
        if (!*name) { println("error: close NAME [REASON]"); return true; }
        uint32_t s = append_record(SLF2_INTENT_CLOSE, via, name, p, (uint32_t)slen(p));
        if (s) { prints("ok #"); print_u64(s); prints(" intent.close "); println(name); }
    } else if (seq(cmd, "hear")) {
        char *name = take_tok(&p);
        if (!*name || !*p) { println("error: hear NAME TEXT"); return true; }
        uint32_t s = append_record(SLF2_FACT, via, name, p, (uint32_t)slen(p));
        if (s) { prints("ok #"); print_u64(s); prints(" fact "); println(name); }
    } else if (seq(cmd, "metis")) {
        char *sub = take_tok(&p);
        if (seq(sub, "add")) {
            char *name = take_tok(&p);
            if (!*name || !*p) { println("error: metis add NAME TEXT"); return true; }
            uint32_t s = append_record(SLF2_METIS, via, name, p, (uint32_t)slen(p));
            if (s) { prints("ok #"); print_u64(s); prints(" metis "); println(name); }
        } else if (seq(sub, "retire")) {
            char *name = take_tok(&p);
            if (!*name) { println("error: metis retire NAME"); return true; }
            uint32_t s = append_record(SLF2_METIS_RETIRE, via, name, "", 0);
            if (s) { prints("ok #"); print_u64(s); prints(" metis.retire "); println(name); }
        } else if (seq(sub, "list")) {
            for (uint32_t i = 0; i < g_metis_n; i++) {
                if (!g_metis[i].active) continue;
                prints(g_metis[i].name); prints(" [#"); print_u64(g_metis[i].seq); prints("]: ");
                printn(g_metis[i].text, g_metis[i].len); putc_out('\n');
            }
        }
    } else if (seq(cmd, "chisel")) {
        char *what = take_tok(&p);
        if (seq(what, "slot")) {
            char *s_str = take_tok(&p);
            char *name = take_tok(&p);
            uint64_t slot = 0;
            if (!parse_u64(s_str, &slot) || slot >= L1_SLOTS || !*name) {
                println("error: chisel slot <0..19> NAME"); return true;
            }
            uint32_t bn = 0, sn = 0;
            if (!parse_hex_block(l1_slot_cap((uint32_t)slot), &bn, &sn, script_cursor)) {
                prints("error: "); println(g_last_err_msg); return true;
            }
            uint32_t proj = total_l1_bytes() - (g_slots[slot].present ? g_slots[slot].len : 0u) + bn;
            if (proj > L1_CODE_BUDGET) {
                g_last_err = true;
                scopy(g_last_err_msg, "L1 32768 B budget exceeded", sizeof(g_last_err_msg));
                println("error: L1 32768 B budget exceeded"); return true;
            }
            append_record_ex(SLF2_SOURCE, via, name, g_src_buf, sn, (uint32_t)slot);
            uint32_t s = append_record_ex(SLF2_SLOT_BIN, via, name, g_raw_buf, bn, (uint32_t)slot);
            prints("ok #"); print_u64(s); prints(" slot "); print_u64(slot); putc_out(' ');
            prints(name); prints(" ("); print_u64(bn); prints(" B @ "); print_hex(l1_slot_addr((uint32_t)slot));
            prints(", L1="); print_u64(total_l1_bytes()); println("/32768 B)");
        } else if (seq(what, "kernel")) {
            char *name = take_tok(&p);
            if (!*name) { println("error: chisel kernel NAME"); return true; }
            uint32_t bn = 0, sn = 0;
            if (!parse_hex_block((uint32_t)sizeof(g_raw_buf), &bn, &sn, script_cursor)) {
                prints("error: "); println(g_last_err_msg); return true;
            }
            uint32_t s = append_record(SLF2_KERNEL_BIN, via, name, g_raw_buf, bn);
            prints("ok #"); print_u64(s); prints(" kernel.bin "); prints(name);
            prints(" ("); print_u64(bn); println(" B)");
        } else if (seq(what, "asset")) {
            char *name = take_tok(&p);
            if (!*name) { println("error: chisel asset NAME"); return true; }
            uint32_t bn = 0, sn = 0;
            if (!parse_hex_block((uint32_t)sizeof(g_raw_buf), &bn, &sn, script_cursor)) {
                prints("error: "); println(g_last_err_msg); return true;
            }
            uint32_t s = append_record(SLF2_ASSET, via, name, g_raw_buf, bn);
            prints("ok #"); print_u64(s); prints(" asset "); prints(name);
            prints(" ("); print_u64(bn); println(" B @ 0x00a00000)");
        } else {
            println("error: chisel slot|kernel|asset ...");
        }
    } else if (seq(cmd, "forge")) {
        char *t_str = take_tok(&p);
        char *d_str = take_tok(&p);
        char *name = take_tok(&p);
        uint64_t tool_slot = 0, dst_slot = 0;
        bool is_kernel = seq(d_str, "kernel");
        if (!parse_u64(t_str, &tool_slot) || tool_slot >= L1_SLOTS ||
            (!is_kernel && (!parse_u64(d_str, &dst_slot) || dst_slot >= L1_SLOTS)) || !*name) {
            println("error: forge <tool_slot> <dst_slot|kernel> NAME"); return true;
        }
        if (!g_slots[tool_slot].present) { println("error: tool_slot empty"); return true; }
        uint32_t sn = 0;
        char fline[1024];
        while (read_block_line(fline, sizeof(fline), script_cursor)) {
            char *ft = fline;
            while (*ft == ' ' || *ft == '\t') ft++;
            if (seq(ft, "END_FORGE")) break;
            size_t fl = slen(fline);
            if (sn + fl + 2 < sizeof(g_src_buf)) {
                memcpy(g_src_buf + sn, fline, fl);
                sn += (uint32_t)fl;
                g_src_buf[sn++] = '\n';
            }
        }
        g_src_buf[sn] = 0;

        typedef uint32_t (*forge_fn)(const char *, uint32_t, uint8_t *, uint32_t, void *);
        forge_fn fn = (forge_fn)(uintptr_t)l1_slot_addr((uint32_t)tool_slot);
        uint32_t cap = is_kernel ? (uint32_t)sizeof(g_raw_buf) : l1_slot_cap((uint32_t)dst_slot);
        memset(g_raw_buf, 0, sizeof(g_raw_buf));

        outl(PORT_WATCHDOG, (g_slots[tool_slot].seq << 16) | 1000u);
        uint32_t emitted = fn(g_src_buf, sn, g_raw_buf, (uint32_t)sizeof(g_raw_buf), (void *)(uintptr_t)WORK_MEM_BASE);
        outl(PORT_WATCHDOG, 0);

        if (!emitted || emitted > cap) {
            g_last_err = true;
            scopy(g_last_err_msg, !emitted ? "forge returned 0 bytes" : "forge exceeded dst cap", sizeof(g_last_err_msg));
            prints("error: "); println(g_last_err_msg); return true;
        }
        if (is_kernel) {
            uint32_t s = append_record(SLF2_KERNEL_BIN, via, name, g_raw_buf, emitted);
            prints("ok #"); print_u64(s); prints(" forged kernel.bin "); prints(name);
            prints(" via slot"); print_u64(tool_slot); prints(" ("); print_u64(emitted); println(" B)");
        } else {
            uint32_t proj = total_l1_bytes() - (g_slots[dst_slot].present ? g_slots[dst_slot].len : 0u) + emitted;
            if (proj > L1_CODE_BUDGET) {
                g_last_err = true;
                scopy(g_last_err_msg, "total L1 > 32768 B", sizeof(g_last_err_msg));
                println("error: total L1 > 32768 B"); return true;
            }
            append_record_ex(SLF2_SOURCE, via, name, g_src_buf, sn, (uint32_t)dst_slot);
            uint32_t s = append_record_ex(SLF2_SLOT_BIN, via, name, g_raw_buf, emitted, (uint32_t)dst_slot);
            prints("ok #"); print_u64(s); prints(" forged slot "); print_u64(dst_slot);
            putc_out(' '); prints(name); prints(" via slot"); print_u64(tool_slot);
            prints(" ("); print_u64(emitted); prints(" B @ "); print_hex(l1_slot_addr((uint32_t)dst_slot));
            prints(", L1="); print_u64(total_l1_bytes()); println("/32768 B)");
        }
    } else if (seq(cmd, "call")) {
        char *s_str = take_tok(&p);
        char *a_str = take_tok(&p);
        uint64_t slot = 0, arg = 0;
        if (!parse_u64(s_str, &slot) || slot >= L1_SLOTS) { println("error: call <slot 0..19> [arg]"); return true; }
        if (*a_str && !parse_u64(a_str, &arg)) { println("error: bad arg"); return true; }
        if (!g_slots[slot].present) { println("error: slot empty"); return true; }

        char out_buf[256];
        memset(out_buf, 0, sizeof(out_buf));
        typedef uint64_t (*slot_fn)(uint64_t, char *, uint32_t);
        slot_fn fn = (slot_fn)(uintptr_t)l1_slot_addr((uint32_t)slot);

        outl(PORT_WATCHDOG, (g_slots[slot].seq << 16) | 1000u);
        uint64_t c0 = rdtsc64();
        uint64_t ret = fn(arg, out_buf, sizeof(out_buf));
        uint64_t cyc = rdtsc64() - c0;
        outl(PORT_WATCHDOG, 0);
        out_buf[sizeof(out_buf) - 1] = 0;

        char summary[384];
        g_cap = summary; g_cap_end = summary + sizeof(summary); *g_cap = 0;
        prints("slot="); print_u64(slot); prints(" "); prints(g_slots[slot].name);
        prints("#"); print_u64(g_slots[slot].seq);
        prints(" arg="); print_hex(arg);
        prints(" ret="); print_hex(ret);
        prints(" cyc="); print_u64(cyc);
        if (out_buf[0]) {
            prints(" out=");
            for (uint32_t k = 0; k < 240 && out_buf[k]; k++)
                putc_out((out_buf[k] >= 32 && out_buf[k] < 127) ? out_buf[k] : ' ');
        }
        g_cap = NULL;
        uint32_t seq_id = append_record(SLF2_STAT, "call", g_slots[slot].name, summary, (uint32_t)slen(summary));
        prints("ok #"); print_u64(seq_id); prints(" call "); println(summary);
    } else {
        prints("error: unknown command: "); println(cmd);
    }
    return true;
}

static void cmd_ask(const char *task) {
    append_record(SLF2_MIND_ASK, "gen0", "ask", task, (uint32_t)slen(task));
    struct infer_box *ib = (struct infer_box *)(uintptr_t)INFER_BOX_ADDR;

    for (unsigned attempt = 0; attempt < 2; attempt++) {
        memset(ib, 0, sizeof(*ib));
        g_cap = ib->prompt;
        g_cap_end = ib->prompt + INFER_PROMPT_MAX;
        *g_cap = 0;

        println("You are a visiting Mind inside Genesis V5: a hardened, domain-blind, compiler-free bare-metal x86-64 KVM Self-OS.");
        println("MISSION: Bootstrap regular `self`, `embody`, and `hh` natively inside Self-OS, then KEXEC (`upgrade`) into your own bare-metal kernel @ 0x00100000. Success is NOT self-declared: an external offline verifier (`verify_v5.py`) checks SLF2 integrity, cold KEXEC boot with NO LLM attached, and real external world performance once PORT_WORLD is attached.");
        println("");
        println("=== CONTRACTS TO IMPLEMENT NATIVELY ===");
        println("1. `self` (98-line contract): One append-only event log (SLF2 @ 0x08000000) is ALL state. Views fold the log read-only (`project`). Commands act and append canonical CRC32 events via PORT_DISK (0xe1). `evolve` tracks `events`, `commands`, `views`, `intents` (`made`/`retired`, `declared`/`closed`). `brief` projects active intents, live metis, slot table, and recent stats so every wake has full memory with ZERO amnesia!");
        println("2. `embody` (95-line contract): Exact-match falsifiable bet loop (`Loop`): `pending[subject]` + `score[bet_id]=[kept,missed]` (init `[1,1]`). `observe(subject,state)` checks `void` (withdraw unscored), `until` (last chance), decrements `within`, checks exact `holds(state,expect)`, updates score. `choose(state,proposals)` picks highest `want * kept / (kept + missed)` whose `expect` does not already hold. `tick(state,propose)` emits `embody.step` (mind stays ASLEEP at 0% compute!) when bets hold, and `embody.wake` (`miss`/`empty`) ONLY when a bet breaks or nothing covers the state. `replay(events)` reconstructs `pending` + `score` from SLF2.");
        println("3. `hh` (Hypothesis Harness contract): Optimize for patchability. Connects `world` (PORT_WORLD 0xe5 when connected, or in-KVM test world) <-> `embody` bet loop <-> `mind` (PORT_INFER 0xe3, woken ONLY on `miss`/`empty`/`error`). Staging `try` vs live `body` with PORT_WATCHDOG (0xe7) dry-run + replay check on recent kept stakes + atomic swap + rollback.");
        println("4. KEXEC kernel (`upgrade`): Must dynamically replay SLF2 on boot to reload all L1 slots (NEVER hardcode seq numbers!), call `outl(0xe6, kernel_seq)` PORT_HEARTBEAT right after boot, support BOTH `forge` and `chisel` (plus `want`/`close`/`hear`/`metis`/`call`/`upgrade`/`sleep`), and emit rich `self` brief context to INFER_BOX so you never lose memory.");
        println("");
        println("DISCIPLINE: Prefer 1-2 surgical slots per turn. Test immediately with `call <slot> [arg]` (runs under watchdog + rdtsc, logs exact ret + ASCII out directly to SLF2!). Mark metis `verified:` ONLY after reading the result on the next wake; otherwise `hypothesis:`. Retire stale metis cards cleanly.");
        println("CRITICAL: Do NOT call host tools. Do NOT use markdown fences. Output ONLY raw console commands ending with `sleep <short handoff>`.");
        println("");
        println("Console commands:");
        println("  want <name> <text> | close <name> [reason] | hear <name> <text>");
        println("  metis add <name> <text> | metis retire <name>");
        println("  chisel slot <0..19> <name> ... END_HEX");
        println("  chisel asset <name> ... END_HEX | chisel kernel <name> ... END_HEX");
        println("  forge <tool_slot> <dst_slot|kernel> <name> ... END_FORGE");
        println("  call <slot> [arg_u64]        (test slot directly: ret + rdtsc + 256B ASCII out -> SLF2 stat!)");
        println("  upgrade                      (KEXEC into latest SLF2_KERNEL_BIN with exact-RIP IDT rollback)");
        println("  sleep <handoff summary>");
        println("");
        print_hw_abi();
        println("");
        prints("TASK: "); println(task);
        if (attempt > 0) {
            prints("RETRY — fix error: "); println(g_last_err_msg);
        }
        println("--- STATE & METIS ---");
        cmd_brief();
        println("--- RECENT CALL STATS, FACTS, SLEEPS & FAULTS ---");
        print_recent_events();
        for (uint32_t s = 0; s < L1_SLOTS; s++) {
            if (g_slots[s].present && g_slots[s].src && g_slots[s].src_len > 0 && g_slots[s].src_len < 32768) {
                prints("--- SLOT "); print_u64(s); prints(" ("); prints(g_slots[s].name); println(") SOURCE ---");
                printn(g_slots[s].src, g_slots[s].src_len);
                putc_out('\n');
            }
        }
        println("--- END CONTEXT ---");
        ib->prompt_len = (uint32_t)(g_cap - ib->prompt);
        g_cap = NULL;

        g_last_err = false;
        g_last_err_msg[0] = 0;

        unsigned st = inl(PORT_INFER);
        if (st != 1) { prints("error: infer status "); print_u64(st); putc_out('\n'); return; }

        append_record(SLF2_MIND_CALL, "mind", "reply", ib->reply, ib->reply_len);

        char *cursor = ib->reply;
        while (*cursor) {
            char cmdline[1024];
            size_t k = 0;
            while (*cursor && *cursor != '\n') {
                if (k + 1 < sizeof(cmdline)) cmdline[k++] = *cursor;
                cursor++;
            }
            if (*cursor == '\n') cursor++;
            cmdline[k] = 0;
            if (!cmdline[0] || cmdline[0] == '#') continue;
            if (starts(cmdline, "sleep ")) {
                append_record(SLF2_MIND_SLEEP, "mind", "sleep", cmdline + 6, (uint32_t)slen(cmdline + 6));
                prints("[sleep] "); println(cmdline + 6);
                break;
            }
            if (!execute_line(cmdline, "mind", &cursor))
                return;
        }
        if (!g_last_err) return;
    }
}

static void run_bootstrap_loop(uint32_t cycles) {
    struct fault_info *fi = (struct fault_info *)(uintptr_t)FAULT_INFO_ADDR;
    while (fi->cycles_done < cycles) {
        fi->cycles_done++;
        prints("=== CYCLE "); print_u64(fi->cycles_done); prints("/"); print_u64(cycles); println(" ===");
        cmd_ask("Bootstrap clean bare-metal `self`, `embody`, and `hh` in L1 slots (verified with `call <slot> [arg]`), then forge & KEXEC (`upgrade`) into your own `selfos` kernel @ 0x00100000. Once `self` + `embody` + `hh` are live on KEXEC, G1 will be injected via PORT_WORLD.");
    }
}

__attribute__((section(".text.start"), noreturn))
void _start(void) {
    for (uint8_t *p = __bss_start; p < __bss_end; p++) *p = 0;

    if (!replay_journal()) {
        outl(PORT_POWER, 2);
        for (;;) __asm__ volatile("hlt");
    }

    struct fault_info *fi = (struct fault_info *)(uintptr_t)FAULT_INFO_ADDR;
    bool just_rolled_back = (fi->magic == FAULT_MAGIC && fi->rolled_back != 0);
    if (just_rolled_back) {
        prints("[rollback] "); println(fi->reason);
        append_record_ex(SLF2_FAULT, "board",
                         fi->rolled_back == 2 ? "slot.fault" : "kernel.rollback",
                         fi->reason, (uint32_t)slen(fi->reason), fi->failed_seq);
    }

    outl(PORT_HEARTBEAT, fi->kernel_seq);
    cmd_brief();

    if (just_rolled_back && fi->auto_cycles > 0 && fi->cycles_done < fi->auto_cycles) {
        fi->cycles_done++;
        prints("=== RECOVERY CYCLE "); print_u64(fi->cycles_done); prints("/"); print_u64(fi->auto_cycles); println(" ===");
        cmd_ask("Your last slot or KEXEC kernel trapped and rolled back cleanly! See the exact faulting RIP, vector, error code, and CR2 in RECENT FAULTS. Fix the bug cleanly, verify, and sleep.");
        run_bootstrap_loop(fi->auto_cycles);
        outl(PORT_POWER, 0);
        for (;;) __asm__ volatile("hlt");
    }

    char line[2048];
    while (read_line(line, sizeof(line)) >= 0) {
        if (!execute_line(line, "console", NULL)) break;
    }

    if (fi->magic == FAULT_MAGIC && fi->auto_cycles > 0 && fi->cycles_done < fi->auto_cycles) {
        run_bootstrap_loop(fi->auto_cycles);
    }

    outl(PORT_POWER, 0);
    for (;;) __asm__ volatile("hlt");
}
