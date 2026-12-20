/* Caller owns the player's event loop. Decode jumps only to independent
 * MOV samples. Do not charge disk/decode latency to the playback clock. */
static int seek_ms(struct player *p, const char *text, const char *source) {
    if (!p->dec_open || !p->mv_open || p->count<1 || !(p->fps>0) ||
        !text[0] || !source[0] || strcmp(source,p->source) ||
        (p->phase!=PH_PLAYING && p->phase!=PH_PAUSED && p->phase!=PH_ENDED))
        return 0;
    unsigned ms=0;
    for (const char *c=text; *c; ++c) {
        if (*c<'0'||*c>'9' || ms>8640000u) return 0;
        ms=ms*10+(unsigned)(*c-'0');
    }
    if (ms>86400000u) return 0;
    double at=(double)ms*p->fps/1000.0;
    int wanted=at>=p->count-1?p->count-1:(int)at;
    const int play=p->phase==PH_PLAYING;
    p->phase=PH_PAUSED;
    if (wanted!=p->index && decode_index(p,wanted)) {
        fail(p,"跳转解码失败");
        return 0;
    }
    join_write(p);
    if(atomic_load(&p->publish_error)) { fail(p,"跳转画面写入失败");return 0; }
    p->position=wanted/p->fps;
    p->elapsed_ms=p->position*1000.0;
    p->started_ms=p->pause_ms=now_ms();
    p->next_ms=p->started_ms+1000.0/p->fps;
    p->phase=play?PH_PLAYING:PH_PAUSED;
    return 1;
}
