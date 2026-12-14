#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <vector>

// Each peer rounds BOTH operands at every butterfly step, so every rank
// reconstructs the same residual stream. We never compress IDs or logits.
struct WireCodec {
    enum Format { FP32, FP16, Q8, SCATTER };

    // Keep the original XOR order for FP32 sums. Reduce disjoint halves
    // then gather the finished segments by reversing the same route.
    template<class Transfer>
    static void scatter(int me,int width,float *x,size_t n,float *scratch,Transfer transfer) {
        if (n%width) throw std::invalid_argument("uneven scatter");
        size_t count=n,offset=0;
        for (int bit=1;bit<width;bit<<=1) {
            count/=2;
            const size_t send=offset+((me&bit)?0:count);
            if (me&bit) offset+=count;
            transfer(me^bit,x+send,scratch,count*sizeof(float));
            for (size_t i=0;i<count;++i) x[offset+i]+=scratch[i];
        }
        for (int bit=width/2;bit;bit>>=1) {
            const size_t receive=(me&bit)?offset-count:offset+count;
            transfer(me^bit,x+offset,x+receive,count*sizeof(float));
            if (me&bit) offset-=count;
            count*=2;
        }
    }
    struct Block {
        float scale;
        int8_t values[64];
    };
    static_assert(sizeof(Block)==68);
    std::vector<__fp16> half[2];
    std::vector<Block> blocks[2];

    template<class Transfer> __attribute__((optimize("fp-contract=off")))
    void exchange(int format, float *x, size_t n, Transfer transfer) {
        if (format==FP16) {
            for (auto &v:half) v.resize(n);
            for (size_t i=0; i<n; ++i) {
                if (!(std::fabs(x[i])<=65504.f)) throw std::range_error("FP16 range");
                half[0][i]=x[i];
            }
            transfer(half[0].data(),half[1].data(),n*sizeof(__fp16));
            for (size_t i=0; i<n; ++i)
                x[i]=float(half[0][i])+float(half[1][i]);
            return;
        }
        if (format!=Q8 || n%64) throw std::invalid_argument("Q8 block length");
        for (auto &v:blocks) v.resize(n/64);
        for (size_t j=0; j<n/64; ++j) {
            float *src=x+64*j;
            float peak=0;
            for (int i=0; i<64; ++i) {
                if (!std::isfinite(src[i])) throw std::range_error("Q8 input");
                peak=std::max(peak,std::fabs(src[i]));
            }
            auto &b=blocks[0][j];
            b.scale=peak/127.f;
            const float inv=peak>1e-34f ? 127.f/peak : 0;
            for (int i=0; i<64; ++i)
                b.values[i]=int8_t(std::round(src[i]*inv));
        }
        transfer(blocks[0].data(),blocks[1].data(),blocks[0].size()*sizeof(Block));
        for (size_t j=0; j<n/64; ++j) {
            const auto &a=blocks[0][j], &b=blocks[1][j];
            for (int i=0; i<64; ++i) {
                // Prevent a fused multiply-add from rounding the two
                // opposite operand orders differently on ARM.
                const float left=a.scale*a.values[i];
                const float right=b.scale*b.values[i];
                x[64*j+i]=left+right;
            }
        }
    }
};
