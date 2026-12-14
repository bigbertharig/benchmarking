#include <llama.h>

#include <charconv>
#include <iostream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>

// Chat formatting belongs to the caller. Preserve literal control tags in both directions.
int main(int argc, char ** argv) {
    if (argc != 3 || (std::string(argv[2]) != "encode" && std::string(argv[2]) != "decode")) {
        std::cerr << "usage: tok14 MODEL encode|decode\n";
        return 2;
    }
    llama_log_set([](ggml_log_level level, const char * msg, void *) {
        if (level == GGML_LOG_LEVEL_ERROR) std::cerr << msg;
    }, nullptr);
    auto params = llama_model_default_params();
    params.vocab_only = true;
    params.n_gpu_layers = 0;
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(
        llama_model_load_from_file(argv[1], params), llama_model_free);
    if (!model) {
        std::cerr << "Cannot load vocabulary from " << argv[1] << '\n';
        return 1;
    }
    const auto * vocab = llama_model_get_vocab(model.get());
    std::vector<llama_token> ids;
    if (std::string(argv[2]) == "encode") {
        std::string text(std::istreambuf_iterator<char>(std::cin), {});
        if (text.size() > INT32_MAX) {
            std::cerr << "Input exceeds llama.cpp text size limit\n";
            return 2;
        }
        ids.resize(text.size());
        int n = llama_tokenize(vocab, text.data(), text.size(), ids.data(), ids.size(), false, true);
        if (n < 0) {
            std::cerr << "Tokenization failed\n";
            return 1;
        }
        for (int i = 0; i < n; ++i) std::cout << (i ? " " : "") << ids[i];
        std::cout << '\n';
    } else {
        for (std::string word; std::cin >> word;) {
            llama_token id;
            auto end = word.data() + word.size();
            auto result = std::from_chars(word.data(), end, id);
            if (result.ec != std::errc{} || result.ptr != end || id < 0 ||
                    id >= llama_vocab_n_tokens(vocab) || ids.size() == INT32_MAX) {
                std::cerr << "Invalid token ID or sequence too long\n";
                return 2;
            }
            ids.push_back(id);
        }
        if (ids.empty()) return std::cin.bad() ? 1 : 0;
        int n = llama_detokenize(vocab, ids.data(), ids.size(), nullptr, 0, false, true);
        if (n == INT32_MIN || n > 0) {
            std::cerr << "Invalid decoded size\n";
            return 1;
        }
        std::string text(-n, '\0');
        if (llama_detokenize(vocab, ids.data(), ids.size(), text.data(), text.size(), false, true) != -n) {
            std::cerr << "Detokenization failed\n";
            return 1;
        }
        std::cout << text;
    }
    return std::cin.bad() || !std::cout.flush() ? 1 : 0;
}
