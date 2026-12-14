// One contiguous stage of the dense Qwen2.5 or Qwen3 decoder. Binary stdio on SSH.
#include "ggml.h"
#include "tpnet.h"
#include "ggml-cpu.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

using namespace std;
using T = ggml_tensor;
static void reduce_entries(T *dst,const T *src,int ith,int,void *user) {
    if (ith) return;
    if (dst->data!=src->data) memcpy(dst->data,src->data,ggml_nbytes(src));
    static_cast<TPNet*>(user)->sum((float*)dst->data,ggml_nelements(dst));
}
static void require(bool ok) {
    if (!ok) { fprintf(stderr,"invalid stage data or graph failure\n"); exit(2); }
}
static void send(const void *p, size_t n) {
    require(fwrite(p,1,n,stdout)==n);
    fflush(stdout);
}

int main(int argc, char **argv) {
    require(argc==10 || argc>=13);
    int rank=argc==10 ? 0 : atoi(argv[10]);
    int port=argc==10 ? 0 : atoi(argv[11]);
    vector<string> ips=argc==10 ? vector<string>{"local"} : vector<string>(argv+12,argv+argc);
    TPNet mesh(rank,ips,port);
    const int width=ips.size(), KV=1024/width, kv_heads=8/width;
    const int D=atoi(argv[6]), heads=atoi(argv[7]), layers=atoi(argv[8]), VOC=atoi(argv[9]);
    const bool qwen3=layers==36 || layers==28;
    require((layers==28 && (D==1024 || D==2048) && heads==16) ||
            (layers==36 && (D==2560 || D==4096) && heads==32) ||
            (layers==48 && D==5120 && heads==40));
    require(VOC>=151000 && VOC<=153000);
    require(VOC%width==0 && heads%width==0);
    const int local_vocab=VOC/width;
    int fd=open(argv[1],O_RDONLY);
    struct stat st;
    require(fd>=0 && fstat(fd,&st)==0);
    auto *base=(char*)mmap(nullptr,st.st_size,PROT_READ,MAP_PRIVATE,fd,0);
    require(base!=MAP_FAILED);
    int cap=atoi(argv[3]), threads=atoi(argv[4]), decode=atoi(argv[5]), first, end;
    require(cap>0 && cap<=8192 && threads>=1 && threads<=4 && decode>=1 && decode<=4);
    ifstream spec(argv[2]);
    require(bool(spec>>first>>end) && first>=0 && end<=layers && end>first);
    ggml_cpu_init();
    auto meta=ggml_init({2<<20,nullptr,true});
    map<string,T*> w;
    string name;
    int type,x,y;
    size_t off,sz,used=0;
    while(spec>>name>>type>>x>>y>>off>>sz) {
        T *t=ggml_new_tensor_2d(meta,(ggml_type)type,x,y);
        require(ggml_nbytes(t)==sz && used==off && off+sz<=size_t(st.st_size));
        t->data=base+off;
        w[name]=t;
        used+=sz;
    }
    require(used==size_t(st.st_size));
    if (first==0 && end==layers && !w.count("output.weight")) {
        w["output.weight"]=w.at("token_embd.weight");
    }
    // Allocate KV lazily. A lower position rewinds the active sequence.
    size_t stride=size_t(cap)*KV*2;
    auto *history=(char*)mmap(nullptr,2*stride*(end-first),PROT_READ|PROT_WRITE,
                              MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    require(history!=MAP_FAILED);
    size_t space=64u<<20;
    void *arena=aligned_alloc(64,space);
    require(arena);
    ggml_threadpool_t pool=nullptr;
    vector<uint8_t> workspace;
    int active=0;
    int ready=12347;
    send(&ready,4);
    int hdr[3];
    while (fread(hdr,4,3,stdin)==3) {
        double before=mesh.seconds;
        const auto sent=mesh.payload;
        const double reductions=mesh.reduction_seconds;
        int pos=hdr[0], n=hdr[1], predict=hdr[2]&1;
        static constexpr int formats[]={WireCodec::FP32,WireCodec::FP16,WireCodec::Q8,
            WireCodec::FP32,WireCodec::FP16,WireCodec::Q8,WireCodec::SCATTER,
            WireCodec::Q4,WireCodec::Q4_FUSED,WireCodec::Q8_FUSED,
            WireCodec::Q4_NEON,WireCodec::Q8_NEON};
        require(hdr[2]>=0 && size_t(hdr[2]>>1)<sizeof(formats)/sizeof(formats[0]));
        mesh.format=formats[hdr[2]>>1];
        bool reuse=hdr[2]>=6;
        if (reuse && !pool) {
            auto params=ggml_threadpool_params_default(max(threads,decode));
            params.poll=0;
            pool=ggml_threadpool_new(&params);
            require(pool!=nullptr);
        }
        require(n>=1 && n<=32 && pos>=0 && pos<=active && pos+n<=cap);
        int len=pos+n;
        vector<float> h(D*n);
        vector<int> ids(n);
        if (!first) {
            require(fread(ids.data(),4,n,stdin)==size_t(n));
            for(int id:ids) require(id>=0 && id<VOC);
        } else require(fread(h.data(),4,h.size(),stdin)==h.size());
        for(int i=first;i<end;++i) {
            auto c=ggml_init({space,arena,false});
            auto g=ggml_new_graph_custom(c,256,false);
            auto reduce=[&](T *v) {
                return width==1 ? v : ggml_map_custom1_inplace(c,v,reduce_entries,1,&mesh);
            };
            auto weight=[&](string key){return w.at("blk."+to_string(i)+"."+key);};
            auto norm=[&](T *z,T *scale){return ggml_mul(c,ggml_rms_norm(c,z,1e-6f),scale);};
            auto mm=[&](string key,T *z){return ggml_mul_mat(c,weight(key+".weight"),z);};
            T *in;
            if (!i) {
                auto tokens=ggml_new_tensor_1d(c,GGML_TYPE_I32,n);
                T *mask=ggml_new_tensor_2d(c,GGML_TYPE_F32,1,n);
                for(int j=0;j<n;j++) {
                    ((int*)tokens->data)[j]=ids[j]%local_vocab;
                    ((float*)mask->data)[j]=ids[j]/local_vocab==rank ? 1.f : 0.f;
                }
                in=ggml_get_rows(c,w.at("token_embd.weight"),tokens);
                if(width>1) in=reduce(ggml_mul(c,in,mask));
            } else {
                in=ggml_new_tensor_2d(c,GGML_TYPE_F32,D,n);
                memcpy(in->data,h.data(),4*h.size());
            }
            auto z=norm(in,weight("attn_norm.weight"));
            auto positions=ggml_new_tensor_1d(c,GGML_TYPE_I32,n);
            for(int j=0;j<n;j++) ((int*)positions->data)[j]=pos+j;
            auto project=[&](string key,int heads,bool rotate){
                auto a=mm(key,z);
                if (!qwen3) a=ggml_add(c,a,weight(key+".bias"));
                auto b=ggml_reshape_3d(c,a,128,heads,n);
                if (qwen3 && rotate) b=norm(b,weight(key+"_norm.weight"));
                return rotate ? ggml_rope_ext(c,b,positions,nullptr,128,GGML_ROPE_TYPE_NEOX,
                                              32768,1e6f,1,0,1,0,0) : b;
            };
            auto q=ggml_permute(c,project("attn_q",heads/width,true),0,2,1,3);
            auto save=[&](T *a,int slot) {
                // A leaf backed by persistent external storage, only expose the live prefix.
                ggml_set_no_alloc(c,true);
                auto all=ggml_new_tensor_3d(c,GGML_TYPE_F16,128,kv_heads,len);
                ggml_set_no_alloc(c,false);
                all->data=history+stride*(2*(i-first)+slot);
                auto dest=ggml_view_3d(c,all,128,kv_heads,n,256,KV*2,pos*KV*2);
                ggml_build_forward_expand(g,ggml_cpy(c,a,dest));
                return ggml_permute(c,all,0,2,1,3);
            };
            auto k=save(project("attn_k",kv_heads,true),0);
            auto v=save(project("attn_v",kv_heads,false),1);
            T *mask=nullptr;
            if(n>1){
                mask=ggml_new_tensor_2d(c,GGML_TYPE_F16,len,n);
                for(int j=0;j<n;j++) for(int l=0;l<len;l++)
                    ((ggml_fp16_t*)mask->data)[j*len+l]=l>pos+j ? 0xfc00 : 0;
            }
            auto att=ggml_flash_attn_ext(c,q,k,v,mask,1.f/sqrtf(128),0,0);
            auto res=ggml_add(c,reduce(mm("attn_output",ggml_reshape_2d(c,att,heads*128/width,n))),in);
            auto f=norm(res,weight("ffn_norm.weight"));
            auto gate=ggml_silu(c,mm("ffn_gate",f));
            auto out=ggml_add(c,reduce(mm("ffn_down",ggml_mul(c,gate,mm("ffn_up",f)))),res);
            T *logits=nullptr;
            if(i==layers-1 && predict) {
                auto last=ggml_view_1d(c,out,D,(n-1)*D*4);
                logits=ggml_mul_mat(c,w.at("output.weight"),norm(last,w.at("output_norm.weight")));
            }
            ggml_build_forward_expand(g,logits ? logits : out);
            int workers=n==1 && predict ? decode : threads;
            if (reuse) {
                auto plan=ggml_graph_plan(g,workers,pool);
                if (workspace.size()<plan.work_size) workspace.resize(plan.work_size);
                plan.work_data=workspace.data();
                require(ggml_graph_compute(g,&plan)==GGML_STATUS_SUCCESS);
            } else {
                require(ggml_graph_compute_with_ctx(c,g,workers)==GGML_STATUS_SUCCESS);
            }
            memcpy(h.data(),out->data,4*h.size());
            if(logits) {
                require(ggml_nelements(logits)==local_vocab);
                float *scores=(float*)logits->data;
                int best=max_element(scores,scores+local_vocab)-scores;
                require(isfinite(scores[best]));
                float score=scores[best];
                best+=rank*local_vocab;
                mesh.best(best,score);
                send(&best,4);
                send(&score,4);
            }
            ggml_free(c);
        }
        if (width>1) fprintf(stderr,"collective %d %.6f\n",pos,mesh.seconds-before);
        if (width>1) fprintf(stderr,"wire %d %d %llu %.6f\n",pos,hdr[2]>>1,
                (unsigned long long)(mesh.payload-sent),mesh.reduction_seconds-reductions);
        active=len;
        if(end!=layers) send(h.data(),h.size()*4);
        else if(!predict) send(&active,4);
    }
    if (pool) ggml_threadpool_free(pool);
}
