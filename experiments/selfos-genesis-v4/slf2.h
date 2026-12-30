#pragma once
#include <stdint.h>
#include <stddef.h>

/* SLF2: Variable-length, 8-byte aligned, CRC32-protected append-only event log.
 * Pure substrate — zero domain schemas. */

#define SLF2_MAGIC    0x32464C53u /* "SLF2" */
#define SLF2_MAX_BODY (16u * 1024u * 1024u)

enum slf2_kind {
    SLF2_METIS        = 1,  /* Metis card */
    SLF2_METIS_RETIRE = 2,  /* Retire metis card */
    SLF2_INTENT       = 3,  /* Open intent */
    SLF2_INTENT_CLOSE = 4,  /* Close intent */
    SLF2_FACT         = 5,  /* General event / fact / embody.step / embody.wake */
    SLF2_SOURCE       = 6,  /* Annotated hex / source (reserved = slot 0..19) */
    SLF2_SLOT_BIN     = 7,  /* Raw x86-64 L1 slot binary (reserved = slot 0..19) */
    SLF2_KERNEL_BIN   = 8,  /* Raw x86-64 OS kernel binary */
    SLF2_ASSET        = 9,  /* Raw binary asset @ 0x00A00000 */
    SLF2_MIND_ASK     = 10, /* Wake request */
    SLF2_MIND_CALL    = 11, /* Mind reply */
    SLF2_MIND_SLEEP   = 12, /* Mind handoff */
    SLF2_FAULT        = 13, /* Hardware trap/watchdog rollback (reserved = failed_seq) */
    SLF2_STAT         = 14  /* Generic call / world telemetry */
};

struct slf2_hdr {
    uint32_t magic;
    uint32_t seq;
    uint32_t kind;
    uint32_t body_len;
    uint64_t ts_us;
    char     via[32];
    char     name[64];
    uint32_t crc32;
    uint32_t reserved;
};

_Static_assert(sizeof(struct slf2_hdr) == 128, "slf2_hdr must be 128 bytes");

static inline uint32_t slf2_aligned_len(uint32_t body_len) {
    return (body_len + 7u) & ~7u;
}

static inline uint32_t slf2_frame_size(uint32_t body_len) {
    return (uint32_t)sizeof(struct slf2_hdr) + slf2_aligned_len(body_len);
}

static inline uint32_t slf2_crc32_update(uint32_t crc, const void *data, size_t n) {
    const uint8_t *p = (const uint8_t *)data;
    for (size_t i = 0; i < n; i++) {
        crc ^= p[i];
        for (int b = 0; b < 8; b++)
            crc = (crc >> 1) ^ (0xEDB88320u & (uint32_t)-(int32_t)(crc & 1u));
    }
    return crc;
}

static inline uint32_t slf2_compute_crc(const struct slf2_hdr *hdr, const void *body) {
    struct slf2_hdr copy = *hdr;
    copy.crc32 = 0;
    uint32_t c = ~0u;
    c = slf2_crc32_update(c, &copy, sizeof(copy));
    if (hdr->body_len && body)
        c = slf2_crc32_update(c, body, hdr->body_len);
    return ~c;
}
