#pragma once
#include <stdint.h>

/* Genesis V4 — Minimal, Domain-Blind Bare-Metal x86-64 KVM Board.
 *   - 256 MiB identity-mapped x86-64 KVM RAM + SSE2 + rdtsc
 *   - Built-in 64-bit IDT @ 0x4000 so CPU faults report exact RIP/vec/err/CR2
 *   - 128 MiB CRC32 append-only SLF2 journal @ 0x08000000
 *   - ZERO compiler port, ZERO domain code in Gen 0! */

#define RAM_SIZE        (256u << 20)
#define IDT_BASE        0x00004000u /* 32 x 16B = 512B default exception IDT */
#define IDT_STUBS_BASE  0x00005000u /* 32 x 16B = 512B trap stubs (outl PORT_TRAP, vec) */
#define FAULT_INFO_ADDR 0x00080000u

#define KERNEL_ENTRY    0x00100000u
#define KERNEL_LIMIT    0x00280000u /* 2.5 MiB max kernel */
#define KERNEL_STACK    0x003FFFF8u /* SysV 16n+8 at _start */

/* Unified 32 KiB L1 Instruction Cache Budget Arena (20 slots, all equal):
 *   Slots  0..15: 16 x 2048 B @ 0x00400000 + k*0x800  (0x400000..0x407FFF)
 *   Slots 16..17:  2 x 8192 B @ 0x00408000, 0x0040A000
 *   Slots 18..19:  2 x 4096 B @ 0x0040C000, 0x0040D000
 *   Hard total active code cap across ALL 20 slots combined: 32,768 B (32 KiB). */
#define L1_ARENA_BASE   0x00400000u
#define L1_SLOT_SIZE    2048u
#define L1_SLOT_SIZE_4K 4096u
#define L1_SLOT_SIZE_8K 8192u
#define L1_SLOTS        20u
#define L1_CODE_BUDGET  32768u
#define L1_ARENA_SPAN   0xE000u

static inline uint32_t l1_slot_addr(uint32_t s) {
    if (s < 16u) return L1_ARENA_BASE + s * L1_SLOT_SIZE;
    if (s < 18u) return L1_ARENA_BASE + 0x8000u + (s - 16u) * L1_SLOT_SIZE_8K;
    return L1_ARENA_BASE + 0xC000u + (s - 18u) * L1_SLOT_SIZE_4K;
}

static inline uint32_t l1_slot_cap(uint32_t s) {
    if (s < 16u) return L1_SLOT_SIZE;
    if (s < 18u) return L1_SLOT_SIZE_8K;
    return L1_SLOT_SIZE_4K;
}

#define WORK_MEM_BASE   0x00800000u /* 2 MiB general persistent organism RAM */
#define WORK_MEM_LIM    0x00200000u
#define ASSET_BASE      0x00A00000u /* 6 MiB constant tables / assets */
#define ASSET_LIMIT     0x00600000u

#define INFER_BOX_ADDR  0x01000000u
#define WORLD_MMIO_ADDR 0x02000000u
#define JOURNAL_BASE    0x08000000u
#define JOURNAL_LIMIT   (RAM_SIZE - JOURNAL_BASE) /* 128 MiB SLF2 */

/* Hardware I/O Ports */
#define PORT_CONSOLE    0xe9 /* inl: byte or ~0u EOF; outb: write stdout byte */
#define PORT_DISK       0xe1 /* inl: journal bytes; outl: append+fdatasync N bytes */
#define PORT_CLOCK_US   0xe2 /* inl: monotonic microseconds mod 2^32 */
#define PORT_INFER      0xe3 /* inl: synchronous completion on INFER_BOX */
#define PORT_WORLD      0xe5 /* inl: poll obs; outl: 1=send cmd, 2=reset, 3=gauntlet, 11..14=V1..V4 */
#define PORT_HEARTBEAT  0xe6 /* outl: mark current kernel seq healthy & disarm boot watchdog */
#define PORT_WATCHDOG   0xe7 /* outl: (trial_seq << 16) | timeout_ms; 0 = disarm */
#define PORT_TRAP       0xe8 /* internal: default IDT exception vector -> exact-RIP rollback */
#define PORT_POWER      0xf4 /* outl: 0..41 halt; 42 = KEXEC reboot */

#define POWER_KEXEC     42u
#define FAULT_MAGIC     0x464C5435u /* "FLT5" */

struct fault_info {
    uint32_t magic;
    uint32_t boot_count;
    uint32_t kernel_seq;
    uint32_t prev_good_seq;
    uint32_t rolled_back;   /* 1 = kernel rollback, 2 = slot rollback */
    uint32_t failed_seq;
    uint32_t exit_reason;
    uint32_t trap_vec;
    uint32_t auto_cycles;
    uint32_t cycles_done;
    uint32_t max_wakes;
    uint32_t wakes_used;
    uint64_t trap_err;
    uint64_t fault_rip;
    uint64_t fault_rsp;
    uint64_t fault_cr2;
    uint64_t fault_rax;
    char     reason[256];
};

#define INFER_PROMPT_MAX (256u * 1024u)
#define INFER_REPLY_MAX  (64u * 1024u)

struct infer_box {
    uint32_t prompt_len;
    uint32_t reply_len;
    uint32_t max_tokens;
    uint32_t flags;
    char     prompt[INFER_PROMPT_MAX];
    char     reply[INFER_REPLY_MAX];
};
