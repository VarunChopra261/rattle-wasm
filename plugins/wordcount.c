// Copyright 2026 Varun Chopra
// SPDX-License-Identifier: Apache-2.0
// A sample plugin in C: counts the lines, words and bytes of its input, like `wc`.
// Build: clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export=run -o wordcount.wasm wordcount.c
#define IMPORT(name) __attribute__((import_module("env"), import_name(#name)))
IMPORT(print_i32) void print_i32(int v);
IMPORT(print) void print(const char *p, int n);
IMPORT(input_len) int input_len(void);
IMPORT(input_read) int input_read(char *dst, int from, int len);

static char chunk[4096];

void run(void) {
    int total = input_len(), done = 0, lines = 0, words = 0, in_word = 0;
    while (done < total) {
        int n = input_read(chunk, done, sizeof chunk);
        if (n <= 0) break;
        for (int i = 0; i < n; i++) {
            char c = chunk[i];
            if (c == '\n') lines++;
            int space = c == ' ' || c == '\n' || c == '\t' || c == '\r';
            if (!space && !in_word) words++;
            in_word = !space;
        }
        done += n;
    }
    print("lines ", 6); print_i32(lines);
    print("words ", 6); print_i32(words);
    print("bytes ", 6); print_i32(total);
}
