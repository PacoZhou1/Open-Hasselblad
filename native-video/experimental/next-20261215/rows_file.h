#ifndef X2V_SIX_FILE_H
#define X2V_SIX_FILE_H
#include <stdint.h>
typedef struct {
    int fd[7];
    uint64_t offset[7];
    unsigned w,h,stride;
    int dx;
    uint8_t phase[4];
} layout;
int x2v_auto6_fd(const layout *);
#endif
