#pragma once
#include "wire.h"

// Same-ABI Linux workers, one IPv4 address per rank, identical collective order.
#include <arpa/inet.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <stdexcept>
#include <string>
#include <system_error>
#include <thread>
#include <vector>

struct TPNet {
    double seconds = 0;
    double reduction_seconds = 0;
    uint64_t payload = 0;
    int format = 0;
    WireCodec codec;

    TPNet(int rank, const std::vector<std::string>& ips, int port)
        : me(rank), width(int(ips.size())) {
        if ((width != 1 && width != 2 && width != 4 && width != 8) ||
            me < 0 || me >= width)
            throw std::invalid_argument("invalid TP rank or width");
        if (width == 1) return;
        if (port < 1 || port > 65535) throw std::invalid_argument("invalid TP port");
        for (int i = 0; i < width; ++i) {
            auto& a = addr[i];
            a.sin_family = AF_INET;
            a.sin_port = htons(port);
            if (inet_pton(AF_INET, ips[i].c_str(), &a.sin_addr) != 1 ||
                a.sin_addr.s_addr == INADDR_ANY)
                throw std::invalid_argument("invalid TP IPv4 address");
            for (int j = 0; j < i; ++j)
                if (a.sin_addr.s_addr == addr[j].sin_addr.s_addr)
                    throw std::invalid_argument("duplicate TP IPv4 address");
        }
    }

    TPNet(const TPNet&) = delete;
    TPNet& operator=(const TPNet&) = delete;

    void sum(float *values, size_t elements) {
        if (width == 1) return;
        const auto start = Clock::now();
        if (!format || format==WireCodec::SCATTER) scratch.resize(elements);
        setup();
        if (format==WireCodec::SCATTER) {
            WireCodec::scatter(me,width,values,elements,scratch.data(),
                [&](int peerRank,const void *src,void *dst,size_t bytes){
                    exchange(peerRank,src,dst,bytes);
                });
        } else if (format==WireCodec::Q4 || format==WireCodec::Q4_FUSED ||
                   format==WireCodec::Q8 || format==WireCodec::Q8_FUSED ||
                   format==WireCodec::Q4_NEON || format==WireCodec::Q8_NEON) {
            codec.butterfly(format,values,elements,width,
                [&](int bit,const void *src,void *dst,size_t bytes){
                    exchange(me^bit,src,dst,bytes);
                });
        } else for (int bit = 1; bit < width; bit <<= 1) {
            if (format) {
                codec.exchange(format,values,elements,[&](const void *src,void *dst,size_t bytes){
                    exchange(me ^ bit,src,dst,bytes);
                });
            } else {
                exchange(me ^ bit, values, scratch.data(), elements * sizeof(float));
                for (size_t i = 0; i < elements; ++i) values[i] += scratch[i];
            }
        }
        reduction_seconds+=std::chrono::duration<double>(Clock::now()-start).count();
    }

    void best(int &id, float &score) {
        if (width == 1) return;
        setup();
        struct Candidate { int id; float score; };
        Candidate mine{id, score}, other{};
        for (int bit = 1; bit < width; bit <<= 1) {
            exchange(me ^ bit, &mine, &other, sizeof mine);
            const bool a = std::isnan(other.score), b = std::isnan(mine.score);
            if (a != b ? b : (other.score > mine.score ||
                              ((a || other.score == mine.score) && other.id < mine.id)))
                mine = other;
        }
        id = mine.id;
        score = mine.score;
    }

private:
    using Clock = std::chrono::steady_clock;
    struct Socket {
        int fd = -1;
        ~Socket() { if (fd >= 0) ::close(fd); }
        void open() {
            fd = checked(::socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0));
        }
        void enable(int level, int opt) {
            int on = 1;
            checked(::setsockopt(fd, level, opt, &on, sizeof on));
        }
    };
    int me, width;
    sockaddr_in addr[8]{};
    Socket peer[8];
    bool ready = false;
    std::vector<float> scratch;

    static int checked(int rc) {
        if (rc < 0) throw std::system_error(errno, std::generic_category(), "TP socket");
        return rc;
    }
    static int remaining(Clock::time_point end) {
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(end - Clock::now());
        if (ms.count() <= 0) throw std::runtime_error("TP network timeout");
        return int(ms.count());
    }
    static void waitFor(int fd, short events, Clock::time_point end) {
        pollfd p{fd, events, 0};
        for (;;) {
            const int rc = ::poll(&p, 1, remaining(end));
            if (rc > 0) return;
            if (rc < 0 && errno != EINTR) checked(rc);
        }
    }
    void dial(int rank, Clock::time_point end) {
        auto local = addr[me];
        local.sin_port = 0;
        for (;;) {
            remaining(end);
            Socket s;
            s.open();
            checked(::bind(s.fd, (sockaddr*)&local, sizeof local));
            int err = 0;
            if (::connect(s.fd, (sockaddr*)&addr[rank], sizeof local) < 0) {
                err = errno;
                if (err == EINPROGRESS || err == EINTR) {
                    waitFor(s.fd, POLLOUT, end);
                    socklen_t len = sizeof err;
                    checked(::getsockopt(s.fd, SOL_SOCKET, SO_ERROR, &err, &len));
                }
            }
            if (!err) {
                peer[rank].fd = s.fd;
                s.fd = -1;
                return;
            }
            if (err != ECONNREFUSED)
                throw std::system_error(err, std::generic_category(), "TP connect");
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }
    }
    void setup() {
        if (ready) return;
        const auto start = Clock::now(), end = start + std::chrono::seconds(60);
        Socket listener;
        listener.open();
        listener.enable(SOL_SOCKET, SO_REUSEADDR);
        checked(::bind(listener.fd, (sockaddr*)&addr[me], sizeof(sockaddr_in)));
        checked(::listen(listener.fd, width));
        int incoming = 0;
        for (int bit = 1; bit < width; bit <<= 1) {
            const int rank = me ^ bit;
            if (rank < me) dial(rank, end);
            else ++incoming;
        }
        while (incoming) {
            waitFor(listener.fd, POLLIN, end);
            sockaddr_in src{};
            socklen_t len = sizeof src;
            Socket s;
            s.fd = ::accept4(listener.fd, (sockaddr*)&src, &len, SOCK_NONBLOCK | SOCK_CLOEXEC);
            if (s.fd < 0 && (errno == EINTR || errno == EAGAIN)) continue;
            checked(s.fd);
            for (int bit = 1; bit < width; bit <<= 1) {
                const int rank = me ^ bit;
                if (rank > me && peer[rank].fd < 0 &&
                    src.sin_addr.s_addr == addr[rank].sin_addr.s_addr) {
                    peer[rank].fd = s.fd;
                    s.fd = -1;
                    --incoming;
                    break;
                }
            }
        }
        for (int bit = 1; bit < width; bit <<= 1)
            peer[me ^ bit].enable(IPPROTO_TCP, TCP_NODELAY);
        ready = true;
        seconds += std::chrono::duration<double>(Clock::now() - start).count();
    }

    static size_t progress(ssize_t n) {
        if (n == 0) throw std::runtime_error("TP peer disconnected");
        if (n < 0) {
            if (errno == EAGAIN || errno == EINTR) return 0;
            checked(-1);
        }
        return size_t(n);
    }
    void exchange(int rank, const void *out, void *in, size_t bytes) {
        const auto start = Clock::now(), end = start + std::chrono::seconds(60);
        const int fd = peer[rank].fd;
        payload+=bytes;
        size_t sent = 0, got = 0;
        // Drain both directions even when a vector exceeds the TCP buffers.
        while (sent < bytes || got < bytes) {
            remaining(end);
            const auto before = sent + got;
            if (sent < bytes)
                sent += progress(::send(fd, (const char*)out + sent, bytes - sent, MSG_NOSIGNAL));
            if (got < bytes)
                got += progress(::recv(fd, (char*)in + got, bytes - got, 0));
            if (sent + got == before)
                waitFor(fd, (sent < bytes ? POLLOUT : 0) | (got < bytes ? POLLIN : 0), end);
        }
        seconds += std::chrono::duration<double>(Clock::now() - start).count();
    }
};
