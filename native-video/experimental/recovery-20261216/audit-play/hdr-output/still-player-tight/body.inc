    pressure=9;free_pages=2048+1039;
    apply_cmd(&v,"pause");
    unsigned a=match(&v,argv[3],4);assert(probes==4);
    char middle[32];snprintf(middle,sizeof middle,"%d",(int)(1500/v.fps));
    for(int i=0;i<4;i++){
        assert(seek_ms(&v,(i%2)?middle:"0",argv[1]));
        idle_worker();
        assert(!still_offer()&&still.queued&&still.retained==a);
        unsigned images;assert(usage_pages(&images)==1039&&images==2);
    }
    assert(v.index==1&&v.repaired==2);
    ack(&v,a);
    unsigned b=match(&v,argv[3],5);assert(b==a+4);
    ack(&v,a);assert(still_offer()==b);
    apply_cmd(&v,"resume");empty_dir();ack(&v,b);
    assert(v.phase==PH_PLAYING);
    v.next_ms=now_ms()-1;tick_play(&v);
    assert(v.index==2&&!still_offer()&&v.out_w==972);
    v.next_ms=now_ms()-1;tick_play(&v);
    assert(v.phase==PH_ENDED);
    unsigned c=match(&v,argv[3],6);
    ack(&v,c);empty_dir();
    for(unsigned i=1;i<=6;i++){
        pressure=i;probes=0;
        free_pages=2048+1039-(i==6);
        assert(seek_ms(&v,"0",argv[1]));
        empty_dir();
        assert(v.phase==PH_PAUSED&&v.out_w==972&&v.index==0);
        assert(probes==(i<=4?i:1));
    }
    pressure=0;
    assert(seek_ms(&v,middle,argv[1]));
    unsigned last=match(&v,argv[3],5);
    assert(seek_ms(&v,"0",argv[1]));idle_worker();assert(still.queued);
    apply_cmd(&v,"stop");empty_dir();ack(&v,last);
    assert(!still.queued&&v.phase==PH_IDLE&&!outstanding);
    open_clip(&v,argv[1]);
    for(int i=0;i<8;i++){
        apply_cmd(&v,"pause");
        if(i&1)usleep(1000);
        assert(seek_ms(&v,middle,argv[1]));
        apply_cmd(&v,"resume");
    }
    apply_cmd(&v,"stop");empty_dir();assert(!outstanding);
    open_clip(&v,argv[1]);apply_cmd(&v,"pause");
    assert(match(&v,argv[3],4)>last);
    apply_cmd(&v,"stop");empty_dir();
    assert(!v.reading&&!v.writing&&!outstanding&&v.phase==PH_IDLE);
    free(v.ppm);munmap((void*)blob,table.file_size);prr_movr_close(&table);
    for(int i=0;i<3;i++)free(planes[i]);
    printf("PASS compressed=%d peak_pages=%u peak_PPM=%u static=latest stalled=6 recovery=ok cleanup=empty SDR=identical dual=identical\n",checked,max_pages,max_images);
    return 0;
}
