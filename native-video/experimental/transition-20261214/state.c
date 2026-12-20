/* X2D II 1.3.16: read only small, typed public property groups. Never
 * activate an absent service; never infer a default on missing fields.
 * This is not used to read Odin's synthetic method-active fields. */
#include <stdint.h>
#include <string.h>
#include <stdio.h>
typedef struct Connection DBusConnection;
typedef struct Message DBusMessage;
typedef struct Pending DBusPendingCall;
/* Opaque scratch with headroom for the libdbus public message iterator.
 * The library alone constructs, reads and advances its contents. */
typedef union { uint64_t align; unsigned char bytes[192]; } DBusMessageIter;
extern DBusConnection *dbus_bus_get_private(int,void*);
extern void dbus_connection_set_exit_on_disconnect(DBusConnection*,int);
extern void dbus_connection_close(DBusConnection*);
extern void dbus_connection_unref(DBusConnection*);
extern DBusMessage *dbus_message_new_method_call(const char*,const char*,const char*,const char*);
extern void dbus_message_set_auto_start(DBusMessage*,int);
extern int dbus_message_append_args(DBusMessage*,int,...);
extern int dbus_connection_send_with_reply(DBusConnection*,DBusMessage*,DBusPendingCall**,int);
extern void dbus_connection_flush(DBusConnection*);
extern void dbus_pending_call_block(DBusPendingCall*);
extern DBusMessage *dbus_pending_call_steal_reply(DBusPendingCall*);
extern void dbus_pending_call_unref(DBusPendingCall*);
extern int dbus_message_has_signature(DBusMessage*,const char*);
extern int dbus_message_get_type(DBusMessage*);
extern void dbus_message_unref(DBusMessage*);
extern int dbus_message_iter_init(DBusMessage*,DBusMessageIter*);
extern void dbus_message_iter_recurse(DBusMessageIter*,DBusMessageIter*);
extern int dbus_message_iter_get_arg_type(DBusMessageIter*);
extern void dbus_message_iter_get_basic(DBusMessageIter*,void*);
struct field { const char *bus,*object,*name; int type; };
#define CAM(n,t) {"com.hasselblad.camera","/camera",#n,t}
#define SYS(n,t) {"com.hasselblad.system","/system",#n,t}
#define ERR(n,t) {"com.hasselblad.error","/error",#n,t}
#define MAX_FIELDS 8
static const struct field entry[]={ERR(active_error,'b'),SYS(debug_options,'i'),CAM(enabled_drive_modes,'i'),
    CAM(focus_mode,'i'),CAM(arbitrary_tracking,'b'),CAM(drive_mode,'i')};
static const struct field drive[]={SYS(debug_options,'i'),CAM(enabled_drive_modes,'i'),CAM(drive_mode,'i')};
static const struct field keys[]={SYS(debug_options,'i'),CAM(drive_mode,'i'),CAM(forward_input_events,'i')};
static const struct field focus[]={CAM(touch_tracking,'b'),CAM(arbitrary_tracking,'b'),CAM(focus_point,'u')};
static const struct field health[]={SYS(temperature_status,'i'),SYS(system_state,'i'),SYS(debug_options,'i')};
static const struct field live[]={CAM(stream_group,'i'),CAM(live_view_state,'i'),CAM(forward_input_events,'i'),
    CAM(exposures_processing_counter,'i'),ERR(active_error,'b')};

static int read_fields(const struct field *f,unsigned n) {
    if(n==0 || n>MAX_FIELDS)return 1;
    int ret=1;
    DBusConnection *bus=dbus_bus_get_private(1,NULL);
    if(!bus)return 2;
    dbus_connection_set_exit_on_disconnect(bus,0);
    DBusPendingCall *pending[MAX_FIELDS]={0};
    uint32_t number[MAX_FIELDS]={0};
    for(unsigned i=0;i<n;i++){
        DBusMessage *m=dbus_message_new_method_call(f[i].bus,f[i].object,
            "org.freedesktop.DBus.Properties","Get");
        if(!m)goto cleanup;
        dbus_message_set_auto_start(m,0);
        int ok=dbus_message_append_args(m,'s',&f[i].bus,'s',&f[i].name,0) &&
            dbus_connection_send_with_reply(bus,m,&pending[i],650);
        dbus_message_unref(m);
        if(!ok || !pending[i])goto cleanup;
    }
    dbus_connection_flush(bus);
    for(unsigned i=0;i<n;i++){
        dbus_pending_call_block(pending[i]);
        DBusMessage *r=dbus_pending_call_steal_reply(pending[i]);
        if(!r)goto cleanup;
        DBusMessageIter variant,value;
        int ok=dbus_message_get_type(r)==2 && dbus_message_has_signature(r,"v") &&
            dbus_message_iter_init(r,&variant);
        if(ok){
            dbus_message_iter_recurse(&variant,&value);
            ok=dbus_message_iter_get_arg_type(&value)==f[i].type;
            if(ok)dbus_message_iter_get_basic(&value,&number[i]);
        }
        dbus_message_unref(r);
        if(!ok || (f[i].type=='b' && number[i]>1) ||
            (f[i].type=='i' && number[i]>INT32_MAX))goto cleanup;
    }
    for(unsigned i=0;i<n;i++)
        printf("%u%c",number[i],i+1==n?'\n':' ');
    ret=0;
cleanup:
    for(unsigned i=0;i<n;i++)if(pending[i])dbus_pending_call_unref(pending[i]);
    dbus_connection_close(bus);
    dbus_connection_unref(bus);
    return ret;
}
#define READ_SET(NAME) if(!strcmp(argv[1],#NAME))return read_fields(NAME,sizeof(NAME)/sizeof(*NAME))
int main(int argc,char **argv,char **env) {
    (void)env;
    if(argc!=2)return 1;
    READ_SET(entry);
    READ_SET(drive);
    READ_SET(keys);
    READ_SET(focus);
    READ_SET(health);
    READ_SET(live);
    return 1;
}
