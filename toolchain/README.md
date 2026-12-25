# The Rattle toolchain for the proof check

The proof check (`scripts/check-proof.sh`, run by `.github/workflows/proof.yml` and by the
`Dockerfile`) needs a built Rattle toolchain: the compiler, its proved standard library and its
checked logic, built from github.com/anthropics/rattle at commit
`3237c1496bb7566637d2bacf51c67d8c984d4e56` for Linux x86-64. Building one takes about 5 hours on 4
cores (see `docs/BUILDING.md`), so the check uses a built one, in two parts of a `.tar.gz`:

| File | SHA-256 |
|---|---|
| `rattle-toolchain.tar.gz.part-00` | `4106c754cd8f4a133596b4d61d66bc5d3fc746995eee38bc866f5ef798abe449` |
| `rattle-toolchain.tar.gz.part-01` | `a3265cb353469d501aa30ac46300b802966499d7faceda56bc3e80e73cd97d46` |

`SHA256SUMS` here lists the same hashes, and `scripts/get-toolchain.sh` refuses parts that don't match.

The GitHub check downloads the parts from this repository's release `rattle-toolchain-3237c14`, as
release assets with exactly these names, and caches them. To run the check yourself, put the parts in
this folder and run the `Dockerfile`, or `scripts/get-toolchain.sh toolchain /some/folder` and then
`TOOLCHAIN=/some/folder scripts/check-proof.sh`.

What the check trusts: these parts, as Rattle's own build trusts its checked caches. Proving with
them shows that the code in `wasm/` proves and gives exactly the binary in `bin/`; it doesn't rebuild
the toolchain itself from Rattle's source.
