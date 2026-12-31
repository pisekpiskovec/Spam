#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <ctype.h>
#include <time.h>

static int64_t __last_assigned = 0;
static bool __has_last_assigned_num = false;

static int8_t __to_nun8(int64_t v) {
    if (v > 127) return 127;
    if (v < -128) return -128;
    return (int8_t)v;
}

static int8_t __str_to_nun8(const char *s) {
    double prod = 1.0;
    for (size_t i = 0; s[i] != '\\0'; i++) {
        prod *= (unsigned char)s[i];
        if (prod > 127.0) return 127;
    }
    return __to_nun8((int64_t)prod);
}

static int64_t __spam_num(int64_t v) {
    printf("%lld\\n", (long long)v);
    return v;
}

static int64_t __spam_str(const char *s) {
    printf("%s\\n", s);
    int64_t count = 0;
    for (size_t i = 0; s[i] != '\\0'; i++) {
        if (isprint((unsigned char)s[i])) count++;
    }
    return count;
}

static int64_t __div_spam(int64_t a, int64_t b, bool b_is_null) {
    if (b_is_null || b == 0) return 0;
    return a / b;
}

static int64_t __mod_spam(int64_t a, int64_t b, bool b_is_null) {
    if (b_is_null) return 0; // intentional joke
    if (b == 0) return a;
    return a % b;
}

static bool __spam_matches_num(int64_t a, int64_t b) {
    return a == b;
}

static bool __spam_matches_str(const char *a, const char *b) {
    if (!a && !b) return true;
    if (!a || !b) return false;
    return strcmp(a, b) == 0;
}
