#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include "oem_spotmap.h"
#include <limits.h>
#include <stdlib.h>

enum { SENSOR_W = 11760, SENSOR_H = 8842, COL_HDR = 488, TAIL = 4096 };
enum { XOFF = 16, YOFF = 32, BLOCK_ROWS = 4, BLOCKS = SENSOR_H / BLOCK_ROWS,
       HEAD_ROWS = SENSOR_H % BLOCK_ROWS, FPN_BYTES = SENSOR_W * BLOCK_ROWS * 2,
       STEP = FPN_BYTES + TAIL };

static uint16_t le16(const unsigned char *p) {
    return (uint16_t)(p[0] | (uint16_t)p[1] << 8);
}
static uint32_t le32(const unsigned char *p) {
    return (uint32_t)le16(p) | (uint32_t)le16(p + 2) << 16;
}
static uint64_t le64(const unsigned char *p) {
    return (uint64_t)le32(p) | (uint64_t)le32(p + 4) << 32;
}
static int read_at(FILE *f, uint64_t pos, unsigned char *buf, size_t n, uint64_t size) {
    if (pos > size || n > size - pos || pos > INT64_MAX) return -1;
    return fseeko(f, (off_t)pos, SEEK_SET) == 0 && fread(buf, 1, n, f) == n ? 0 : -1;
}

int x2v_dpc_from_sensor(uint32_t sx, uint32_t sy, uint32_t *site) {
    if (!site || sx >= SENSOR_W || sy >= SENSOR_H || sy % 3) return 1;
    uint32_t phase = sx % 2;
    if (sx < 3 * phase) return 1;
    uint32_t rx = ((sx - 3 * phase) / 6) * 2 + phase, ry = sy / 3;
    if (rx < XOFF + 2 || ry < YOFF + 2 ||
        rx >= XOFF + X2V_DPC_W - 2 || ry >= YOFF + X2V_DPC_H - 2) return 1;
    *site = (rx - XOFF) + (ry - YOFF) * X2V_DPC_W;
    return 0;
}

static int by_site(const void *a, const void *b) {
    uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
    return (x > y) - (x < y);
}

int x2v_dpc_read_col(FILE *oem, uint32_t *sites, size_t capacity, size_t *count) {
    if (!count) return -1;
    *count = 0;
    if (!oem || !sites || !capacity || capacity > X2V_DPC_MAX_SITES ||
        fseeko(oem, 0, SEEK_END)) return -1;
    off_t length = ftello(oem);
    if (length < COL_HDR || length > (off_t)1024 * 1024 * 1024) return -1;
    uint64_t size = (uint64_t)length;
    unsigned char header[COL_HDR], mode[32], tail[TAIL];
    if (read_at(oem, 0, header, sizeof(header), size) || le32(header + 0x50) != 4 ||
        le32(header + 0xac) != 1) return -1;
    uint64_t directory = le64(header + 0xb0);
    if (directory < COL_HDR || read_at(oem, directory, mode, sizeof(mode), size) ||
        le32(mode) != 0 || le32(mode + 4) != SENSOR_W || le32(mode + 8) != SENSOR_H)
        return -1;
    uint64_t fpn = le64(mode + 16), end = le64(mode + 24);
    if (end > size || fpn < directory + sizeof(mode) || end < fpn ||
        end - fpn != (uint64_t)STEP * BLOCKS) return -1;
    size_t n = 0;
    for (uint32_t physical = 0; physical < BLOCKS; physical++) {
        uint32_t logical = physical ? physical - 1 : BLOCKS - 1;
        uint32_t base_y = HEAD_ROWS + logical * BLOCK_ROWS;
        /* Rows known discarded by MODE21 may share a block with used rows; keep
         * the full validated block parse, but only project actually sampled y. */
        if (read_at(oem, fpn + physical * (uint64_t)STEP + FPN_BYTES, tail, TAIL, size)) return -1;
        size_t word = 0;
        for (unsigned tier = 0; tier < 3; tier++) {
            if (word >= TAIL / 2) return -1;
            size_t m = le16(tail + 2 * word++);
            if (m > TAIL / 2 - word) return -1;
            for (size_t i = 0; i < m; i++) {
                uint32_t site, v = le16(tail + 2 * word++);
                if (v >= SENSOR_W * BLOCK_ROWS) return -1;
                uint32_t x = v % SENSOR_W, y = base_y + v / SENSOR_W;
                /* Native removeDummySpotpixelsInBlock excludes 16 and 20 on all four
                 * rows. Only the OEM short-exposure tier is admitted for video. */
                if (tier || x == 16 || x == 20 || x2v_dpc_from_sensor(x, y, &site)) continue;
                if (n == capacity) return -1;
                sites[n++] = site;
            }
        }
        for (; word < TAIL / 2; word++) if (le16(tail + 2 * word)) return -1;
    }
    qsort(sites, n, sizeof(sites[0]), by_site);
    size_t unique = 0;
    for (size_t i = 0; i < n; i++) if (!i || sites[i] != sites[i - 1]) sites[unique++] = sites[i];
    *count = unique;
    return 0;
}

static uint16_t greater(uint16_t a, uint16_t b) { return a > b ? a : b; }
static unsigned distance(uint16_t a, uint16_t b) { return a > b ? a - b : b - a; }

int x2v_dpc_plan(const uint16_t *raster, size_t stride, size_t samples,
                 const uint32_t *sites, size_t count, struct x2v_dpc_patch *scratch) {
    if (!raster || stride < X2V_DPC_W || samples / stride < X2V_DPC_H ||
        count > X2V_DPC_MAX_SITES || (count && (!sites || !scratch))) return -1;
    for (size_t i = 0; i < count; i++) {
        uint32_t x = sites[i] % X2V_DPC_W, y = sites[i] / X2V_DPC_W;
        if (x < 2 || y < 2 || x >= X2V_DPC_W - 2 || y >= X2V_DPC_H - 2 ||
            (i && sites[i] <= sites[i-1])) return -1;
        const uint16_t *p = raster + stride * y + x;
        uint16_t l = p[-2], r = p[2], t = p[-(ptrdiff_t)(2 * stride)], b = p[2 * stride];
        uint16_t high = greater(greater(l, r), greater(t, b));
        /* Stop early for normal sites. Only touch mapped positive isolated
         * spikes; a contrast edge or bright texture touching even one same-CFA
         * neighbour fails this gate. Diagonals reject wider structures. */
        scratch[i].armed = 0;
        if ((unsigned)*p < (unsigned)high + X2V_DPC_EXCESS) continue;
        for (int dy = -2; dy <= 2; dy += 4) {
            const uint16_t *q = raster + stride * (size_t)((int)y + dy) + x;
            high = greater(high, greater(q[-2], q[2]));
        }
        if ((unsigned)*p < (unsigned)high + X2V_DPC_EXCESS) continue;
        unsigned dx = distance(l, r), dy = distance(t, b);
        scratch[i].value = (uint16_t)(dx < dy ? ((unsigned)l + r + 1) / 2 :
                                     dy < dx ? ((unsigned)t + b + 1) / 2 :
                                     ((unsigned)l + r + t + b + 2) / 4);
        scratch[i].armed = 1;
    }
    return 0;
}

int x2v_dpc_repair(uint16_t *raster, size_t stride, size_t samples,
                  const uint32_t *sites, size_t count, struct x2v_dpc_patch *scratch,
                  size_t *changed) {
    if (!changed) return -1;
    *changed = 0;
    if (x2v_dpc_plan(raster, stride, samples, sites, count, scratch)) return -1;
    for (size_t i = 0; i < count; i++) if (scratch[i].armed) {
        raster[stride * (sites[i] / X2V_DPC_W) + sites[i] % X2V_DPC_W] = scratch[i].value;
        ++*changed;
    }
    return 0;
}
