#!/bin/bash
# Build outside the checkout so Rust output and upstream stay on the large disk.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
base=$(realpath "$1")
repo="$base/carillon-9f838724"
test "$(git -C "$repo" rev-parse HEAD)" = 9f8387247c3260b1637e5fb9649655f1b4795265
test -z "$(git -C "$repo" status --porcelain)"
source "$base/rust-local/env.sh"
stage=$(mktemp -d "$base/build-ring-XXXXXXXX")
cp "$here/Cargo.toml" "$here/Cargo.lock" "$stage/"
cp -r "$here/src" "$stage/"
cd "$stage"
cargo test --locked --offline --release -j2
cargo build --locked --offline --release -j2
cp "$CARGO_TARGET_DIR/release/cpu-ring" "$stage/cpu-ring"
sha256sum "$stage/cpu-ring"
echo "Executable staged at $stage/cpu-ring"
