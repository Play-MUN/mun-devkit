#!/bin/sh
# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0
# Build the MUN build of the Godot 3 engine: the sources named in
# ../engine.pin, unchanged, with the module in modules/mun (the devkit's C
# client of the front display, client/c, compiled into it) and the devkit's
# hardening options, in the SDK environment plus a C++ compiler (Dockerfile).
#
#   .local/godot3/<release>/mun/mun-godot3         what a game ships as its entry
#   .local/godot3/<release>/mun/mun-godot3-debug   reports script errors: for trying a game
#   .local/godot3/<release>/mun/licenses/          the texts a game that ships the engine includes
#   .local/godot3/<release>/mun/build.txt          what was built, with what
#
# The source archives are verified every time. The build tree is kept in a
# container volume (mun-godot3-build-<release>) so that a second build is
# short, and is trusted as it was left: for a build to rely on, remove the
# volume first (`docker volume rm mun-godot3-build-<release>`) and compare
# build.txt with another build's.
# Needs docker, curl, python3, shasum or sha512sum, and `./mdk env build` done.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
pin() { sed -n "s/^$1=//p" "$here/../engine.pin"; }
frt=$(pin frt)
[ -n "$frt" ] || { echo "engine.pin: frt is needed" >&2; exit 1; }
src=$root/.local/godot3/$frt/src
out=$root/.local/godot3/$frt/mun
# The environment first: nothing is downloaded for a build that cannot start. mdk says which of three
# it is: no container runtime, one that is not running, or an environment not built yet.
base=$(python3 -c 'import sys
sys.path.insert(0, sys.argv[1])
from mdk import container, errors
try:
    container.require_image()
except errors.MdkError as lacking:
    sys.exit(lacking.render())
print(container.image_tag())' "$root/tools/mdk")
mkdir -p "$src" "$out"
if command -v sha512sum >/dev/null 2>&1; then sum="sha512sum -c -"; else sum="shasum -a 512 -c -"; fi

sums=
for part in godot frt; do
    url=$(pin "${part}_source")
    sha512=$(pin "sha512_${part}_source")
    if [ -z "$url" ] || [ -z "$sha512" ]; then
        echo "engine.pin: ${part}_source and sha512_${part}_source are needed" >&2
        exit 1
    fi
    # A download takes its name only once verified: a wrong one is never left to be found again.
    if [ ! -f "$src/$part.tar.gz" ]; then
        curl -fsSL -o "$src/$part.tar.gz.part" "$url"
        (cd "$src" && printf '%s  %s\n' "$sha512" "$part.tar.gz.part" | $sum)
        mv "$src/$part.tar.gz.part" "$src/$part.tar.gz"
    fi
    (cd "$src" && printf '%s  %s\n' "$sha512" "$part.tar.gz" | $sum)
    sums="$sums$sha512"
done

image=mun-devkit-godot3-build:$(python3 -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read() + sys.argv[2].encode()).hexdigest()[:12])' "$here/Dockerfile" "$base")
docker image inspect "$image" >/dev/null 2>&1 ||
    docker build --platform linux/arm64 -t "$image" --build-arg "BASE=$base" -f "$here/Dockerfile" "$here"

# The devkit's hardening options (mk/hardening.mk), which `mdk check` then
# reads back from the program.
harden_cc="-fstack-protector-strong -fstack-clash-protection -D_FORTIFY_SOURCE=3 -mbranch-protection=standard -fPIE"
harden_ld="-pie -Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack"
# The engine's release target is compiled with -ffast-math, and the C library
# then offers vector versions of its math functions, which live in
# libmvec.so.1: a library the runtime profile's record does not list. Without
# this macro the headers do not offer them; the optimisation itself stays.
profile_cc="-U__FAST_MATH__"
options="platform=frt tools=no arch=arm64 module_webm_enabled=no use_static_cpp=yes progress=no warnings=no"
# What the build was made from, for the end of build.txt. The container
# writes it with the rest: on Linux what the container writes in $out
# belongs to root, and this script cannot add to it afterwards.
provenance=$(
    echo "images:"
    echo "  $base $(docker image inspect -f '{{.Id}}' "$base")"
    echo "  $image $(docker image inspect -f '{{.Id}}' "$image")"
    echo "sources:"
    for key in frt godot godot_source sha512_godot_source frt_source sha512_frt_source; do echo "  $key=$(pin "$key")"; done
    # What `mdk check` compares with the sources as they are later (inputs.py).
    python3 "$here/inputs.py" | python3 -c 'import hashlib, sys
listed = sys.stdin.read()
print("inputs: " + hashlib.sha256(listed.encode()).hexdigest())
print("".join("  " + line for line in listed.splitlines(True)), end="")'
)

docker run --rm --init --platform linux/arm64 --network none \
    -v "mun-godot3-build-$frt:/build" -v "$src:/src:ro" -v "$here/modules:/modules:ro" \
    -v "$root/client/c:/client:ro" -v "$out:/out" \
    -e "SUMS=$sums" -e "OPTIONS=$options" -e "HARDEN_CC=$harden_cc $profile_cc" -e "HARDEN_LD=$harden_ld" \
    -e "PROVENANCE=$provenance" \
    "$image" sh -euc '
cd /build
if [ "$(cat .mun-sources 2>/dev/null || true)" != "$SUMS" ]; then
    find . -mindepth 1 -delete
    tar xzf /src/godot.tar.gz --strip-components=1
    mkdir -p platform/frt
    tar xzf /src/frt.tar.gz --strip-components=1 -C platform/frt
    echo "$SUMS" > .mun-sources
fi
rm -rf modules/mun
cp -r /modules/mun modules/mun
# The C client of the front display, compiled into the module as it is (its SCsub).
mkdir modules/mun/client
cp /client/mun.h /client/mun.c /client/mun_display.h /client/mun_display.c modules/mun/client/
for target in release release_debug; do
    echo "building $target ..."
    # shellcheck disable=SC2086  # the options are a list of words
    BUILD_NAME=mun scons -j"$(nproc)" $OPTIONS target=$target "CCFLAGS=$HARDEN_CC" "LINKFLAGS=$HARDEN_LD -s" \
        > "/out/build-$target.log" 2>&1 || { tail -40 "/out/build-$target.log" >&2; exit 1; }
done
cp bin/godot.frt.opt.arm64 /out/mun-godot3
cp bin/godot.frt.opt.debug.arm64 /out/mun-godot3-debug
mkdir -p /out/licenses
cp LICENSE.txt /out/licenses/godot-LICENSE.txt
cp COPYRIGHT.txt /out/licenses/godot-COPYRIGHT.txt
cp platform/frt/LICENSE /out/licenses/frt-LICENSE.txt
{
    echo "The MUN build of the Godot 3 engine"
    echo "options: $OPTIONS"
    echo "compiler options: $HARDEN_CC"
    echo "linker options: $HARDEN_LD -s"
    echo "module: modules/mun, with the linker option of its config.py (-Wl,--wrap=main)"
    echo "module sha256:"
    # The engine writes its objects beside the sources: the files of the client are named.
    (cd modules/mun && sha256sum SCsub config.py ./*.cpp ./*.h \
        client/mun.h client/mun.c client/mun_display.h client/mun_display.c | sed "s/^/  /")
    echo "environment:"
    sed "s/^/  /" /etc/mun-devkit-env
    echo "sha256:"
    (cd /out && sha256sum mun-godot3 mun-godot3-debug | sed "s/^/  /")
    printf "%s\n" "$PROVENANCE"
} > /out/build.txt
'
echo "The MUN build of FRT $frt is in $out"
