#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <psapi.h>
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include "search.hpp"
#pragma comment(lib, "psapi.lib")

using namespace sosd;
static_assert(sizeof(void*) == 8, "Build this benchmark for Windows x64");
using Args = std::map<std::string, std::string>;
uint64_t ticks() { LARGE_INTEGER v; QueryPerformanceCounter(&v); return v.QuadPart; }
double frequency() { LARGE_INTEGER v; QueryPerformanceFrequency(&v); return double(v.QuadPart); }
void wincheck(bool ok, const char* what) { if (!ok) throw std::runtime_error(std::string(what) + ": Win32 error " + std::to_string(GetLastError())); }
struct Mapping {
    HANDLE file = INVALID_HANDLE_VALUE, mapping = nullptr;
    const unsigned char* view = nullptr;
    const Key* data = nullptr;
    Pos n = 0;
    uint64_t bytes = 0, offset = 8;
    explicit Mapping(const std::string& path, bool raw = false) {
        try {
            std::wstring wide = std::filesystem::u8path(path).wstring();
            file = CreateFileW(wide.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
            wincheck(file != INVALID_HANDLE_VALUE, "CreateFileW");
            LARGE_INTEGER size; wincheck(GetFileSizeEx(file, &size) != 0, "GetFileSizeEx");
            bytes = size.QuadPart; offset = raw ? 0 : 8;
            uint64_t count = 0;
            if (raw) { if (bytes % 4) throw std::runtime_error("raw file size not divisible by 4"); count = bytes / 4; }
            else {
                DWORD read = 0;
                wincheck(ReadFile(file, &count, 8, &read, nullptr) != 0, "ReadFile header");
                if (read != 8 || count > UINT32_MAX || count > (UINT64_MAX - 8) / 4 || bytes != 8 + count * 4)
                    throw std::runtime_error("invalid SOSD header/count/file size");
            }
            if (count > UINT32_MAX) throw std::runtime_error("more than UINT32_MAX keys unsupported");
            n = static_cast<Pos>(count);
            if (bytes) {
                mapping = CreateFileMappingW(file, nullptr, PAGE_READONLY, 0, 0, nullptr);
                wincheck(mapping != nullptr, "CreateFileMappingW");
                view = static_cast<const unsigned char*>(MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0));
                wincheck(view != nullptr, "MapViewOfFile");
                data = reinterpret_cast<const Key*>(view + offset);
            }
        } catch (...) { close(); throw; }
    }
    void close() { if (view) UnmapViewOfFile(view); if (mapping) CloseHandle(mapping); if (file != INVALID_HANDLE_VALUE) CloseHandle(file); view = nullptr; mapping = nullptr; file = INVALID_HANDLE_VALUE; }
    ~Mapping() { close(); }
    Mapping(const Mapping&) = delete;
};

std::string arg(const Args& a, const std::string& k, std::string def = "") { auto i = a.find(k); return i == a.end() ? def : i->second; }
uint64_t num(const Args& a, const std::string& k, uint64_t def) {
    auto s = arg(a, k); if (s.empty()) return def;
    if (s.front() == '-') throw std::runtime_error("negative option: " + k);
    size_t end = 0; auto v = std::stoull(s, &end);
    if (end != s.size()) throw std::runtime_error("invalid numeric option: " + k);
    return v;
}
Config config(const Args& a) {
    Config c;
    if (arg(a, "alg", "B") != "B") throw std::runtime_error("this executable supports B only");
    c.arithmetic = arg(a, "arithmetic", "fixed"); c.index_search = arg(a, "index-search", "binary");
    auto checked = [&](const char* name, uint64_t def, uint64_t min, uint64_t max) {
        auto v = num(a, name, def);
        if (v < min || v > max) throw std::runtime_error(std::string("out-of-range option: ") + name);
        return unsigned(v);
    };
    c.linear = checked("linear", 16, 0, 64); c.attempts = checked("attempts", 4, 0, 16);
    c.stride = checked("stride", 65536, 1, UINT32_MAX);
    c.radix_bits = checked("radix-bits", 8, 1, 16);
    c.reuse = checked("reuse", 1, 0, 1) != 0; c.gallop = checked("gallop", 1, 0, 1) != 0;
    c.probe_anchor = checked("probe-anchor", 0, 0, 1) != 0;
    return c;
}
void constrain() {
    // Applies only to this worker. Never empties the OS file cache.
    wincheck(SetProcessWorkingSetSizeEx(GetCurrentProcess(), 1 << 20, SIZE_T(448) << 20,
        QUOTA_LIMITS_HARDWS_MIN_DISABLE | QUOTA_LIMITS_HARDWS_MAX_ENABLE) != 0, "hard working-set maximum");
    SIZE_T minimum, maximum; DWORD flags;
    wincheck(GetProcessWorkingSetSizeEx(GetCurrentProcess(), &minimum, &maximum, &flags) != 0, "GetProcessWorkingSetSizeEx");
    if (!(flags & QUOTA_LIMITS_HARDWS_MAX_ENABLE) || maximum > (SIZE_T(448) << 20)) throw std::runtime_error("hard working-set cap not active");
}
PROCESS_MEMORY_COUNTERS_EX memory() {
    PROCESS_MEMORY_COUNTERS_EX m{}; m.cb = sizeof(m);
    wincheck(GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&m), sizeof(m)) != 0, "GetProcessMemoryInfo");
    return m;
}
int64_t reference(const Key* a, Pos n, Key k) {
    if (!n) return -1;
    auto p = std::lower_bound(a, a + n, k);
    return p != a + n && *p == k ? int64_t(p - a) : -1;
}
struct Workload { std::vector<Key> keys; std::vector<int64_t> expected; };
// Portable explicit fields, no ABI-dependent struct packing: magic, count,
// uint32 key array, int64 expected array (all little endian).
void save_workload(const std::string& path, const Workload& w) {
    std::ofstream f(std::filesystem::u8path(path), std::ios::binary);
    const uint64_t magic = 0x31514c44574f5353ULL, n = w.keys.size();
    f.write(reinterpret_cast<const char*>(&magic), 8); f.write(reinterpret_cast<const char*>(&n), 8);
    f.write(reinterpret_cast<const char*>(w.keys.data()), static_cast<std::streamsize>(n * 4));
    f.write(reinterpret_cast<const char*>(w.expected.data()), static_cast<std::streamsize>(n * 8));
    if (!f) throw std::runtime_error("cannot write workload");
}
Workload load_workload(const std::string& path, uint64_t wanted = UINT64_MAX) {
    std::ifstream f(std::filesystem::u8path(path), std::ios::binary);
    uint64_t magic = 0, n = 0;
    f.read(reinterpret_cast<char*>(&magic), 8); f.read(reinterpret_cast<char*>(&n), 8);
    if (!f || magic != 0x31514c44574f5353ULL || n > 10000000 || std::filesystem::file_size(std::filesystem::u8path(path)) != 16 + n * 12)
        throw std::runtime_error("invalid workload file");
    uint64_t count = std::min(n, wanted);
    if (wanted != UINT64_MAX && wanted > n) throw std::runtime_error("workload shorter than requested count");
    Workload w; w.keys.resize(count); w.expected.resize(count);
    f.read(reinterpret_cast<char*>(w.keys.data()), static_cast<std::streamsize>(count * 4));
    f.seekg(static_cast<std::streamoff>(16 + n * 4));
    f.read(reinterpret_cast<char*>(w.expected.data()), static_cast<std::streamsize>(count * 8));
    if (!f) throw std::runtime_error("short workload read");
    return w;
}
void make_workload(const Args& args) {
    constrain(); Mapping m(arg(args, "data"), arg(args, "format") == "raw");
    auto count = num(args, "queries", 1000000); if (count > 10000000) throw std::runtime_error("too many queries");
    std::mt19937_64 rng(num(args, "seed", 20261120)); Workload w;
    w.keys.reserve(count + 300000);
    for (uint64_t i = 0; i < count; ++i) {
        Key key = static_cast<Key>(rng());
        if (m.n && i % 4 < 2) key = m.data[rng() % m.n];
        else if (m.n && i % 4 == 2) key = Key(uint64_t(m.data[0]) + rng() % (uint64_t(m.data[m.n - 1]) - m.data[0] + 1));
        w.keys.push_back(key);
    }
    if (num(args, "edges", 0)) {
        auto add = [&](Key k) { w.keys.push_back(k); if (k) w.keys.push_back(k - 1); if (k < UINT32_MAX) w.keys.push_back(k + 1); };
        add(0); add(UINT32_MAX);
        if (m.n) {
            add(m.data[0]); add(m.data[m.n - 1]);
            for (unsigned stride : {1024u, 4096u, 16384u, 65536u, 262144u}) {
                uint64_t blocks = (uint64_t(m.n) - 1) / stride + 1;
                for (uint64_t j = 0; j < std::min<uint64_t>(blocks, 8192); ++j) {
                    Pos p = static_cast<Pos>((j * blocks / std::min<uint64_t>(blocks, 8192)) * stride);
                    add(m.data[p]); if (p) add(m.data[p - 1]);
                }
            }
            for (unsigned i = 0; i < 1024; ++i) w.keys.push_back(m.data[m.n / 2]);
            // Locate real duplicate values without an expensive full dataset scan.
            uint64_t duplicates = 0;
            for (unsigned i = 0; i < 200000; ++i) {
                Pos p = static_cast<Pos>(rng() % m.n);
                if (p && m.data[p] == m.data[p - 1]) { add(m.data[p]); ++duplicates; }
            }
            std::cerr << "sampled_duplicate_pairs=" << duplicates << '\n';
        }
    }
    w.expected.reserve(w.keys.size()); uint64_t present = 0;
    for (Key k : w.keys) { auto v = reference(m.data, m.n, k); w.expected.push_back(v); present += v >= 0; }
    save_workload(arg(args, "out"), w);
    std::cout << "{\"queries\":" << w.keys.size() << ",\"present\":" << present << ",\"absent\":" << w.keys.size() - present << "}\n";
}

std::vector<Config> test_configs() {
    std::vector<Config> cs;
    for (unsigned stride : {1u, 2u, 7u, 1024u, 4096u, 16384u, 65536u, 262144u})
        for (const auto& index : {"binary", "interpolation", "radix", "eytzinger"})
            for (const auto& arithmetic : {"fixed", "float"}) for (bool gallop : {false, true}) {
                Config c; c.stride = stride; c.index_search = index;
                c.arithmetic = arithmetic; c.gallop = gallop; cs.push_back(c);
            }
    Config fallback; fallback.attempts = 0; fallback.linear = 0; cs.push_back(fallback);
    Config anchor; anchor.probe_anchor = true; anchor.gallop = false; cs.push_back(anchor);
    return cs;
}
void self_test() {
    constrain(); std::mt19937_64 rng(77123); uint64_t comparisons = 0, arrays = 0;
    auto cs = test_configs();
    std::vector<std::vector<Key>> cases = {{}, {0}, {UINT32_MAX}, {42,42,42}, {0,0,0,1,1,UINT32_MAX,UINT32_MAX}};
    for (unsigned n = 0; n <= 256; ++n) for (unsigned mode = 0; mode < 4; ++mode) {
        std::vector<Key> a(n);
        for (unsigned i = 0; i < n; ++i) a[i] = mode == 0 ? Key(rng() % 16) : mode == 1 ? Key(rng()) : mode == 2 ? Key(i / 33) : (i + 1 == n ? UINT32_MAX : 0);
        std::sort(a.begin(), a.end()); cases.push_back(std::move(a));
    }
    std::vector<Key> crossing(20000, 55); std::fill(crossing.begin(), crossing.begin() + 17, 0); crossing.back() = UINT32_MAX; cases.push_back(std::move(crossing));
    for (const auto& a : cases) {
        ++arrays; std::vector<Key> keys = {0,1,41,42,43,54,55,56,UINT32_MAX-1,UINT32_MAX};
        for (unsigned i = 0; i < 32; ++i) keys.push_back(static_cast<Key>(rng()));
        for (Key k : a) { keys.push_back(k); if (k) keys.push_back(k-1); if (k < UINT32_MAX) keys.push_back(k+1); }
        std::sort(keys.begin(), keys.end()); keys.erase(std::unique(keys.begin(), keys.end()), keys.end());
        for (const auto& c : cs) {
            Search s(a.data(), static_cast<Pos>(a.size()), c); s.build(); s.build();
            for (Key k : keys) {
                auto expected = reference(a.data(), static_cast<Pos>(a.size()), k), actual = s.find(k); ++comparisons;
                if (expected != actual) throw std::runtime_error("B self-test failure n=" + std::to_string(a.size()) + " key=" + std::to_string(k));
            }
        }
    }
    for (unsigned bits : {12u, 16u}) for (unsigned stride : {1u, 7u, 1024u}) {
        Config c; c.index_search = "radix"; c.radix_bits = bits; c.stride = stride;
        const auto& a = cases.back(); Search s(a.data(), static_cast<Pos>(a.size()), c); s.build();
        for (Key key : {0u, 1u, 54u, 55u, 56u, UINT32_MAX-1, UINT32_MAX}) {
            ++comparisons;
            if (s.find(key) != reference(a.data(), static_cast<Pos>(a.size()), key))
                throw std::runtime_error("large radix regression failed");
        }
    }
    std::cout << "{\"arrays\":" << arrays << ",\"comparisons\":" << comparisons << ",\"passed\":true}\n";
}

void audit(const Args& args) {
    constrain(); Mapping m(arg(args, "data"), arg(args, "format") == "raw");
    uint64_t duplicates = 0; bool sorted = true;
    for (uint64_t i = 1; i < m.n; ++i) { sorted &= m.data[i - 1] <= m.data[i]; duplicates += m.data[i - 1] == m.data[i]; }
    auto mem = memory();
    std::cout << "{\"count\":" << m.n << ",\"bytes\":" << m.bytes << ",\"sorted\":" << (sorted ? "true" : "false")
        << ",\"duplicate_adjacent_pairs\":" << duplicates << ",\"min\":" << (m.n ? m.data[0] : 0) << ",\"max\":" << (m.n ? m.data[m.n - 1] : 0)
        << ",\"peak_working_set_bytes\":" << mem.PeakWorkingSetSize << "}\n";
    if (!sorted) throw std::runtime_error("input not sorted");
}

void bench(const Args& args) {
    double freq = frequency(); uint64_t start = ticks(); constrain();
    Config c = config(args); uint64_t q = num(args, "queries", 100000);
    if (!q || q > 10000000) throw std::runtime_error("queries must be 1..10000000");
    uint64_t load_start = ticks(); Workload w = load_workload(arg(args, "workload"), q);
    Workload validation; if (!arg(args, "validation").empty()) validation = load_workload(arg(args, "validation"));
    std::vector<int64_t> results(q); std::vector<double> latency(q);
    uint64_t load_end = ticks(); Mapping m(arg(args, "data"), arg(args, "format") == "raw");
    uint64_t mapped = ticks(); Search s(m.data, m.n, c);
    s.build();
    uint64_t ready = ticks(); auto pre = memory();
    uint64_t checksum = 0xcbf29ce484222325ULL;
    uint64_t begin = ticks();
    for (uint64_t i = 0; i < q; ++i) {
        int64_t result = s.find(w.keys[i]); results[i] = result;
        checksum = (checksum ^ static_cast<uint64_t>(result)) * 0x100000001b3ULL;
    }
    uint64_t end = ticks(); auto batch_mem = memory();
    uint64_t errors = 0;
    for (uint64_t i = 0; i < q; ++i) errors += results[i] != w.expected[i];
    // Separate latency pass, explicitly not included in the ranked batch time.
    uint64_t latency_checksum = 0;
    for (uint64_t i = 0; i < q; ++i) {
        uint64_t b = ticks(); int64_t result = s.find(w.keys[i]); uint64_t e = ticks();
        latency[i] = double(e - b) * 1e9 / freq; latency_checksum += static_cast<uint64_t>(result);
    }
    for (size_t i = 0; i < validation.keys.size(); ++i) errors += s.find(validation.keys[i]) != validation.expected[i];
    auto mem = memory(); std::sort(latency.begin(), latency.end());
    double median = q % 2 ? latency[q / 2] : (latency[q / 2 - 1] + latency[q / 2]) / 2;
    double p95 = latency[static_cast<size_t>((q * 95 + 99) / 100 - 1)];
    double prep_ms = double(ready - start) * 1000 / freq, search_ms = double(end - begin) * 1000 / freq;
    bool memory_ok = mem.PeakWorkingSetSize <= (SIZE_T(512) << 20) && mem.PeakPagefileUsage <= (SIZE_T(512) << 20);
    std::cout << std::fixed << std::setprecision(6)
        << "{\"implementation_version\":\"4_B_index_experiment\",\"algorithm\":\"B\",\"index_search\":\"" << c.index_search
        << "\",\"radix_bits\":" << c.radix_bits << ",\"queries\":" << q << ",\"count\":" << m.n
        << ",\"query_load_ms\":" << double(load_end - load_start) * 1000 / freq
        << ",\"map_ms\":" << double(mapped - load_end) * 1000 / freq
        << ",\"index_ms\":" << double(ready - mapped) * 1000 / freq
        << ",\"prepare_ms\":" << prep_ms << ",\"search_ms\":" << search_ms << ",\"total_ms\":" << prep_ms + search_ms
        << ",\"mean_ns\":" << search_ms * 1e6 / q << ",\"median_latency_ns\":" << median << ",\"p95_latency_ns\":" << p95
        << ",\"index_bytes\":" << s.index_bytes() << ",\"peak_working_set_bytes\":" << mem.PeakWorkingSetSize
        << ",\"batch_peak_working_set_bytes\":" << batch_mem.PeakWorkingSetSize << ",\"private_bytes\":" << mem.PrivateUsage
        << ",\"peak_private_bytes\":" << mem.PeakPagefileUsage << ",\"batch_page_faults\":" << batch_mem.PageFaultCount - pre.PageFaultCount
        << ",\"checked\":" << q + validation.keys.size() << ",\"errors\":" << errors
        << ",\"accuracy_pct\":" << 100.0 * double(q + validation.keys.size() - errors) / double(q + validation.keys.size())
        << ",\"memory_ok\":" << (memory_ok ? "true" : "false") << ",\"checksum\":" << checksum
        << ",\"latency_checksum\":" << latency_checksum << ",\"qpc_frequency\":" << static_cast<uint64_t>(freq) << "}\n";
    if (errors) throw std::runtime_error("correctness failure: excluded from ranking");
    if (!memory_ok) throw std::runtime_error("512 MiB memory budget exceeded: excluded from ranking");
}

void search_one(const Args& args) {
    if (arg(args, "key").empty()) throw std::runtime_error("search requires --key uint32");
    uint64_t key = num(args, "key", 0);
    if (key > UINT32_MAX) throw std::runtime_error("key exceeds uint32 range");
    double freq = frequency(); auto start = ticks(); constrain();
    Mapping m(arg(args, "data"), arg(args, "format") == "raw");
    Search s(m.data, m.n, config(args)); s.build(); auto ready = ticks();
    auto result = s.find(static_cast<Key>(key)); auto done = ticks(); auto mem = memory();
    if (mem.PeakWorkingSetSize > (SIZE_T(512) << 20) || mem.PeakPagefileUsage > (SIZE_T(512) << 20))
        throw std::runtime_error("512 MiB memory budget exceeded");
    std::cout << std::fixed << std::setprecision(6)
        << "{\"algorithm\":\"B\",\"key\":" << key << ",\"index\":" << result
        << ",\"prepare_ms\":" << double(ready-start)*1000/freq
        << ",\"search_ms\":" << double(done-ready)*1000/freq
        << ",\"peak_working_set_bytes\":" << mem.PeakWorkingSetSize << "}\n";
}

std::string utf8(const wchar_t* wide) {
    int size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, wide, -1, nullptr, 0, nullptr, nullptr);
    wincheck(size > 0, "UTF-8 argument length");
    std::string result(static_cast<size_t>(size), '\0');
    wincheck(WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, wide, -1, result.data(), size, nullptr, nullptr) != 0, "UTF-8 argument conversion");
    result.pop_back(); return result;
}
int wmain(int argc, wchar_t** wide_argv) {
    try {
        std::vector<std::string> argv;
        for (int i = 0; i < argc; ++i) argv.push_back(utf8(wide_argv[i]));
        Args args;
        for (int i = 1; i < argc; i += 2) {
            if (i + 1 == argc || std::string(argv[i]).rfind("--", 0) != 0) throw std::runtime_error("expected --option value pairs");
            std::string key = std::string(argv[i]).substr(2);
            const std::set<std::string> allowed = {"command","data","format","out","queries","seed","edges","alg","key","arithmetic","index-search","linear","attempts","stride","radix-bits","reuse","gallop","probe-anchor","workload","validation"};
            if (!allowed.count(key) || args.count(key)) throw std::runtime_error("unknown or duplicate option: " + key);
            args[key] = argv[i + 1];
        }
        if (!arg(args, "format").empty() && arg(args, "format") != "sosd" && arg(args, "format") != "raw") throw std::runtime_error("invalid format");
        auto command = arg(args, "command", arg(args, "key").empty() ? "bench" : "search");
        if (command == "self-test") self_test();
        else if (command == "make-workload") make_workload(args);
        else if (command == "audit") audit(args);
        else if (command == "bench") bench(args);
        else if (command == "search") search_one(args);
        else throw std::runtime_error("unknown command");
        return 0;
    } catch (const std::exception& e) { std::cerr << "ERROR: " << e.what() << '\n'; return 1; }
}
