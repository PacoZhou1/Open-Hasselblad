/* Movie-level QuickTime mdta. RAW mdat bytes and sample offsets are untouched. */
static void meta_key(struct buf *b,const char *key) {
    size_t k=open_box(b,"mdta");put(b,key,strlen(key));close_box(b,k);
}
static void meta_value(struct buf *b,uint32_t index,uint32_t type,const void *data,size_t size) {
    char tag[4]={(char)(index>>24),(char)(index>>16),(char)(index>>8),(char)index};
    size_t item=open_box(b,tag),d=open_box(b,"data");
    be32(b,type);be32(b,0);put(b,data,size);close_box(b,d);close_box(b,item);
}
static void camera_meta_box(struct buf *b,const struct prr_camera_meta *m) {
    if (!m->valid || m->count<2 || m->count>X2V_WB_POINTS) return;
    const char *keys[]={"org.smpte.rdd18.camera.isosensitivity","org.smpte.rdd18.camera.whitebalance",
        "com.apple.proresraw.whitebalance.bycct.whitebalancefactors","com.apple.proapps.manufacturer",
        "com.apple.proapps.modelname","org.smpte.rdd18.camera.shutterspeed_time",
        "org.x2v.raw.nativeVideoISO","org.x2v.raw.nativeWhiteBalanceTint"};
    char iso[24],cct[24],shutter[32],video_iso[24],tint[24];
    int ni=snprintf(iso,sizeof iso,"%u",m->iso),nc=snprintf(cct,sizeof cct,"%uK",m->cct);
    int ns=snprintf(shutter,sizeof shutter,"%.9g",m->shutter);
    int nv=snprintf(video_iso,sizeof video_iso,"%u",m->video_iso);
    int nt=snprintf(tint,sizeof tint,"%d",m->tint);
    struct buf wb={0};be16(&wb,(uint16_t)m->count);be16(&wb,0); /* interpolation in Kelvin */
    for (uint32_t i=0;i<m->count;i++) {
        uint32_t r,bl;memcpy(&r,&m->wb[i].red,4);memcpy(&bl,&m->wb[i].blue,4);
        be32(&wb,m->wb[i].cct);be32(&wb,r);be32(&wb,bl);
    }
    if (wb.bad) {b->bad=1;free(wb.p);return;}
    size_t meta=open_box(b,"meta"),h=open_full(b,"hdlr",0);
    zeros(b,4);put(b,"mdta",4);zeros(b,13);close_box(b,h);
    size_t k=open_full(b,"keys",0);be32(b,sizeof keys/sizeof keys[0]);
    for (unsigned i=0;i<sizeof keys/sizeof keys[0];i++) meta_key(b,keys[i]);close_box(b,k);
    size_t list=open_box(b,"ilst");
    meta_value(b,1,1,iso,(size_t)ni);meta_value(b,2,1,cct,(size_t)nc);
    meta_value(b,3,0,wb.p,wb.n);meta_value(b,4,1,"Hasselblad",10);
    meta_value(b,5,1,"X2D II 100C",11);meta_value(b,6,1,shutter,(size_t)ns);
    /* Native diagnostic units are deliberately separate from the standardized
     * exposure index and Kelvin. They do not claim to be Resolve Tint units. */
    meta_value(b,7,1,video_iso,(size_t)nv);meta_value(b,8,1,tint,(size_t)nt);
    close_box(b,list);close_box(b,meta);free(wb.p);
}
void prr_mov_set_camera_meta(struct prr_mov *m,const struct prr_camera_meta *meta) {
    if (meta && meta->valid) m->camera_meta=*meta;
}
