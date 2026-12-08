#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
build="$(mktemp -d)"
trap 'rm -rf "$build"' EXIT
if [[ $# -eq 2 ]]; then
    git clone --no-local "$1" "$build/core"
    cp "$2" "$build/lua.tar.gz"
else
    git clone https://github.com/Fluorohydride/ygopro-core.git "$build/core"
    curl -fL https://www.lua.org/ftp/lua-5.4.8.tar.gz -o "$build/lua.tar.gz"
fi
git -C "$build/core" switch --detach 5b97f8c4fb567c4e71716f5e11ba0e2a172b1981
git -C "$build/core" apply "$root/format408/core.patch"
echo "4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae  $build/lua.tar.gz" | sha256sum -c
tar -xzf "$build/lua.tar.gz" -C "$build"
lua="$build/lua-5.4.8/src"
make -C "$lua" -j"${JOBS:-4}" liblua.a CC=g++ MYCFLAGS="-fPIC -DLUA_USE_LINUX"
g++ -std=c++14 -O2 -fPIC -shared -Wl,--no-undefined -I"$lua" "$build/core/"*.cpp \
    "$lua/liblua.a" -ldl -lm -o "$build/ocgcore-408.so"
install -m 755 "$build/ocgcore-408.so" "$root/ocgcore.so"
