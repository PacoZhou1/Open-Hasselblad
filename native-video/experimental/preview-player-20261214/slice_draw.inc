/* A shared cursor is scoped to exactly one decoded frame. Workers do not
 * access the next decoder frame until the owner has joined every draw slot.
 * No extra decoder surfaces. A failed worker launch simply runs on caller. */
struct render_job {
    const struct prr_view *v;
    const uint16_t *bayer;
    int stride;
    uint8_t *rgb;
    _Atomic int next_row;
};
static void *render_job_fn(void *arg)
{
    struct render_job *j=arg;
    const int h=j->v->out_h;
    const int step=j->v->scale==8?8:16;
    for (;;) {
        int first=atomic_fetch_add_explicit(&j->next_row,step,memory_order_relaxed);
        if (first>=h) break;
        int end=h-first<step?h:first+step;
        prr_view_rows(j->v,j->bayer,j->stride,j->rgb,first,end);
    }
    return NULL;
}
static void render(struct player *p)
{
    struct render_job j={.v=&p->view,.bayer=p->dec.fva,.stride=p->dec.stride,.rgb=p->rgb};
    int n=p->threads<1?1:p->threads>8?8:p->threads;
    if(n==1) {
        prr_view_rows(j.v,j.bayer,j.stride,j.rgb,0,j.v->out_h);
        return;
    }
    atomic_init(&j.next_row,0);
    for(int i=1;i<n;i++)x2v_worker_run(&p->draw[i-1],render_job_fn,&j);
    render_job_fn(&j);
    for(int i=1;i<n;i++)x2v_worker_wait(&p->draw[i-1]);
}
