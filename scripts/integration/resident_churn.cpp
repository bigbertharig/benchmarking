// Build against the preserved 3376eb34e independent-context experiment.
#define main original_independent_chat_main
#include "/src/examples/independent-chat/independent-chat.cpp"
#undef main
#include <memory>
#include <algorithm>

using Clock = std::chrono::steady_clock;
static double elapsed(Clock::time_point t) {
    return std::chrono::duration<double, std::milli>(Clock::now()-t).count();
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 4) return 2;
    const bool replay = argc >= 3 && std::string(argv[2]) == "--replay";
    if (argc >= 3 && !replay) return 2;
    llama_backend_init();
    llama_log_set(receipt_log, nullptr);
    auto hot = ggml_backend_dev_by_name("CUDA0");
    auto peer = ggml_backend_dev_by_name("CUDA1");
    if (!hot || !peer) return 3;
    ggml_backend_dev_t devices[] = {hot, nullptr};
    auto mp = llama_model_default_params();
    mp.devices = devices;
    mp.n_gpu_layers = -1;
    mp.split_mode = LLAMA_SPLIT_MODE_NONE;
    mp.main_gpu = 0;
    auto start = Clock::now();
    auto model = llama_model_load_from_file(argv[1], mp);
    if (!model) return 4;
    auto vocab = llama_model_get_vocab(model);
    auto parent = create_chat(model, nullptr, 4096);
    if (!parent.ctx || !feed(parent, tokenize(vocab, "The first five primes are"))) return 5;
    llama_synchronize(parent.ctx);
    printf("{\"load_and_parent_ms\":%.3f}\n", elapsed(start));
    std::vector<llama_token> baseline;
    const auto prompt = tokenize(vocab, argc == 4 ? argv[3] : "The first eight numbers of the Fibonacci sequence are");
    for (int i : {0,1,1,0,0,1}) {
        auto dev = i ? peer : hot;
        start = Clock::now();
        auto child = create_chat(model, dev, 4096);
        if (!child.ctx || llama_get_kv_device(child.ctx) != dev) return 6;
        auto attach = elapsed(start);
        start = Clock::now();
        if (!feed(child, prompt)) return 7;
        llama_synchronize(child.ctx);
        auto prefill = elapsed(start);
        std::vector<llama_token> ids;
        start = Clock::now();
        for (int k=0;k<16;++k) {
            auto id = llama_sampler_sample(child.sampler, child.ctx, -1);
            ids.push_back(id);
            if (!feed(child, {replay && !baseline.empty() ? baseline[k] : id})) return 8;
        }
        llama_synchronize(child.ctx);
        auto decode = elapsed(start);
        if (baseline.empty()) baseline = ids;
        start = Clock::now();
        free_chat(child);
        auto detach = elapsed(start);
        start = Clock::now();
        if (!advance(parent)) return 9;
        llama_synchronize(parent.ctx);
        printf("{\"device\":\"%s\",\"prompt_tokens\":%zu,\"attach_ms\":%.3f,"
               "\"prefill_ms\":%.3f,\"decode_ms\":%.3f,\"detach_ms\":%.3f,"
               "\"parent_step_ms\":%.3f,\"parent_used\":%d,\"ids\":[",
               ggml_backend_dev_name(dev),prompt.size(),attach,prefill,decode,detach,
               elapsed(start),parent.used);
        for (size_t k=0;k<ids.size();++k) printf("%s%d", k?",":"",ids[k]);
        printf("]}\n");
        fflush(stdout);
    }
    free_chat(parent);
    llama_model_free(model);
    llama_backend_free();
    return 0;
}
