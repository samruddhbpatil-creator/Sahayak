#include <cassert>
#include <cstdio>
#define SAMPLE_RATE_HZ 50
#define BATCH_SECONDS 3
#define DEVICE_ID "band-01"
#define ANCHOR_ID "anchor-01"
#include "../../firmware/wearable/telemetry_json.h"
int main(){
 Batch b={}; b.seq=42; b.boot=0x12345678; b.ts=1796660000; b.n=BATCH_N; b.irValid=true;b.red=12000;b.ir=120000;b.bpm=75;b.rssiValid=true;b.rssi=-62;b.sos=true;
 for(unsigned i=0;i<b.n;++i){b.rows[i].t=4294967295UL-3000+i*20;for(int j=0;j<6;++j)b.rows[i].v[j]=j<3?-8.0f:-1000.0f;}
 char buf[16384-64];int n=buildJson(b,buf,sizeof buf);assert(n>0&&n<sizeof buf); puts(buf);
 b.n=0;b.ts=0;b.irValid=false;b.bpm=0;b.rssiValid=false;b.sos=false;assert(buildJson(b,buf,sizeof buf)>0);puts(buf);
 char small[10];assert(buildJson(b,small,sizeof small)==-1);b.n=BATCH_N+1;assert(buildJson(b,buf,sizeof buf)==-1);
}
