#include "llama.h"
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <numeric>
#include <vector>
int main(int argc,char **argv){
 if(argc<2)return 2;
 llama_backend_init();
 auto mp=llama_model_default_params(); mp.n_gpu_layers=0;
 auto *m=llama_model_load_from_file(argv[1],mp); if(!m)return 1;
 auto *v=llama_model_get_vocab(m);
 const char *p=argc>2?argv[2]:"The capital of France is";
 llama_token tok[64]; int n=llama_tokenize(v,p,strlen(p),tok,64,false,false);
 if(n<1||n>64)return 2;
 printf("prompt [%s]",p); for(int i=0;i<n;i++)printf(" %d",tok[i]); puts(""); fflush(stdout);
 auto cp=llama_context_default_params(); cp.n_ctx=128; cp.n_threads=cp.n_threads_batch=2;
 auto *c=llama_init_from_model(m,cp); if(!c)return 3;
 std::vector<int> ids(llama_vocab_n_tokens(v)); std::iota(ids.begin(),ids.end(),0);
 for(int i=0;i<4;i++){
 if(llama_decode(c,llama_batch_get_one(tok,n)))return 4;
 auto *f=llama_get_logits_ith(c,-1);
 std::partial_sort(ids.begin(),ids.begin()+10,ids.end(),[&](int a,int b){return f[a]>f[b];});
 printf("step %d",i);for(int j=0;j<10;j++)printf(" %d:%.7f",ids[j],f[ids[j]]);
 tok[0]=ids[0];n=1;char buf[512];int k=llama_token_to_piece(v,tok[0],buf,512,0,true); if(k<0)return 5;
 printf(" [%.*s]\n",k,buf); fflush(stdout);
 }
 llama_free(c); llama_model_free(m);llama_backend_free();
}
