// Synthetic two-expert SwiGLU probe. Both active, fixed router weights 3:1.
// Partition intermediate neurons, sum each rank's output vector on the controller.
#include <arm_neon.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sys/resource.h>
#include <time.h>

enum { WIDTH=1024, HIDDEN=256, EXPERTS=2 };
static float x[WIDTH], weights[EXPERTS][HIDDEN][3][WIDTH];
static double y[WIDTH];

static float value(uint32_t key) {
    key ^= key >> 16;
    key *= 0x7feb352dU;
    key ^= key >> 15;
    key *= 0x846ca68bU;
    key ^= key >> 16;
    return ((int)(key & 65535)-32768)/32768.0f;
}

static double dot(const float *w, int scalar) {
    if (scalar) {
        double total=0;
        for (int i=0; i<WIDTH; i++) total += (double)x[i]*w[i];
        return total;
    }
    float32x4_t v=vdupq_n_f32(0);
    for (int i=0; i<WIDTH; i+=4)
        v=vfmaq_f32(v, vld1q_f32(x+i), vld1q_f32(w+i));
    return vaddvq_f32(v);
}

int main(int argc, char **argv) {
    if (argc!=4) return 2;
    int rank=atoi(argv[1]), ranks=atoi(argv[2]), scalar=atoi(argv[3]);
    if ((ranks!=1 && ranks!=2) || rank<0 || rank>=ranks) return 2;
    int lo=rank*(HIDDEN/ranks), hi=lo+HIDDEN/ranks;
    for (int i=0;i<WIDTH;i++) x[i]=value(i+1);
    for (int e=0;e<EXPERTS;e++)
        for (int j=lo;j<hi;j++)
            for (int k=0;k<3;k++)
                for (int i=0;i<WIDTH;i++)
                    weights[e][j][k][i]=value((((e*HIDDEN+j)*3+k+1)*WIDTH+i))/32;
    struct timespec begin,end;
    clock_gettime(CLOCK_MONOTONIC,&begin);
    for (int e=0;e<EXPERTS;e++) {
        for (int j=lo;j<hi;j++) {
            double gate=dot(weights[e][j][0],scalar);
            double a=(e ? 0.25 : 0.75)*gate/(1+exp(-gate))*dot(weights[e][j][1],scalar);
            for (int i=0;i<WIDTH;i++) y[i]+=a*weights[e][j][2][i];
        }
    }
    clock_gettime(CLOCK_MONOTONIC,&end);
    struct rusage usage;
    getrusage(RUSAGE_SELF,&usage);
    printf("{\"compute_ms\":%.6f,\"rss_kib\":%ld,\"y\":[",
           1000.0*(end.tv_sec-begin.tv_sec)+(end.tv_nsec-begin.tv_nsec)/1e6,usage.ru_maxrss);
    for (int i=0;i<WIDTH;i++) printf("%s%.17g",i?",":"",y[i]);
    puts("]}");
    return 0;
}
