#!/bin/bash
set -eu
cd "$(dirname "$0")"
test "$(wasm-bindgen --version)" = "wasm-bindgen 0.2.129"
python3 assets.py
cargo build --locked --release --target wasm32-unknown-unknown --lib
out=target/wasm32-unknown-unknown/release
web=../subway/dashboard/rune
mkdir -p "$web"
wasm-bindgen --target web --no-typescript --out-dir "$web" --out-name app --remove-name-section "$out/subway.wasm"
fonts=$(grep -hoE '[^ ]+/assets/web/first/Inter-Regular.ttf' "$out"/deps/rune-*.d | head -1)
cp "$(dirname "$(dirname "$fonts")")"/Inter-*.ttf "$web/"
