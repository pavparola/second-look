#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
target=${1:-candidate}
rev=84eda064146c63fa3b75464ad423d6bffce4d659
case "$target" in
  candidate|control) ;;
  stable) rev=edb0d9db6731067ec50ce619ff372b463bc4dd5d ;;
  *) echo 'Usage: bash lab/build.sh candidate|control|stable' >&2; exit 2 ;;
esac
dir="build/$target"
mkdir -p "$dir"
if [[ -e "$dir/src" ]]; then
  echo "Use a fresh build directory. Found $dir/src" >&2
  exit 1
fi
git -C "$dir" init -q
git -C "$dir" fetch --depth 1 https://github.com/official-stockfish/Stockfish.git "$rev"
git -C "$dir" checkout -q --detach "$rev"
if [[ $target == candidate ]]; then
  git -C "$dir" apply --check ../../second-look.patch
  git -C "$dir" apply ../../second-look.patch
fi
make -C "$dir/src" -j"${JOBS:-3}" build ARCH="${ARCH:-x86-64-avx2}"
sha256sum "$dir"/src/*.nnue "$dir/src/stockfish"
