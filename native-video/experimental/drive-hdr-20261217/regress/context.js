// The original replay fixture exercises menu, MF, stale tokens, etc. Add the
// actual PUT -> GET code with a transport whose callback ordering we control.
function ioCase(kind) {
    const {gui,receive} = fixture();
    const sent=[], later=[];
    gui.pollNativeShutter = clean;
    gui.Qt.callLater = cb => later.push(cb);
    gui.XMLHttpRequest = class {
        open(method,url) { this.method=method; }
        send(body) { this.body=body; sent.push(this); }
        abort() { this.aborted=true; }
        done(text,status=0) {
            this.readyState=4;
            this.responseText=text;
            this.status=status;
            this.onreadystatechange();
        }
    };
    gui.afContextRetryAt=gui.afContextStartedAt=0;
    gui.votRecoveryHold=false;
    vm.runInContext(fragments.pump,gui);
    gui.writeAfContext();
    assert.equal(sent[0].method,'PUT');
    assert.equal(sent[0].body,'viewfinder');
    sent[0].done('');
    assert.equal(sent[1].method,'GET');
    const late=sent[1].onreadystatechange;
    if (kind==='new_pid') receive(43);
    if (kind==='same_pid_gap') { receive(42,false);receive(42); }
    if (kind==='changed_intent') gui.settingsOpen=true;
    if (kind==='timeout') {
        receive(42,true,2101);
        gui.writeAfContext();
        assert(sent[1].aborted);
        receive(42,true,300);
        gui.writeAfContext();
        assert.equal(sent.length,3);
        sent[1].readyState=4;sent[1].status=0;sent[1].responseText='viewfinder';
        late();
        assert.equal(gui.afContextInFlight,sent[2]);
    } else sent[1].done(kind==='wrong_body'?'navigation':'viewfinder',kind==='error'?500:0);
    const cached=gui.afContextWritten;
    while(later.length) later.shift()();
    const before=sent.length;
    if (kind==='wrong_body' || kind==='error') {
        assert.equal(cached,''); assert.equal(before,2);
        receive(42,true,270); gui.writeAfContext();
    }
    if (kind==='ok') { assert.equal(cached,'viewfinder'); assert.equal(before,2); }
    if (kind==='changed_intent') assert.equal(sent[2].body,'navigation');
    if (sent.length===3) {
        sent[2].done('',200);
        sent[3].done(sent[2].body,200);
        assert.equal(gui.afContextWritten,sent[2].body);
    }
    return {cached_on_reply:cached, writes:sent.filter(x=>x.method==='PUT').map(x=>x.body),
            final:gui.afContextWritten};
}
const io={};
for (const key of ['ok','wrong_body','error','new_pid','same_pid_gap','changed_intent','timeout'])
    io[key]=ioCase(key);
console.log(JSON.stringify(io));
