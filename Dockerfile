# Copyright 2026 Varun Chopra
# SPDX-License-Identifier: Apache-2.0
# syntax=docker/dockerfile:1
# Reruns the proof check (scripts/check-proof.sh) in a clean Ubuntu. Put the toolchain's two parts in
# toolchain/ first (see toolchain/README.md), then:
#   docker build -t rattle-wasm-check . && docker run --rm rattle-wasm-check
# The parts are mounted for the unpacking step only, so the image keeps the unpacked toolchain but not
# the 730 MB of parts.
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /rattle-wasm
COPY toolchain/SHA256SUMS toolchain/
COPY scripts/ scripts/
RUN --mount=type=bind,source=toolchain,target=/parts scripts/get-toolchain.sh /parts /opt/rattle-toolchain
ENV TOOLCHAIN=/opt/rattle-toolchain
COPY wasm/ wasm/
COPY bin/ bin/
COPY tools/ tools/
COPY tests/limits/ tests/limits/
CMD ["scripts/check-proof.sh"]
