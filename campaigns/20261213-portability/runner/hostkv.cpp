// Derived from examples/independent-chat/independent-chat.cpp at 3376eb34e.
#include "llama.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <string>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <nlohmann/json.hpp>
#include <vector>

struct chat_state {
    llama_context * ctx = nullptr;
    llama_sampler * sampler = nullptr;
    int used = 0;
    llama_token pending = -1;
};

static void receipt_log(enum ggml_log_level level, const char * text, void *) {
    if (level >= GGML_LOG_LEVEL_WARN ||
            std::strstr(text, "assigned to device") ||
            std::strstr(text, "model buffer size") ||
            std::strstr(text, "KV buffer size") ||
            std::strstr(text, "RS buffer size") ||
            std::strstr(text, "compute buffer size") ||
            std::strstr(text, "explicit KV")) {
        std::fputs(text, stderr);
    }
}

static std::vector<llama_token> tokenize(const llama_vocab * vocab, const std::string & text, bool special = true) {
    const int count = -llama_tokenize(vocab, text.c_str(), text.size(), nullptr, 0, special, special);
    if (count <= 0) {
        return {};
    }
    std::vector<llama_token> tokens(count);
    if (llama_tokenize(vocab, text.c_str(), text.size(), tokens.data(), tokens.size(), special, special) != count) {
        return {};
    }
    return tokens;
}

static bool feed(chat_state & chat, std::vector<llama_token> tokens) {
    if (tokens.empty()) {
        return false;
    }
    llama_batch_ext * batch = llama_batch_ext_init(chat.ctx);
    for (size_t i = 0; i < tokens.size(); ++i) {
        const int32_t index = llama_batch_ext_add_token(batch, 0, tokens[i]);
        const llama_pos pos = chat.used + i;
        if (index < 0 || !llama_batch_ext_set_pos(batch, index, &pos)) {
            llama_batch_ext_free(batch);
            return false;
        }
    }
    llama_batch_ext_set_output_logits(batch, tokens.size() - 1, true);
    const int status = llama_process(chat.ctx, LLAMA_PROCESS_TYPE_DECODE, batch);
    llama_batch_ext_free(batch);
    if (status != 0) {
        return false;
    }
    chat.used += tokens.size();
    return true;
}

static void free_chat(chat_state & chat) {
    if (chat.sampler) {
        llama_sampler_free(chat.sampler);
    }
    if (chat.ctx) {
        llama_free(chat.ctx);
    }
    chat = {};
}

template<typename T>
static bool parse_csv(const char * value, std::vector<T> & result) {
    std::istringstream input(value);
    std::string part;
    while (std::getline(input, part, ',')) {
        std::istringstream item(part);
        T parsed;
        if (!(item >> parsed) || !item.eof()) {
            return false;
        }
        result.push_back(parsed);
    }
    return !result.empty();
}

static llama_token next_token(chat_state & state, const llama_vocab * vocab) {
    if (state.pending >= 0) return state.pending;
    const float * logits = llama_get_logits_ith(state.ctx, -1);
    const int size = llama_vocab_n_tokens(vocab);
    if (!logits || !std::all_of(logits, logits + size, [](float x) { return std::isfinite(x); })) return -1;
    const llama_token token = llama_sampler_sample(state.sampler, state.ctx, -1);
    return token >= 0 && token < size && logits[token] == *std::max_element(logits, logits + size) ? token : -1;
}

static bool position_matches(chat_state & state) {
    auto memory = llama_get_memory(state.ctx);
    return memory && llama_memory_seq_pos_max(memory, 0) == state.used - 1;
}

static llama_flash_attn_type flash_mode = LLAMA_FLASH_ATTN_TYPE_ENABLED;

static chat_state create_chat(llama_model * model, ggml_backend_dev_t kv_device, uint32_t n_ctx) {
    llama_context_params params = llama_context_default_params();
    params.n_ctx = n_ctx;
    params.n_batch = 64;
    params.n_ubatch = 8;
    params.n_seq_max = 1;
    params.flash_attn_type = flash_mode;
    const bool host = kv_device && ggml_backend_dev_type(kv_device) == GGML_BACKEND_DEVICE_TYPE_CPU;
    params.kv_device = host ? nullptr : kv_device;
    if (host) params.offload_kqv = false;

    chat_state result;
    result.ctx = llama_init_from_model(model, params);
    if (result.ctx) {
        result.sampler = llama_sampler_init_greedy();
    }
    return result;
}

int main(int argc, char ** argv) {
    if (argc != 5 && argc != 6) {
        std::fprintf(stderr, "usage: %s MODEL.gguf MODEL_GPUS CHAT_GPU CONTEXT [TENSOR_SPLIT]\n", argv[0]);
        return 2;
    }

    std::vector<int> model_gpu_ordinals;
    std::vector<float> tensor_split;
    int chat_gpu, n_ctx;
    std::istringstream gpu_arg(argv[3]), ctx_arg(argv[4]);
    if (!(gpu_arg >> chat_gpu) || !gpu_arg.eof() || !(ctx_arg >> n_ctx) || !ctx_arg.eof()) return 2;
    if (!parse_csv(argv[2], model_gpu_ordinals) || chat_gpu < 0 || n_ctx < 256 ||
            (argc == 6 && (!parse_csv(argv[5], tensor_split) || tensor_split.size() != model_gpu_ordinals.size()))) {
        return 2;
    }

    const char * flash = std::getenv("BB_FLASH_ATTN");
    if (!flash) flash = "on";
    if (std::strcmp(flash, "off") == 0) flash_mode = LLAMA_FLASH_ATTN_TYPE_DISABLED;
    else if (std::strcmp(flash, "auto") == 0) flash_mode = LLAMA_FLASH_ATTN_TYPE_AUTO;
    else if (std::strcmp(flash, "on") != 0) return 2;
    llama_backend_init();
    llama_log_set(receipt_log, nullptr);

    std::vector<ggml_backend_dev_t> devices;
    for (size_t i = 0; i < ggml_backend_dev_count(); ++i) {
        ggml_backend_dev_t dev = ggml_backend_dev_get(i);
        if (ggml_backend_dev_type(dev) == GGML_BACKEND_DEVICE_TYPE_GPU) {
            devices.push_back(dev);
        }
    }
    for (size_t i = 0; i < devices.size(); ++i) {
        std::fprintf(stderr, "INDEPENDENT_CHAT_DEVICE ordinal=%zu name=%s\n",
                i, ggml_backend_dev_name(devices[i]));
    }
    if ((size_t) chat_gpu >= devices.size()) {
        std::fprintf(stderr, "chat GPU ordinal %d is invalid; only %zu GPU devices are registered\n", chat_gpu, devices.size());
        return 3;
    }

    std::vector<ggml_backend_dev_t> model_devices;
    for (int ordinal : model_gpu_ordinals) {
        if (ordinal < 0 || (size_t) ordinal >= devices.size() || ordinal == chat_gpu) {
            std::fprintf(stderr, "model GPU ordinal %d is invalid or is also the chat device\n", ordinal);
            return 3;
        }
        model_devices.push_back(devices[ordinal]);
    }
    model_devices.push_back(nullptr);

    llama_model_params mp = llama_model_default_params();
    mp.devices = model_devices.data();
    mp.n_gpu_layers = -1;
    mp.split_mode = model_gpu_ordinals.size() == 1 ? LLAMA_SPLIT_MODE_NONE : LLAMA_SPLIT_MODE_LAYER;
    mp.main_gpu = 0;
    if (!tensor_split.empty()) {
        tensor_split.resize(llama_max_devices(), 0);
        mp.tensor_split = tensor_split.data();
    }

    llama_model * model = llama_model_load_from_file(argv[1], mp);
    if (!model) {
        return 4;
    }
    const llama_vocab * vocab = llama_model_get_vocab(model);

    using clock_type = std::chrono::steady_clock;
    using json = nlohmann::json;
    auto prompt = tokenize(vocab, std::getenv("BB_TEXT"));
    if (const char * value = std::getenv("BB_PREFILL_TOKENS")) {
        std::istringstream input(value);
        int target = 0;
        const auto pad = tokenize(vocab, "The quick brown fox jumps over the lazy dog.\n", false);
        if (!(input >> target) || !input.eof() || prompt.empty() || pad.empty() ||
                target < int(prompt.size()) || target > n_ctx) {
            std::fprintf(stderr, "BB_PREFILL_TOKENS must be an integer from %zu through %d\n",
                         prompt.size(), n_ctx);
            llama_model_free(model);
            llama_backend_free();
            return 2;
        }
        // Insert after any initial BOS and align the padding's newline to the prompt.
        const size_t count = size_t(target) - prompt.size();
        auto pos = prompt.begin() + (prompt.front() == llama_vocab_bos(vocab) ? 1 : 0);
        pos = prompt.insert(pos, count, 0);
        const size_t offset = pad.size() - count % pad.size();
        for (size_t i = 0; i < count; ++i) pos[i] = pad[(offset + i) % pad.size()];
    }
    chat_state primary, extra;
    // 3376eb34e writes model architecture and memory, omitting logits.
    // Retain exactly one greedy decision to seed decoding after restore.
    struct parked {std::vector<uint8_t> data; int used=0; llama_token next=-1;};
    std::vector<parked> bank(32);
    int slot=0;
    std::string attached;
    auto initialize = [&](chat_state & state, ggml_backend_dev_t device) {
        state = create_chat(model, device, n_ctx);
        if (!state.ctx || !state.sampler || llama_get_kv_device(state.ctx) != (device && ggml_backend_dev_type(device)==GGML_BACKEND_DEVICE_TYPE_CPU ? nullptr : device) ||
            prompt.empty()) return false;
        for (size_t start = 0; start < prompt.size(); start += 64) {
            const size_t end = std::min(start + 64, prompt.size());
            if (!feed(state, std::vector<llama_token>(prompt.begin() + start, prompt.begin() + end))) {
                return false;
            }
        }
        llama_synchronize(state.ctx);
        return true;
    };

    bool ok = true;
    std::string line;
    for (bool startup = true; ; startup = false) {
        if (!startup && !std::getline(std::cin, line)) {
            ok = false;
            break;
        }
        const auto start = clock_type::now();
        std::istringstream input(line);
        std::string event, arg, trailing, text;
        std::vector<llama_token> tokens;
        std::vector<double> gaps;
        std::vector<llama_token> foreground;
        auto & snapshot=bank[slot].data;
        auto & saved_next=bank[slot].next;
        auto & saved_used=bank[slot].used;
        double foreground_ms=0, first_bg=0;
        size_t state_bytes = 0;
        int state_used = 0;
        if (startup) {
            event = "ready";
            ok = initialize(primary, nullptr);
        } else {
            input >> event;
            input >> arg;
            ok = !(input >> trailing);
            if (event=="select") {
                int id=-1; std::istringstream value(arg);
                ok=ok && !extra.ctx && (value>>id) && value.eof() && id>=0 && id<32;
                if(ok) slot=id;
            } else if(event=="promote") {
                ok=ok && extra.ctx && attached=="DEFAULT";
                if(ok){free_chat(primary);std::swap(primary,extra);attached.clear();}
            } else if(event=="release") {
                ok=ok && primary.ctx && !extra.ctx;
                if(ok) free_chat(primary);
            } else if(event=="schedule") {
                int ratio=std::stoi(arg);
                ok=ok && primary.ctx && extra.ctx && (ratio==1 || ratio==2 || ratio==4);
                auto previous=start;
                auto one=[&](chat_state & c,std::vector<llama_token> & out){
                    auto t=next_token(c,vocab); c.pending=-1;
                    if(t<0 || !feed(c,{t}))return false;
                    llama_synchronize(c.ctx); out.push_back(t); return true;
                };
                for(int j=1;ok && j<=16;j++){
                    ok=one(primary,foreground);
                    auto now=clock_type::now();
                    gaps.push_back(std::chrono::duration<double,std::milli>(now-previous).count());
                    previous=now;
                    if(j==16)foreground_ms=std::chrono::duration<double,std::milli>(now-start).count();
                    if(ok && j%ratio==0){
                        ok=one(extra,tokens);
                        if(!first_bg)first_bg=std::chrono::duration<double,std::milli>(clock_type::now()-start).count();
                    }
                }
                while(ok && tokens.size()<16)ok=one(extra,tokens);
            } else if (event == "attach" || event == "restore") {
                ggml_backend_dev_t device = arg == "CPU" ? ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_CPU) : nullptr;
                for (size_t i = 0; i < devices.size(); ++i) {
                    if ((arg.empty() && int(i) == chat_gpu) || arg == ggml_backend_dev_name(devices[i]) ||
                        arg == std::to_string(i)) device = devices[i];
                }
                const bool normal = arg == "DEFAULT";
                ok = ok && !extra.ctx && (normal || (device &&
                     std::find(model_devices.begin(), model_devices.end(), device) == model_devices.end()));
                if (ok && event == "attach") {
                    auto base=prompt;
                    auto suffix=tokenize(vocab," Case "+std::to_string(slot+1)+". Complete the following sentence: The "+std::to_string(slot+1)+" birds",false);
                    std::copy(suffix.begin(),suffix.end(),prompt.end()-suffix.size());
                    ok = initialize(extra, device);
                    prompt=base;
                } else if (ok) {
                    state_bytes = snapshot.size();
                    state_used = saved_used;
                    ok = state_bytes > 0 && saved_next >= 0 && saved_used > 0;
                    if (ok) {
                        extra = create_chat(model, device, n_ctx);
                        ok = extra.ctx && extra.sampler && llama_get_kv_device(extra.ctx) == (device && ggml_backend_dev_type(device)==GGML_BACKEND_DEVICE_TYPE_CPU ? nullptr : device) &&
                             llama_state_set_data(extra.ctx, snapshot.data(), state_bytes) == state_bytes;
                    }
                    if (ok) {
                        llama_synchronize(extra.ctx);
                        extra.used = saved_used;
                        extra.pending = saved_next;
                        ok = position_matches(extra);
                    }
                    // Keep the immutable snapshot for paired replay.
                }
                if (ok) attached = normal ? "DEFAULT" : ggml_backend_dev_name(device);
            } else if (event == "detach" || event == "save") {
                ok = ok && arg.empty() && extra.ctx;
                if (ok && event == "save") {
                    ok = snapshot.empty() && position_matches(extra);
                    if (ok) {
                        saved_next = next_token(extra, vocab);
                        state_used = saved_used = extra.used;
                        state_bytes = llama_state_get_size(extra.ctx);
                        snapshot.resize(state_bytes);
                        ok = saved_next >= 0 && state_bytes > 0 &&
                             llama_state_get_data(extra.ctx, snapshot.data(), state_bytes) == state_bytes;
                    }
                }
                if (ok && event=="detach") {
                    free_chat(extra);
                    attached.clear();
                }
            } else if (event == "main" || event == "extra" || event == "duet") {
                chat_state & state = event == "main" ? primary : extra;
                int count = 0;
                std::istringstream number(arg);
                ok = ok && state.ctx && (number >> count) && number.eof() &&
                     count > 0 && count <= n_ctx - state.used;
                auto previous = clock_type::now();
                if (event == "duet") ok = ok && primary.ctx && count <= n_ctx - primary.used;
                for (int i = 0; ok && i < count; ++i) {
                    const llama_token token = next_token(state, vocab);
                    state.pending = -1;
                    if (token < 0) {
                        ok = false;
                        break;
                    }
                    std::vector<char> piece(128);
                    int length = llama_token_to_piece(vocab, token, piece.data(), piece.size(), 0, true);
                    if (length < 0) {
                        piece.resize(-length);
                        length = llama_token_to_piece(vocab, token, piece.data(), piece.size(), 0, true);
                    }
                    if (length < 0 || !feed(state, {token})) {
                        ok = false;
                        break;
                    }
                    text.append(piece.data(), length);
                    tokens.push_back(token);
                    if (event == "duet") {
                        auto f = next_token(primary,vocab);
                        primary.pending = -1;
                        if (f < 0 || !feed(primary,{f})) { ok=false; break; }
                        foreground.push_back(f);
                    }
                    llama_synchronize(state.ctx);
                    if (event == "duet") llama_synchronize(primary.ctx);
                    auto stamp=clock_type::now();
                    gaps.push_back(std::chrono::duration<double,std::milli>(stamp-previous).count());
                    previous=stamp;
                }
                if (ok) llama_synchronize(state.ctx);
            } else {
                ok = ok && event == "quit" && arg.empty();
            }
        }
        const double ms = std::chrono::duration<double, std::milli>(clock_type::now() - start).count();
        json result = {{"event",event}, {"ok",ok}, {"main_used",primary.used}, {"extra_used",extra.used},
                       {"state_bytes",state_bytes}, {"state_used",state_used}, {"flash_requested",flash},
                       {"device",attached}, {"tokens",tokens}, {"text",text}, {"ms",ms},{"slot",slot},{"foreground_ms",foreground_ms},{"first_bg",first_bg},{"gaps",gaps},{"foreground",foreground}};
        std::cout << result.dump(-1, ' ', true, json::error_handler_t::replace) << std::endl;
        if (!ok || event == "quit") break;
    }
    free_chat(extra);
    free_chat(primary);
    llama_model_free(model);
    llama_backend_free();
    return ok ? 0 : 6;
}

