# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# Reruns the proof check (scripts/check-proof.sh) in a clean Ubuntu. Put the toolchain's two parts in
# toolchain/ first (see toolchain/README.md), then:
#   docker build -t rattle-wasm-check . && docker run --rm rattle-wasm-check
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /rattle-wasm
COPY toolchain/ toolchain/
COPY scripts/ scripts/
RUN scripts/get-toolchain.sh toolchain /opt/rattle-toolchain && rm toolchain/rattle-toolchain.tar.gz.part-*
ENV TOOLCHAIN=/opt/rattle-toolchain
COPY wasm/ wasm/
COPY bin/ bin/
COPY tools/ tools/
COPY tests/limits/ tests/limits/
CMD ["scripts/check-proof.sh"]
