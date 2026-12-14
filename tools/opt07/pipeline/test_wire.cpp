// Run on the ARM controller. Simulate both directions before comparing bytes.
#include "tpnet.h"
#include <cassert>
#include <cstring>
#include <limits>
#include <cstdio>

static void check_network(int width) {
    const size_t n=4096*32;
    std::vector<std::string> ips;
    std::vector<std::thread> workers;
    std::vector<std::vector<float>> results(width,std::vector<float>(n));
    for(int r=0;r<width;r++)ips.push_back("127.0.0."+std::to_string(1+r));
    int port=30000+getpid()%12000+width;
    for(int r=0;r<width;r++)workers.emplace_back([&,r](){
        TPNet mesh(r,ips,port);
        std::vector<float> x(n);
        for(size_t i=0;i<n;i++)x[i]=float(std::sin((r+1)*i*.123)*(1+r));
        results[r]=x;
        mesh.sum(results[r].data(),n);
        auto exact=x;
        mesh.format=WireCodec::SCATTER;
        auto before=mesh.payload;
        mesh.sum(exact.data(),n);
        assert(mesh.payload-before==2*n*sizeof(float)*(width-1)/width);
        assert(!std::memcmp(exact.data(),results[r].data(),n*sizeof(float)));
        int id=10-r;
        float score=1;
        mesh.best(id,score);
        assert(id==11-width);
    });
    for(auto &t:workers)t.join();
    for(int r=1;r<width;r++)assert(results[0]==results[r]);
}
int main(){
    check_network(2);
    check_network(4);
    puts("FP32 scatter and butterfly agree exactly for two and four TCP peers");
    for(int fmt:{WireCodec::FP16,WireCodec::Q8}) {
        for(size_t n:{64u,2560u,4096u,5120u,131072u}){
            std::vector<float> a(n),b(n);
            for(size_t i=64;i<n;i++){
                a[i]=float(std::sin(i)*20);
                b[i]=float(std::cos(i)*10);
            }
            auto x=a,y=b;
            WireCodec left,right;
            size_t total=0;
            left.exchange(fmt,x.data(),n,[&](const void *out,void *in,size_t size){
                total=size;
                right.exchange(fmt,y.data(),n,[&](const void *r,void *l,size_t bytes){
                    assert(size==bytes);
                    std::memcpy(in,r,size);
                    std::memcpy(l,out,size);
                });
            });
            assert(total==(fmt==WireCodec::FP16?n*2:n/64*68));
            assert(!std::memcmp(x.data(),y.data(),n*4));
            for(size_t i=0;i<n;i++){
                assert(std::fabs(x[i]-(a[i]+b[i]))<(fmt==WireCodec::FP16?.02f:.12f));
                if(i<64)assert(x[i]==0);
            }
        }
        WireCodec c;
        float data[64]={};
        auto reject=[&](size_t size){
            try {
                c.exchange(fmt,data,size,[](const void*,void*,size_t){assert(false);});
            } catch(const std::logic_error&){return;}
              catch(const std::range_error&){return;}
            assert(false);
        };
        if(fmt==WireCodec::Q8)reject(63);
        else {data[0]=66000;reject(64);}
        data[0]=std::numeric_limits<float>::quiet_NaN();
        reject(64);
    }
    puts("FP16 and Q8: size, symmetry, error, zero blocks and invalid inputs passed");
}
