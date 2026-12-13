#ifndef X2V_OEM_SPOTMAP_H
#define X2V_OEM_SPOTMAP_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

enum {
    X2V_DPC_W = 3888, X2V_DPC_H = 2912,
    X2V_DPC_MAX_SITES = 32768,
    /* Conservative trial gate in linear U16 codes; must be verified at recorded gain. */
    X2V_DPC_EXCESS = 2048,
};

struct x2v_dpc_patch {
    uint16_t value;
    uint8_t armed;
};

/* Supported firmware and live readout must both be pinned by caller before use.
 * Read the camera's OEM still file; return sorted unique y*W+x into caller storage.
 * 0 success (possibly zero sites); -1 invalid/failure, count reset, do not use result.
 * The generated map remains in memory; no camera or OEM writes are performed. */
int x2v_dpc_read_col(FILE *oem, uint32_t *sites, size_t capacity, size_t *count);

/* Exposed for offline audit; 0 means a mapped interior sample, 1 means not sampled,
 * outside crop or excluded for a missing 2-pixel neighbour. */
int x2v_dpc_from_sensor(uint32_t sx, uint32_t sy, uint32_t *site);

/* Read-only planning is also safe on a decoder-owned Bayer plane. */
int x2v_dpc_plan(const uint16_t *raster, size_t stride, size_t samples,
                 const uint32_t *sites, size_t count, struct x2v_dpc_patch *scratch);

/* Single invocation after existing reconstruction, before encoding an owned,
 * linear normalized Bayer buffer. Storage supplied by caller (count patches).
 * The whole first pass reads unchanged neighbours; only armed sites are written.
 * SIZE: input is exactly X2V_DPC_H rows with stride in U16 samples. */
int x2v_dpc_repair(uint16_t *raster, size_t stride, size_t samples,
                  const uint32_t *sites, size_t count, struct x2v_dpc_patch *scratch,
                  size_t *changed);
#endif
