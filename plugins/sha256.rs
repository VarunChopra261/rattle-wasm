// Copyright 2026 Varun Chopra
// SPDX-License-Identifier: Apache-2.0
//! A sample plugin in Rust: prints the SHA-256 of its input, in hex.
//! Build: rustc --target wasm32-unknown-unknown -C opt-level=2 --crate-type cdylib sha256.rs -o sha256.wasm
#![no_std]

#[link(wasm_import_module = "env")]
extern "C" {
    fn print(ptr: *const u8, len: i32);
    fn input_len() -> i32;
    fn input_read(dst: *mut u8, from: i32, len: i32) -> i32;
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    core::arch::wasm32::unreachable()
}

const K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

fn compress(h: &mut [u32; 8], block: &[u8]) {
    let mut w = [0u32; 64];
    for i in 0..16 {
        w[i] = u32::from_be_bytes([block[4 * i], block[4 * i + 1], block[4 * i + 2], block[4 * i + 3]]);
    }
    for i in 16..64 {
        let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
        let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
    }
    let mut v = *h;
    for i in 0..64 {
        let s1 = v[4].rotate_right(6) ^ v[4].rotate_right(11) ^ v[4].rotate_right(25);
        let ch = (v[4] & v[5]) ^ (!v[4] & v[6]);
        let t1 = v[7].wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
        let s0 = v[0].rotate_right(2) ^ v[0].rotate_right(13) ^ v[0].rotate_right(22);
        let maj = (v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]);
        let t2 = s0.wrapping_add(maj);
        v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
    }
    for i in 0..8 {
        h[i] = h[i].wrapping_add(v[i]);
    }
}

static mut CHUNK: [u8; 4096] = [0; 4096];

#[no_mangle]
pub extern "C" fn run() {
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let total = unsafe { input_len() } as u32;
    let mut block = [0u8; 64];
    let mut fill = 0usize;
    let mut done = 0u32;
    while done < total {
        let n = unsafe { input_read(core::ptr::addr_of_mut!(CHUNK) as *mut u8, done as i32, 4096) } as usize;
        if n == 0 {
            break;
        }
        let chunk = unsafe { &*core::ptr::addr_of!(CHUNK) };
        for &b in &chunk[..n] {
            block[fill] = b;
            fill += 1;
            if fill == 64 {
                compress(&mut h, &block);
                fill = 0;
            }
        }
        done += n as u32;
    }
    let bits = (total as u64) * 8;
    block[fill] = 0x80;
    fill += 1;
    if fill > 56 {
        for b in &mut block[fill..] {
            *b = 0;
        }
        compress(&mut h, &block);
        fill = 0;
    }
    for b in &mut block[fill..56] {
        *b = 0;
    }
    block[56..].copy_from_slice(&bits.to_be_bytes());
    compress(&mut h, &block);
    let mut out = [0u8; 65];
    let hex = b"0123456789abcdef";
    for i in 0..32 {
        let byte = (h[i / 4] >> (24 - 8 * (i % 4))) as u8;
        out[2 * i] = hex[(byte >> 4) as usize];
        out[2 * i + 1] = hex[(byte & 15) as usize];
    }
    out[64] = b'\n';
    unsafe { print(out.as_ptr(), 65) };
}
