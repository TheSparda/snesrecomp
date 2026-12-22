#!/bin/bash
# configure.sh PROJECT_DIR ENGINE_DIR [extra cmake args]: build-off and build-on,
# the same but for SNESRECOMP_TIMING_HORIZON.
P=$1; E=$2; shift 2; T=${T:?toolchain folder}
for k in off on; do V=$(echo $k | tr a-z A-Z)
  cmake -S "$P" -B "$P/build-$k" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=$T/bin/clang.exe \
    -DCMAKE_CXX_COMPILER=$T/bin/clang++.exe -DCMAKE_MAKE_PROGRAM=$T/bin/ninja.exe -DCMAKE_PREFIX_PATH=$T/deps \
    -DZLIB_ROOT=$T/deps -DSNESRECOMP_ROOT=$E -DSNESRECOMP_TIMING_HORIZON=$V "$@" > "$P/configure-$k.log" 2>&1
  echo "$(basename $P) $k rc=$? $(grep -E 'timing horizon|link-time' "$P/configure-$k.log" | tr '\n' ' ')"; grep -m2 -A4 "CMake Error" "$P/configure-$k.log"
done
