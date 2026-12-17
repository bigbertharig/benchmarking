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

// Mirror the December 13 hostkv control. Host attention changes execution
// as well as storage, so timing belongs to this complete configuration.
static chat_state host_chat(llama_model * model) {
    auto params = llama_context_default_params();
    params.n_ctx = 4096;
    params.n_batch = 64;
    params.n_ubatch = 8;
    params.n_seq_max = 1;
    params.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
    params.offload_kqv = false;
    chat_state result;
    result.ctx = llama_init_from_model(model, params);
    if (result.ctx) result.sampler = llama_sampler_init_greedy();
    return result;
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 4) return 2;
    const bool replay = argc >= 3 && std::string(argv[2]) == "--replay";
    if (argc >= 3 && !replay) return 2;
    llama_backend_init();
    llama_log_set(receipt_log, nullptr);
    auto hot = ggml_backend_dev_by_name("CUDA0");
    auto peer = ggml_backend_dev_by_name("CUDA1");
    const bool host = std::getenv("COMPARE_HOST") != nullptr;
    if (!hot || (!host && !peer)) return 3;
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
    auto prompt = tokenize(vocab, argc == 4 ? argv[3] : "The first eight numbers of the Fibonacci sequence are");
    if (const char *value = std::getenv("PROMPT_DEPTH")) {
        int depth = std::atoi(value);
        if (depth < (int)prompt.size() || depth > 4000) return 10;
        const auto pad = tokenize(vocab, " filler");
        if (pad.empty()) return 11;
        prompt.insert(prompt.begin(), depth - prompt.size(), pad.back());
    }
    for (int i : {0,1,1,0,0,1}) {
        auto dev = i ? peer : hot;
        start = Clock::now();
        const bool cpu = i && host;
        auto child = cpu ? host_chat(model) : create_chat(model, dev, 4096);
        if (!child.ctx || llama_get_kv_device(child.ctx) != (cpu ? nullptr : dev)) return 6;
        auto attach = elapsed(start);
        start = Clock::now();
        for (size_t off = 0; off < prompt.size(); off += 64) {
            auto end = std::min(prompt.size(), off+64);
            if (!feed(child, std::vector<llama_token>(prompt.begin()+off, prompt.begin()+end))) return 7;
        }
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
               cpu ? "host" : ggml_backend_dev_name(dev),prompt.size(),attach,prefill,decode,detach,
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
