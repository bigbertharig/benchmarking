// Two-rank TCP exchange of synthetic partial activations. No model or prompt data.
#include <arpa/inet.h>
#include <errno.h>
#include <math.h>
#include <netinet/tcp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
enum { MAXN=2048*8, RUNS=100, WARM=8 };
static float local[MAXN], other[MAXN], total[MAXN];
static unsigned char tx[MAXN*4], rx[MAXN*4];
static void need(int ok) { if (!ok) { perror("pair"); exit(2); } }
static double now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return ts.tv_sec*1e6+ts.tv_nsec*0.001;
}
static void move_bytes(int fd,int send_data,int bytes) {
    for (int off=0; off<bytes;) {
        ssize_t n=send_data ? send(fd,tx+off,bytes-off,MSG_NOSIGNAL) : recv(fd,rx+off,bytes-off,0);
        if (n<0 && errno==EINTR) continue;
        need(n>0);
        off+=n;
    }
}
static float sample(int i,int rank) {
    uint32_t x=(i+rank*MAXN+1)*2654435761u;
    x^=x>>16;
    x*=0x85ebca6bu;
    return (int)(x>>8)/8388608.f-1.f;
}
static int q4(float f) { return (int)roundf(7*f)+7; }
static void encode(int n,int bits) {
    if (bits==32) memcpy(tx,local,n*4);
    else if (bits==16) for(int i=0;i<n;i++) {
        __fp16 h=local[i]; memcpy(tx+2*i,&h,2);
    } else for(int i=0;i<n;i+=2) tx[i/2]=q4(local[i])|(q4(local[i+1])<<4);
}
static void combine(int n,int bits) {
    for(int i=0;i<n;i++) {
        float f;
        if(bits==32) memcpy(&f,rx+i*4,4);
        else if(bits==16) { __fp16 h; memcpy(&h,rx+i*2,2); f=h; }
        else f=(((rx[i/2]>>(4*(i%2)))&15)-7)/7.f;
        total[i]=local[i]+f;
    }
}
int main(int argc,char **argv) {
    if(argc!=4) return 2;
    int port=atoi(argv[3]), rank=port!=0;
    struct sockaddr_in self={.sin_family=AF_INET}, peer={.sin_family=AF_INET,.sin_port=htons(port)};
    need(inet_pton(AF_INET,argv[1],&self.sin_addr)==1);
    need(inet_pton(AF_INET,argv[2],&peer.sin_addr)==1);
    int fd=socket(AF_INET,SOCK_STREAM,0);
    need(fd>=0 && bind(fd,(void*)&self,sizeof self)==0);
    if(!rank) {
        socklen_t len=sizeof self;
        need(listen(fd,1)==0 && getsockname(fd,(void*)&self,&len)==0);
        printf("%d\n",ntohs(self.sin_port)); fflush(stdout);
        struct sockaddr_in addr;
        int client=accept(fd,(void*)&addr,&len);
        need(client>=0 && addr.sin_addr.s_addr==peer.sin_addr.s_addr);
        close(fd); fd=client;
    } else need(connect(fd,(void*)&peer,sizeof peer)==0);
    int one=1;
    need(setsockopt(fd,IPPROTO_TCP,TCP_NODELAY,&one,sizeof one)==0);
    for(int i=0;i<MAXN;i++) { local[i]=sample(i,rank); other[i]=sample(i,!rank); }
    int types[]={32,16,4};
    for(int rows=1;rows<=8;rows*=8) for(int width=1024;width<=2048;width*=2)
    for(int k=0;k<3;k++) {
        int n=rows*width, bits=types[k], bytes=n*bits/8;
        double times[RUNS], codec=0, worst=0;
        for(int j=-WARM;j<RUNS;j++) {
            // Each rank keeps its own FP32 value and adds the received approximation.
            double t=now();
            encode(n,bits);
            double t1=now();
            move_bytes(fd,!rank,bytes); move_bytes(fd,rank,bytes);
            double t2=now();
            combine(n,bits);
            double t3=now();
            if(j>=0) { times[j]=t3-t; codec+=t1-t+t3-t2; }
            for(int i=0;i<n;i++) {
                float error=fabsf(total[i]-(local[i]+other[i]));
                if(!isfinite(error)) return 3;
                if(error>worst) worst=error;
            }
        }
        printf("{\"width\":%d,\"rows\":%d,\"bits\":%d,\"bytes\":%d,\"error\":%.10g,\"codec_add_us\":%.3f,\"us\":[",
               width,rows,bits,bytes,worst,codec/RUNS);
        for(int i=0;i<RUNS;i++) printf("%s%.3f",i?",":"",times[i]);
        puts("]}");
    }
    close(fd);
    return 0;
}
