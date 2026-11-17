/* Included after original tools_raw_runtime/worker: no constructor, native SDK,
 * extra worker, new RAW traversal or IO from the recording callback. */
static struct x2v_hist_engine fused_hist_engine;
static _Atomic int fused_hist_initialized,fused_hist_active;
static _Atomic uint64_t fused_hist_published;
static const struct x2v_pre_ops fused_pre_ops={prr_pre_black,prr_pre_rows,TOOLS_FPS==30};
static int fused_hist_recording_active(void){return atomic_load(&fused_hist_active)&&atomic_load(&S.recording)&&S.mode==MODE_PRR;}
static int fused_hist_activate(void){
 if(atomic_load(&fused_hist_active))return 0;
 if(!atomic_load(&fused_hist_initialized)||atomic_load(&released)||!atomic_load(&tools_raw_total))return EAGAIN;
 const char*opt=getenv("X2V_DISABLE_FUSED_HIST");if(opt&&!strcmp(opt,"1"))return ENOTSUP;
 const char*g=getenv("X2V_OWNED_RAW_GRAPH"),*a=getenv("X2V_SOURCE_ADAPTER");
 const char*want_graph=TOOLS_FPS==30?"mode21-d30":TOOLS_FPS==25?"mode21-c25":"mode21-c24";
 const char*want_adapter=TOOLS_FPS==30?"mode21-d-30fps":TOOLS_FPS==25?"mode21-c-25fps":"mode21-c-24fps";
 if(!g||strcmp(g,want_graph)||!a||strcmp(a,want_adapter))return EPERM;
 char owner_text[64],*end=NULL;FILE*f=fopen(LIVE_DIR "/service.pid","r");if(!f)return EPERM;
 int got=fgets(owner_text,sizeof owner_text,f)!=NULL;fclose(f);if(!got)return EPERM;
 errno=0;long owner=strtol(owner_text,&end,10);if(errno||end==owner_text||owner<=0)return EPERM;
 while(*end==' '||*end=='\t'||*end=='\r'||*end=='\n')end++;
 if(*end||owner!=(long)getpid())return EPERM;
 atomic_store(&fused_hist_active,1);return 0;
}
static struct x2v_hist_packet*fused_hist_begin(void*frame,uint64_t sample_ns){
 uint64_t previous=atomic_load(&tools_stats_at);
 if(!atomic_load(&fused_hist_active)||!atomic_load(&tools_stats_enabled)||!u64(frame,0x30)||sample_ns<previous||sample_ns-previous<200000000ull||!x2v_hist_due(&fused_hist_engine,1,sample_ns))return NULL;
 struct timespec real;clock_gettime(CLOCK_REALTIME,&real);
 struct x2v_hist_meta meta={.source_us=u64(frame,0x30),.epoch_ms=(uint64_t)real.tv_sec*1000+real.tv_nsec/1000000,.frame_id=u32(frame,0xb4),.sample_monotonic_ns=sample_ns};
 return x2v_hist_try_begin(&fused_hist_engine,1,&pre.g,SENSOR_WHITE,&meta);
}
static void fused_hist_consume(void){
 if(!atomic_load(&fused_hist_active))return;
 struct tools_raw_stats stats;struct x2v_hist_meta meta;
 for(unsigned i=0;i<X2V_HIST_SLOTS;i++){
  int rc=x2v_hist_consume_one(&fused_hist_engine,&stats,&meta);if(!rc)break;if(rc<0)continue;
  pthread_mutex_lock(&tools_stats_mu);
  /* map_copy can publish an idle/DNG/H264 sample meanwhile. Never regress
   * native source timestamp or assign a fresh time to an older queued packet. */
  if(atomic_load(&fused_hist_active)&&atomic_load(&fused_hist_engine.accepting)&&meta.generation==atomic_load(&fused_hist_engine.generation)&&meta.source_us>tools_stats_ts){
   tools_stats=stats;tools_stats_ts=meta.source_us;tools_stats_epoch=meta.epoch_ms;tools_fused_meta=meta;tools_stats_seq++;
   atomic_fetch_add(&fused_hist_published,1);
   atomic_store(&tools_stats_at,meta.sample_monotonic_ns);
  }else atomic_fetch_add(&fused_hist_engine.stale,1);
  pthread_mutex_unlock(&tools_stats_mu);
 }
}
static void fused_hist_revoke(void){
 atomic_store(&fused_hist_active,0);if(atomic_load(&fused_hist_initialized)){atomic_store(&fused_hist_engine.accepting,0);atomic_fetch_add(&fused_hist_engine.generation,1);}
}
/* Called ONLY after reference_exposure_stop joined the external consumer and
 * the recording callback/pool have drained. Engine has static lifetime: never
 * free/reinit a WRITING packet. A nonzero result must not acknowledge release. */
static int fused_hist_stopped(void){
 if(!atomic_load(&fused_hist_initialized))return 0;
 int rc=x2v_hist_worker_stop(&fused_hist_engine);
 fprintf(stderr,"X2V_HIST stopped rc=%d attempts=%llu captured=%llu busy=%llu invalid=%llu stale=%llu reduced=%llu\n",rc,(unsigned long long)atomic_load(&fused_hist_engine.attempts),(unsigned long long)atomic_load(&fused_hist_engine.captured),(unsigned long long)atomic_load(&fused_hist_engine.skipped_busy),(unsigned long long)atomic_load(&fused_hist_engine.invalid),(unsigned long long)atomic_load(&fused_hist_engine.stale),(unsigned long long)atomic_load(&fused_hist_engine.reduced));
 return rc;
}

/* Same sample metadata copied alongside histogram under tools_stats_mu.
 * Counters are cumulative for this owned PID, not per-take frame/drop counts. */
static void fused_hist_write_fields(FILE*f,const struct x2v_hist_meta*m){
 fprintf(f,",\"hist_fused_active\":%s,\"hist_generation\":%u,\"hist_attempts\":%llu,\"hist_captured\":%llu,\"hist_busy_skips\":%llu,\"hist_invalid\":%llu,\"hist_stale\":%llu,\"hist_reduced\":%llu,\"hist_published\":%llu,\"hist_sample_fused\":%s,\"hist_sample_generation\":%u,\"hist_sample_frame_id\":%u,\"hist_sample_source_us\":%llu,\"hist_sample_epoch_ms\":%llu,\"hist_sample_monotonic_ns\":%llu",
 atomic_load(&fused_hist_active)?"true":"false",atomic_load(&fused_hist_engine.generation),(unsigned long long)atomic_load(&fused_hist_engine.attempts),(unsigned long long)atomic_load(&fused_hist_engine.captured),(unsigned long long)atomic_load(&fused_hist_engine.skipped_busy),(unsigned long long)atomic_load(&fused_hist_engine.invalid),(unsigned long long)atomic_load(&fused_hist_engine.stale),(unsigned long long)atomic_load(&fused_hist_engine.reduced),(unsigned long long)atomic_load(&fused_hist_published),m->generation?"true":"false",m->generation,m->frame_id,(unsigned long long)m->source_us,(unsigned long long)m->epoch_ms,(unsigned long long)m->sample_monotonic_ns);
}
