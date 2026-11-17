#include <errno.h>
#include <stdint.h>
#include <string.h>
#include "preview_exposure.h"

/* Consume results published by the camera's own AE caller. Never call into
 * vendor AE from the independent preview/metadata polling thread. */
extern int x2v_ae_cached_words(uint32_t words[3]);
int x2v_preview_exposure_read(float *gain) {
    uint32_t words[3];
    unsigned char output[0xa0] = {0};
    int rc=x2v_ae_cached_words(words);
    if (rc) return rc;
    memcpy(output+0x64,&words[0],4);
    memcpy(output+0x90,&words[1],4);
    memcpy(output+0x9c,&words[2],4);
    return x2v_preview_exposure_gain(output,sizeof output,gain);
}
