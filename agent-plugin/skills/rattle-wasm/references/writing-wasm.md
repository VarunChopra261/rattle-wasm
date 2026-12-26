# Writing a .wasm file that loads in rattle-wasm

A module is a core WebAssembly 1.0 file. It exports a function (`run`, with no parameters, is the
default) and may import only these, from `env`, with exactly these types:

| Import | What it does |
|---|---|
| `print(ptr: i32, len: i32)` | Writes `len` bytes of the module's memory to the output, adding nothing |
| `print_i32(v: i32)`, `print_i64(v: i64)` | Writes a signed number and a newline |
| `input_len() -> i32` | The input's length in bytes |
| `input_read(dst: i32, from: i32, len: i32) -> i32` | Copies up to `len` bytes of input, from byte `from`, to `dst`. Gives how many |

There is no WASI, so no files, clock, random numbers, environment, arguments, `printf` or `main`.
Pass data as the input or as number arguments, and give results by printing or returning numbers.

## C

```c
#define ENV(name) __attribute__((import_module("env"), import_name(#name)))
ENV(print) void print(const char *p, int n);
ENV(print_i32) void print_i32(int v);
ENV(input_len) int input_len(void);
ENV(input_read) int input_read(char *dst, int from, int len);

static char chunk[4096];

void run(void) {                       /* counts the lines of the input */
    int total = input_len(), done = 0, lines = 0;
    while (done < total) {
        int n = input_read(chunk, done, sizeof chunk);
        if (n <= 0) break;
        for (int i = 0; i < n; i++) lines += chunk[i] == '\n';
        done += n;
    }
    print("lines ", 6);
    print_i32(lines);
}
```

```sh
clang --target=wasm32 -O2 -mbulk-memory -nostdlib -Wl,--no-entry -Wl,--stack-first -Wl,--export=run -o count.wasm count.c
zig cc --target=wasm32-freestanding -O2 -mbulk-memory -nostdlib -Wl,--no-entry -Wl,--export=run -o count.wasm count.c
```

Add one `-Wl,--export=NAME` for each function to call. Apple's own clang has no WebAssembly target: on a
Mac use Zig, or LLVM and lld from Homebrew. There is no C library and there are no
headers like `<stdio.h>` or `<string.h>`, so write the few helpers you need. `-mbulk-memory` lets the
compiler copy structs and clear arrays without `memcpy` and `memset`.

With clang the stack is 64 KiB. Make larger arrays `static`, or add `-Wl,-z,stack-size=1048576`. Keep
`-Wl,--stack-first`: without it, an overflow silently overwrites your data and gives wrong answers. (Zig
doesn't take that flag, and puts the stack first by itself.)

## Rust

The standard library works as long as nothing asks for files, time or threads: `String`, `Vec`,
`HashMap` and `format!` are fine.

```rust
#[link(wasm_import_module = "env")]
extern "C" {
    fn print(ptr: *const u8, len: i32);
    fn input_len() -> i32;
    fn input_read(dst: *mut u8, from: i32, len: i32) -> i32;
}

#[no_mangle]
pub extern "C" fn run() {              // prints the input in capitals
    let mut input = vec![0u8; unsafe { input_len() } as usize];
    unsafe { input_read(input.as_mut_ptr(), 0, input.len() as i32) };
    let text = String::from_utf8_lossy(&input).to_uppercase();
    unsafe { print(text.as_ptr(), text.len() as i32) };
}
```

```sh
rustup target add wasm32-unknown-unknown
rustc --target wasm32-unknown-unknown -O -C strip=symbols --crate-type cdylib upper.rs -o upper.wasm
```

With Cargo, set `crate-type = ["cdylib"]` and build with `--target wasm32-unknown-unknown`. Don't use a
`wasm32-wasi*` target or `wasm-bindgen`. A panic shows only as the trap `unreachable`, so print what you
need to know before it.

## Other languages

- **AssemblyScript:** `@external("env", "print_i32") declare function print_i32(v: i32): void;`, export
  `run`, and build with `asc file.ts -O --runtime stub -o file.wasm`.
- **WAT:** `wat2wasm file.wat -o file.wasm` (from WABT) or `wasm-tools parse file.wat -o file.wasm`.
- **Go and Python** don't fit: their WebAssembly builds need WASI or a browser.

## When it doesn't load or run

| What you see | What to do |
|---|---|
| `unknown import` | Something needs WASI, a browser or a missing C function. The hint names it. A right name with a wrong type is refused too |
| `unsupported feature` | Turn off SIMD, threads, exceptions and tail calls: drop `-msimd128`, `-pthread` and `-C target-feature=+simd128`. Rewrite code that uses `wasm_simd128.h` as plain loops |
| `the module exports no function of that name` | Export it: `-Wl,--export=NAME`, or `#[no_mangle] pub extern "C"` |
| `out of fuel`, `timed out` | Check for an endless loop first, then raise fuel or the timeout |
| `out of bounds memory access` | A bug in the module: a wrong length or offset, or a stack overflow from deep recursion or large local arrays |
| `unreachable` | A panic or a failed check in the module |

Supported: integers, floats, several results, bulk memory, `call_indirect`, sign extension, one memory
and one table. Not supported: SIMD, threads, exceptions, tail calls, garbage collection, 64-bit memory,
several memories, and instructions that use reference types. A compiler may list `reference-types` among
its features and still make a file that loads.
