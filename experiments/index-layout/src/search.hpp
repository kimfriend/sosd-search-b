#pragma once
#include <algorithm>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace sosd {
using Key = uint32_t;
using Pos = uint32_t;
struct Config {
    std::string arithmetic = "fixed", index_search = "binary";
    unsigned linear = 16, attempts = 4, stride = 65536, radix_bits = 8;
    bool reuse = true, gallop = true, probe_anchor = false;
};
template<class Get> Pos binary_lb(const Get& get, Pos lo, Pos hi, Key key) {
    while (lo < hi) {
        Pos mid = lo + (hi - lo) / 2;
        if (get(mid) < key) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

// Exponentially bracket a lower_bound around a valid probe, then binary search.
// All additions use uint64_t before clamping; duplicates always move left.
template<class Get> Pos gallop_lb(const Get& get, Pos lo, Pos hi, Pos p, Key key) {
    if (get(p) < key) {
        Pos left = p + 1;
        uint64_t step = 1;
        while (left < hi) {
            Pos q = static_cast<Pos>(std::min<uint64_t>(uint64_t(p) + step, uint64_t(hi) - 1));
            if (get(q) >= key) return binary_lb(get, left, q + 1, key);
            left = q + 1;
            if (left == hi) return hi;
            step *= 2;
        }
        return hi;
    }
    Pos right = p + 1;
    uint64_t step = 1;
    for (;;) {
        Pos q = step >= uint64_t(p) - lo ? lo : static_cast<Pos>(p - step);
        if (get(q) < key) return binary_lb(get, q + 1, right, key);
        right = q + 1;
        if (q == lo) return lo;
        step *= 2;
    }
}

struct Slope {
    uint64_t fixed = 0;
    double floating = 0;
};
inline Slope slope(Pos span, uint64_t range) {
    if (!range) return {};
    return {(uint64_t(span) << 32) / range, double(span) / double(range)};
}

// The interval invariant is: every index before lo has value < key.
// Prediction only chooses probes. Comparisons alone discard intervals.
// Bounded interpolation + logarithmic fallback gives worst-case O(log n).
template<class Get>
Pos adaptive_lb(const Get& get, Pos lo, Pos hi, Key key, const Config& c) {
    if (lo == hi) return lo;
    Key low = get(lo), high = get(hi - 1);
    if (key <= low) return lo;
    if (key > high) return hi;
    Slope reused = c.reuse ? slope(hi - lo - 1, uint64_t(high) - low) : Slope{};
    unsigned poor = 0;
    Pos previous_p = lo;
    Key previous_v = low;
    for (unsigned trial = 0; trial < c.attempts && hi - lo > c.linear; ++trial) {
        low = get(lo); high = get(hi - 1);
        if (key <= low) return lo;
        if (key > high) return hi;
        Pos anchor = c.reuse && c.probe_anchor && trial ? previous_p : lo;
        Key anchor_value = c.reuse && c.probe_anchor && trial ? previous_v : low;
        bool negative = key < anchor_value;
        uint64_t delta = negative ? uint64_t(anchor_value) - key : uint64_t(key) - anchor_value;
        uint64_t span = hi - lo - 1;
        uint64_t offset;
        if (c.arithmetic == "float") {
            double multiplier = c.reuse ? reused.floating : double(span) / double(uint64_t(high) - low);
            double guess = double(delta) * multiplier;
            // Clamp BEFORE floating-to-integer conversion; all inputs <= 2^32.
            offset = static_cast<uint64_t>(std::clamp(guess, 0.0, double(UINT32_MAX)));
        } else if (c.reuse) {
            // delta <= original range, so this product <= original span * 2^32.
            offset = (delta * reused.fixed) >> 32;
        } else {
            offset = delta * span / (uint64_t(high) - low);
        }
        int64_t guess = int64_t(anchor) + (negative ? -int64_t(offset) : int64_t(offset));
        Pos p = static_cast<Pos>(std::clamp<int64_t>(guess, lo, hi - 1));
        Key v = get(p);
        previous_p = p; previous_v = v;
        if (v == key) {
            if (p == lo || get(p - 1) < key) return p;
            return binary_lb(get, lo, p, key);
        }
        if (c.gallop) return gallop_lb(get, lo, hi, p, key);
        Pos old = hi - lo;
        if (v < key) lo = p + 1;
        else hi = p;
        if (hi - lo > old - old / 8) ++poor;
        else poor = 0;
        if (poor >= 2) break;
    }
    if (hi - lo <= c.linear) {
        while (lo < hi && get(lo) < key) ++lo;
        return lo;
    }
    return binary_lb(get, lo, hi, key);
}

struct Sample { Key key; Pos pos; };
// B only: sampled key/position array + interpolation in the bounded block.
class Search {
    const Key* data_;
    Pos count_;
    Config config_;
    Key minimum_ = 0, maximum_ = 0;
    std::vector<Sample> samples_;
    std::vector<Sample> tree_;
    std::vector<Pos> radix_;
    unsigned radix_shift_ = 0;
    bool built_ = false;
    void fill_tree(size_t node, uint64_t& ordinal) {
        if (node >= tree_.size()) return;
        fill_tree(node * 2, ordinal);
        Pos pos = static_cast<Pos>(std::min<uint64_t>(ordinal * config_.stride, uint64_t(count_) - 1));
        tree_[node] = {data_[pos], pos};
        ++ordinal;
        fill_tree(node * 2 + 1, ordinal);
    }
    void build_radix() {
        uint64_t range = uint64_t(maximum_) - minimum_;
        unsigned width = 0;
        for (uint64_t value = range; value; value >>= 1) ++width;
        radix_shift_ = width > config_.radix_bits ? width - config_.radix_bits : 0;
        radix_.assign((size_t(1) << config_.radix_bits) + 1, static_cast<Pos>(samples_.size()));
        size_t next = 0;
        for (Pos i = 0; i < samples_.size(); ++i) {
            size_t bucket = static_cast<size_t>((uint64_t(samples_[i].key) - minimum_) >> radix_shift_);
            while (next <= bucket) radix_[next++] = i;
        }
        // Remaining empty buckets already point to the end of the samples.
    }
public:
    Search(const Key* data, Pos count, Config config = {})
        : data_(data), count_(count), config_(std::move(config)) {
        if ((count && !data) || !config_.stride || config_.linear > 64 || config_.attempts > 16)
            throw std::runtime_error("invalid B search configuration");
        if (config_.arithmetic != "fixed" && config_.arithmetic != "float")
            throw std::runtime_error("invalid arithmetic");
        if (config_.index_search != "binary" && config_.index_search != "interpolation" &&
            config_.index_search != "radix" && config_.index_search != "eytzinger")
            throw std::runtime_error("invalid index search");
        if (!config_.radix_bits || config_.radix_bits > 16)
            throw std::runtime_error("radix bits must be 1..16");
        if (count) { minimum_ = data[0]; maximum_ = data[count - 1]; }
    }
    void build() {
        uint64_t capacity = count_ ? (uint64_t(count_) - 1) / config_.stride + 2 : 0;
        if (capacity > (uint64_t(128) << 20) / sizeof(Sample))
            throw std::runtime_error("sample index exceeds the 128 MiB allocation budget; increase stride");
        built_ = false;
        samples_.clear();
        tree_.clear(); radix_.clear();
        if (config_.index_search == "eytzinger") {
            uint64_t size = count_ ? (uint64_t(count_) - 1) / config_.stride + 1 +
                ((uint64_t(count_) - 1) % config_.stride != 0) : 0;
            if ((size + 1) * sizeof(Sample) > (uint64_t(128) << 20))
                throw std::runtime_error("tree index exceeds the 128 MiB allocation budget");
            tree_.resize(static_cast<size_t>(size + 1));
            uint64_t ordinal = 0;
            fill_tree(1, ordinal);
        } else {
            uint64_t extra = config_.index_search == "radix" ? ((uint64_t(1) << config_.radix_bits) + 1) * sizeof(Pos) : 0;
            if (capacity * sizeof(Sample) + extra > (uint64_t(128) << 20))
                throw std::runtime_error("combined index exceeds the 128 MiB allocation budget");
            samples_.reserve(static_cast<size_t>(capacity));
            for (uint64_t i = 0; i < count_; i += config_.stride)
                samples_.push_back({data_[i], static_cast<Pos>(i)});
            if (count_ && samples_.back().pos != count_ - 1)
                samples_.push_back({maximum_, count_ - 1});
            if (config_.index_search == "radix") build_radix();
        }
        built_ = true;
    }
    size_t index_bytes() const {
        return (samples_.capacity() + tree_.capacity()) * sizeof(Sample) + radix_.capacity() * sizeof(Pos);
    }
    int64_t find(Key key) const {
        if (!built_) throw std::runtime_error("call build() before find()");
        if (!count_ || key < minimum_ || key > maximum_) return -1;
        Pos lo = 0, hi = count_;
        if (config_.index_search == "eytzinger") {
            size_t node = 1;
            while (node < tree_.size()) {
                const Sample& value = tree_[node];
                if (value.key < key) { lo = value.pos + 1; node = node * 2 + 1; }
                else { hi = value.pos + 1; node *= 2; }
            }
        } else {
        Pos sample;
        if (config_.index_search == "interpolation")
            sample = adaptive_lb([&](Pos i) { return samples_[i].key; },
                0, static_cast<Pos>(samples_.size()), key, config_);
        else if (config_.index_search == "radix") {
            size_t b = static_cast<size_t>((uint64_t(key) - minimum_) >> radix_shift_);
            auto begin = samples_.begin() + radix_[b], end = samples_.begin() + radix_[b + 1];
            sample = static_cast<Pos>(std::lower_bound(begin, end, key,
                [](const Sample& s, Key k) { return s.key < k; }) - samples_.begin());
        } else
            sample = static_cast<Pos>(std::lower_bound(samples_.begin(), samples_.end(), key,
                [](const Sample& s, Key k) { return s.key < k; }) - samples_.begin());
        // The preceding sample is STRICTLY smaller than key. Choosing the
        // first equal sample preserves the first index of long duplicate runs.
        lo = sample ? samples_[sample - 1].pos + 1 : 0;
        hi = sample < samples_.size() ? samples_[sample].pos + 1 : count_;
        }
        Pos position = adaptive_lb([&](Pos i) { return data_[i]; }, lo, hi, key, config_);
        return position < count_ && data_[position] == key ? int64_t(position) : -1;
    }
};
} // namespace sosd
