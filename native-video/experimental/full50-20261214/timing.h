/* Single callback owner per trace slot, followed by a single submit owner.
   No file activity until all writers have drained. 0 = stage not reached. */
struct g50_clock { uint64_t t[14]; };
static struct g50_clock g50_clocks[X2V_FE_CAPACITY];
#define G50_T(g,i,v) do {if(g) (g)->t[i]=(v);}while(0)
static struct g50_clock *g50_begin(const struct x2v_fe_record *r){
    return r && r->callback_index<X2V_FE_CAPACITY ? g50_clocks+r->callback_index : NULL;
}
static void g50_save(const char* path, uint64_t count) {
    FILE *f=fopen(path,"wb");
    if(f) {
        if(count>X2V_FE_CAPACITY)count=X2V_FE_CAPACITY;
        fwrite(g50_clocks,sizeof *g50_clocks,(size_t)count,f);
        fclose(f);
    }
}
