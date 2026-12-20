/* Only the player thread chooses a target. Writer owns the immutable PPM
 * until join_write. Do not move the join past generation++ or the swap.
 * Optional second RGB buffer, never an extra full-resolution decoder plane. */
static int next_surface(struct player *p) {
    const int w=p->view.out_w,h=p->view.out_h;
    if (!p->ppm || p->out_w!=w || p->out_h!=h) {
        join_write(p);
        free(p->spare_ppm);
        p->spare_ppm=NULL;
        p->no_spare=0;
        if (frame_buffer(p,w,h)) return -1;
    }
    if(!p->writing) return 0;
    if (!p->no_spare && !p->spare_ppm && p->ppm_len<=3u*972u*728u+HDR) {
        p->spare_ppm=malloc(p->ppm_len);
        if (!p->spare_ppm) p->no_spare=1;
    }
    if (!p->spare_ppm) {
        join_write(p);
        return 0;
    }
    size_t header=p->ppm_len-(size_t)w*h*3;
    memcpy(p->spare_ppm,p->ppm,header);
    p->rgb=p->spare_ppm+header;
    return 1;
}

static void commit_surface(struct player *p,int using_spare) {
    join_write(p);
    if(using_spare) {
        uint8_t *done=p->ppm;
        p->ppm=p->spare_ppm;
        p->spare_ppm=done;
    }
}
