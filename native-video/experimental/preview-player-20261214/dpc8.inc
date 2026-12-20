/* Decoder planes are read-only. Rerender the affected group with the same
 * renderer and the same vector/scalar boundary as a full repaired plane. */
static unsigned repair_preview8(const struct prr_view *v,const struct prr_dec *d,
                                  uint8_t *rgb,struct display_map *m)
{
    if (!m->count || v->scale!=8 || !rgb || d->sync_rc ||
        d->width!=X2V_DPC_W || d->height!=X2V_DPC_H ||
        v->out_w!=X2V_DPC_W/8 || v->out_h!=X2V_DPC_H/8 ||
        d->stride<X2V_DPC_W*2 || d->stride%2) return 0;
    size_t sp=(size_t)d->stride/2;
    if (x2v_dpc_plan(d->fva,sp,d->frame_bytes/2,m->sites,m->count,m->plan)) return 0;
    struct prr_view view=*v;
    view.out_h=1;
    unsigned n=0;
    for(size_t i=0;i<m->count;i++) {
        if(!m->plan[i].armed) continue;
        const unsigned x=(m->sites[i]%X2V_DPC_W)&~31u;
        const unsigned y=(m->sites[i]/X2V_DPC_W)&~7u;
        const unsigned w=X2V_DPC_W-x<32?X2V_DPC_W-x:32;
        uint16_t tile[8*32];
        for(unsigned a=0;a<8;a++)
            memcpy(tile+32*a,d->fva+sp*(y+a)+x,w*sizeof *tile);
        for(size_t j=i;j<m->count && m->sites[j]<(y+8)*X2V_DPC_W;j++) {
            if(!m->plan[j].armed)continue;
            const unsigned px=m->sites[j]%X2V_DPC_W;
            if(px<x || px>=x+w)continue;
            tile[32*(m->sites[j]/X2V_DPC_W-y)+px-x]=m->plan[j].value;
            m->plan[j].armed=0;
            ++n;
        }
        view.out_w=(int)(w/8);
        prr_view_rows(&view,tile,32*(int)sizeof *tile,rgb+3*((y/8)*v->out_w+x/8),0,1);
    }
    return n;
}
