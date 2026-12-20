/* A slot has exactly one submitter (the player thread), one worker and
 * at most one task. Never hold its mutex while rendering or doing I/O. */
struct x2v_worker {
    pthread_t tid;
    pthread_mutex_t lock;
    pthread_cond_t ready,done;
    int live,busy,exit_requested;
    void *(*fn)(void *);
    void *arg;
};
static void *x2v_worker_main(void *arg) {
    struct x2v_worker *w=arg;
    pthread_mutex_lock(&w->lock);
    for(;;) {
        while(!w->busy && !w->exit_requested)pthread_cond_wait(&w->ready,&w->lock);
        if(!w->busy && w->exit_requested)break;
        void *(*fn)(void *)=w->fn;
        void *data=w->arg;
        pthread_mutex_unlock(&w->lock);
        fn(data);
        pthread_mutex_lock(&w->lock);
        w->arg=NULL; w->fn=NULL; w->busy=0;
        pthread_cond_signal(&w->done);
    }
    pthread_mutex_unlock(&w->lock);
    return NULL;
}
static int x2v_worker_open(struct x2v_worker *w) {
    if(w->live)return 1;
    w->busy=w->exit_requested=0;
    if(pthread_mutex_init(&w->lock,NULL))return 0;
    if(pthread_cond_init(&w->ready,NULL))goto lock;
    if(pthread_cond_init(&w->done,NULL))goto ready;
    if(pthread_create(&w->tid,NULL,x2v_worker_main,w))goto done;
    w->live=1;
    return 1;
done: pthread_cond_destroy(&w->done);
ready: pthread_cond_destroy(&w->ready);
lock: pthread_mutex_destroy(&w->lock);
    return 0;
}
static void x2v_worker_wait(struct x2v_worker *w) {
    if(!w->live)return;
    pthread_mutex_lock(&w->lock);
    while(w->busy)pthread_cond_wait(&w->done,&w->lock);
    pthread_mutex_unlock(&w->lock);
}
static void x2v_worker_run(struct x2v_worker *w,void *(*fn)(void *),void *data) {
    if(!x2v_worker_open(w)){fn(data);return;}
    pthread_mutex_lock(&w->lock);
    while(w->busy)pthread_cond_wait(&w->done,&w->lock);
    w->fn=fn; w->arg=data; w->busy=1;
    pthread_cond_signal(&w->ready);
    pthread_mutex_unlock(&w->lock);
}
static void x2v_worker_close(struct x2v_worker *w) {
    if(!w->live)return;
    pthread_mutex_lock(&w->lock);
    w->exit_requested=1;
    pthread_cond_signal(&w->ready);
    pthread_mutex_unlock(&w->lock);
    pthread_join(w->tid,NULL);
    pthread_cond_destroy(&w->done);
    pthread_cond_destroy(&w->ready);
    pthread_mutex_destroy(&w->lock);
    w->live=0;
}
