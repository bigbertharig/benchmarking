#pragma once

#include <algorithm>
#include <arm_neon.h>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <vector>

// Each peer rounds BOTH operands at every butterfly step, so every rank
// reconstructs the same residual stream. We never compress IDs or logits.
struct WireCodec {
    enum Format { FP32, FP16, Q8, SCATTER, Q4, Q4_FUSED, Q8_FUSED, Q4_NEON, Q8_NEON };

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
    template<int bits> struct Packed {
        float scale;
        uint8_t values[64*bits/8];
    };
    static_assert(sizeof(Packed<4>)==36 && sizeof(Packed<8>)==68);
    std::vector<Packed<4>> fours[2];
    std::vector<Packed<8>> eights[2];
    std::vector<__fp16> half[2];

    template<int bits>
    static void pack(const float *src,Packed<bits>& out) {
        constexpr int limit=(1<<(bits-1))-1;
        float peak=0;
        for (int i=0;i<64;i++) {
            if (!std::isfinite(src[i])) throw std::range_error("nonfinite wire input");
            peak=std::max(peak,std::fabs(src[i]));
        }
        out.scale=peak/limit;
        const float inv=peak>1e-34f ? limit/peak : 0;
        // Signed two's complement. The two halves share the same scale.
        if constexpr(bits==4) {
            for (int i=0;i<32;i++) {
                const unsigned lo=uint8_t(int8_t(std::round(src[i]*inv)));
                const unsigned hi=uint8_t(int8_t(std::round(src[i+32]*inv)));
                out.values[i]=uint8_t((lo&15)|(hi<<4));
            }
        } else {
            for (int i=0;i<64;i++) out.values[i]=uint8_t(int8_t(std::round(src[i]*inv)));
        }
    }

    template<int bits>
    static int unpack(const Packed<bits>& b,int i) {
        if constexpr(bits==4) {
            int u=(b.values[i%32]>>(i>=32?4:0))&15;
            return (u^8)-8;
        }
        return int(b.values[i]^128)-128;
    }

    // Do not contract either product into the sum. Both sides must round
    // identically when they see the two operands in opposite order.
    template<int bits> __attribute__((optimize("fp-contract=off")))
    static void add(const Packed<bits>& a,const Packed<bits>& b,float *dst) {
        for(int i=0;i<64;i++)
            dst[i]=a.scale*unpack(a,i)+b.scale*unpack(b,i);
    }

    // ARMv8 conversion with the same round-to-nearest, ties away from zero
    // as the scalar path. Keep byte layout identical for a fair comparison.
    static int8x16_t quant16(const float *x,float inv) {
        auto q=[&](int i) {return vmovn_s32(vcvtaq_s32_f32(vmulq_n_f32(vld1q_f32(x+i),inv)));};
        return vcombine_s8(vmovn_s16(vcombine_s16(q(0),q(4))),
                           vmovn_s16(vcombine_s16(q(8),q(12))));
    }

    template<int bits>
    static void pack_neon(const float *src,Packed<bits>& out) {
        float32x4_t peak4=vdupq_n_f32(0.f);
        for(int i=0;i<64;i+=4)peak4=vmaxq_f32(peak4,vabsq_f32(vld1q_f32(src+i)));
        float peak=vmaxvq_f32(peak4);
        if (!std::isfinite(peak)) throw std::range_error("nonfinite wire input");
        constexpr int limit=(1<<(bits-1))-1;
        out.scale=peak/limit;
        float inv=peak>1e-34f ? limit/peak : 0;
        if constexpr(bits==4) {
            for (int i=0;i<32;i+=16) {
                auto lo=vreinterpretq_u8_s8(quant16(src+i,inv));
                auto hi=vreinterpretq_u8_s8(quant16(src+i+32,inv));
                vst1q_u8(out.values+i,vsliq_n_u8(lo,hi,4));
            }
        } else {
            for (int i=0;i<64;i+=16)
                vst1q_u8(out.values+i,vreinterpretq_u8_s8(quant16(src+i,inv)));
        }
    }

    __attribute__((optimize("fp-contract=off")))
    static void add16(int8x16_t a,int8x16_t b,float left,float right,float *dst) {
        for(int i=0;i<2;i++) {
            int16x8_t x=i?vmovl_high_s8(a):vmovl_s8(vget_low_s8(a));
            int16x8_t y=i?vmovl_high_s8(b):vmovl_s8(vget_low_s8(b));
            for(int j=0;j<2;j++) {
                auto l=vcvtq_f32_s32(j?vmovl_high_s16(x):vmovl_s16(vget_low_s16(x)));
                auto r=vcvtq_f32_s32(j?vmovl_high_s16(y):vmovl_s16(vget_low_s16(y)));
                vst1q_f32(dst+8*i+4*j,vaddq_f32(vmulq_n_f32(l,left),vmulq_n_f32(r,right)));
            }
        }
    }

    template<int bits>
    static void add_neon(const Packed<bits>& a,const Packed<bits>& b,float *dst) {
        for(size_t i=0;i<sizeof(a.values);i+=16) {
            auto x=vreinterpretq_s8_u8(vld1q_u8(a.values+i));
            auto y=vreinterpretq_s8_u8(vld1q_u8(b.values+i));
            if constexpr(bits==4) {
                add16(vshrq_n_s8(vshlq_n_s8(x,4),4),vshrq_n_s8(vshlq_n_s8(y,4),4),
                      a.scale,b.scale,dst+i);
                add16(vshrq_n_s8(x,4),vshrq_n_s8(y,4),a.scale,b.scale,dst+i+32);
            } else add16(x,y,a.scale,b.scale,dst+i);
        }
    }

    template<int bits,class Transfer>
    static void reduce(std::vector<Packed<bits>> (&buffers)[2],float *x,size_t n,
                       int width,bool fused,bool vectorized,Transfer transfer) {
        if (!n || n%64) throw std::invalid_argument("partial wire block");
        for(auto &v:buffers)v.resize(n/64);
        auto &out=buffers[0], &in=buffers[1];
        for(int bit=1;bit<width;bit<<=1) {
            if (!fused || bit==1)
                for(size_t j=0;j<n/64;j++) {
                    if (vectorized) pack_neon(x+64*j,out[j]);
                    else pack(x+64*j,out[j]);
                }
            transfer(bit,out.data(),in.data(),out.size()*sizeof(Packed<bits>));
            for(size_t j=0;j<n/64;j++) {
                if (fused && bit*2<width) {
                    // Repack the partial sum while the block is hot. There is
                    // no intermediate full-vector FP32 write and read.
                    alignas(64) float block[64];
                    add(out[j],in[j],block);
                    pack(block,out[j]);
                } else if (vectorized) add_neon(out[j],in[j],x+64*j);
                else add(out[j],in[j],x+64*j);
            }
        }
    }

    template<class Transfer>
    void butterfly(int format,float *x,size_t n,int width,Transfer transfer) {
        if (format==Q4 || format==Q4_FUSED || format==Q4_NEON)
            reduce(fours,x,n,width,format==Q4_FUSED,format==Q4_NEON,transfer);
        else if (format==Q8 || format==Q8_FUSED || format==Q8_NEON)
            reduce(eights,x,n,width,format==Q8_FUSED,format==Q8_NEON,transfer);
        else throw std::invalid_argument("unsupported block codec");
    }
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
        butterfly(format,x,n,2,[&](int,const void *a,void *b,size_t count){
            transfer(a,b,count);
        });
    }
};
