// Copyright 2026 Varun Chopra
// SPDX-License-Identifier: Apache-2.0
// A sample plugin in C that uses floats: draws the Mandelbrot set in text.
// Build: clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export=run -o mandelbrot.wasm mandelbrot.c
__attribute__((import_module("env"), import_name("print"))) void print(const char *p, int n);

void run(int width, int height) {
    static char line[512];
    if (width > 510) width = 510;
    for (int y = 0; y < height; y++) {
        for (int x = 0; x < width; x++) {
            double cr = -2.2 + 3.2 * x / width, ci = -1.2 + 2.4 * y / height;
            double zr = 0, zi = 0;
            int i = 0;
            while (i < 200 && zr * zr + zi * zi < 4.0) {
                double t = zr * zr - zi * zi + cr;
                zi = 2 * zr * zi + ci;
                zr = t;
                i++;
            }
            line[x] = " .:-=+*#%@"[i == 200 ? 9 : i % 9];
        }
        line[width] = '\n';
        print(line, width + 1);
    }
}
