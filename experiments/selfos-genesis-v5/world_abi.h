#pragma once
#include <stdint.h>

/* Exact 500 Hz 43-DOF Unitree G1 binary ABI shared with external RoboCasa world.
 * Slot 0 at 0x00400000 is called directly as:
 *   int slot0(const struct world_obs *rdi, struct world_cmd *rsi, struct organ_ctx *rdx); */

#define G1_MOTORS 43

#define WORLD_FLAG_VALID       (1u << 0)
#define WORLD_FLAG_FALLEN      (1u << 1)
#define WORLD_FLAG_SUCCESS     (1u << 2)
/* Host/kernel-only gauntlet telemetry bits (masked out of obs_copy before slot 0 sees obs!). */
#define WORLD_FLAG_GAUNTLET    (1u << 4)
#define WORLD_FLAG_SHOVE_HIT   (1u << 5)
#define WORLD_FLAG_RECOVERED   (1u << 6)
#define WORLD_OBS_VISIBLE_MASK 0x0Fu

#define CMD_MASK_Q   (1u << 0)
#define CMD_MASK_DQ  (1u << 1)
#define CMD_MASK_KP  (1u << 2)
#define CMD_MASK_KD  (1u << 3)
#define CMD_MASK_TAU (1u << 4)

/* PORT_WORLD outl command codes:
 *   1 = send world_cmd
 *   2 = nominal Stage 1 reset ('R')
 *   3 = Stage 2 blind Shove & Knockdown Gauntlet reset ('G')
 *  11..19 = deterministic perturbed Stage 1 start variants 1..9 ('V' <u8>) */
#define WORLD_RESET_NOMINAL  2u
#define WORLD_RESET_GAUNTLET 3u
#define WORLD_RESET_VAR_BASE 10u

struct world_obs {
    uint64_t tick;
    uint32_t ep;
    uint32_t task_idx;
    uint32_t flags;
    uint32_t layout_id;
    uint32_t style_id;
    uint32_t score;
    uint32_t total_tasks;
    uint32_t retina_seq;
    uint32_t retina_w;
    uint32_t retina_h;
    float    t;
    float    ep_t;
    float    upright;
    float    pelvis_pos[3];
    float    pelvis_quat[4];
    float    pelvis_vel[3];
    float    pelvis_angvel[3];
    float    l_hand[3];
    float    r_hand[3];
    float    l_foot[3];
    float    r_foot[3];
    float    foot_fn[2];
    float    q[G1_MOTORS];
    float    dq[G1_MOTORS];
    float    tau[G1_MOTORS];
    char     task_name[64];
    char     task_lang[192];
    uint32_t _pad;
};
_Static_assert(sizeof(struct world_obs) == 944, "world_obs must be 944 bytes");

struct world_cmd {
    uint32_t cmd_seq;
    uint32_t active_mask;
    float    q[G1_MOTORS];
    float    dq[G1_MOTORS];
    float    kp[G1_MOTORS];
    float    kd[G1_MOTORS];
    float    tau[G1_MOTORS];
};
_Static_assert(sizeof(struct world_cmd) == 868, "world_cmd must be 868 bytes");

struct world_mmio {
    uint32_t connected;
    uint32_t obs_ready;
    uint32_t cmd_sent;
    uint32_t reserved;
    struct world_obs obs;
    struct world_cmd cmd;
};

struct organ_ctx {
    void          *state;       /* +0:  0x00800000 (2 MiB zeroed scratchpad) */
    uint32_t       state_size;  /* +8:  0x00200000 */
    uint32_t       ticks_run;   /* +12: tick counter inside current trial */
    const void    *asset;       /* +16: 0x00A00000 (latest chiseled asset table) */
    uint32_t       asset_size;  /* +24: asset bytes */
    uint32_t       reserved;    /* +28 */
    const uint8_t *retina;      /* +32: 0x02100000 */
    uint32_t       retina_size; /* +40 */
    uint32_t       _pad;        /* +44 */
    char           diag[256];   /* +48: optional NUL-terminated in-tick flight recorder */
};
_Static_assert(sizeof(struct organ_ctx) == 304, "organ_ctx must be 304 bytes");

typedef int (*slot0_fn)(const struct world_obs *obs,
                        struct world_cmd *cmd,
                        struct organ_ctx *ctx);
