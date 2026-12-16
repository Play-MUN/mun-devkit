#!/bin/sh
# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0
# Build the MUN build of the Godot 4 engine: the release's own source archive
# (the one ../fetch.sh verifies), with the fixes in patches/, the module in
# modules/mun and the devkit's hardening options, in the SDK environment plus
# what the engine needs to be compiled (Dockerfile).
#
#   build.sh [vulkan|gl]     vulkan (the default): the Vulkan renderers, no OpenGL
#                            gl: the OpenGL renderer, no Vulkan
#
#   .local/godot/<version>/mun/mun-godot4[-gl]   what a game ships as its entry
#   .local/godot/<version>/mun/licenses/         the texts a game that ships the engine includes
#   .local/godot/<version>/mun/build[-gl].txt    what was built, with what
#
# The engine is built for size, without the modules a console game cannot
# use (network play, XR, the editor's importers). The build tree is kept in a
# container volume (mun-godot4-build-<version>-<variant>) and is trusted as
# it was left: remove the volume for a build to rely on.
# Needs docker, curl, python3, and `./mdk env build` done. Takes a while:
# the whole engine is optimised at link time.
set -eu
variant=${1:-vulkan}
case $variant in
    vulkan) name=mun-godot4; renderer="opengl3=no" ;;
    gl) name=mun-godot4-gl; renderer="opengl3=yes vulkan=no use_volk=no" ;;
    *) echo "build.sh: vulkan or gl, not $variant" >&2; exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
"$here/../fetch.sh" source
version=$(sed -n 's/^version=//p' "$here/../fetch.sh")
src=$root/.local/godot/$version
out=$src/mun
mkdir -p "$out"

base=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from mdk import container; print(container.image_tag())' "$root/tools/mdk")
docker image inspect "$base" >/dev/null 2>&1 || { echo "The SDK environment ($base) is not built: run ./mdk env build" >&2; exit 1; }
image=mun-devkit-godot4-build:$(python3 -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read() + sys.argv[2].encode()).hexdigest()[:12])' "$here/Dockerfile" "$base")
docker image inspect "$image" >/dev/null 2>&1 ||
    docker build --platform linux/arm64 -t "$image" --build-arg "BASE=$base" -f "$here/Dockerfile" "$here"

# The devkit's hardening options (mk/hardening.mk), which `mdk check` then
# reads back from the program.
harden_cc="-fstack-protector-strong -fstack-clash-protection -D_FORTIFY_SOURCE=3 -mbranch-protection=standard"
harden_ld="-Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack"
# disable_path_overrides=no: a production build refuses --main-pack, which is
# how this build is told where the game's pack is (modules/mun/mun_main.cpp).
options="platform=linuxbsd target=template_release arch=arm64 production=yes accesskit=no $renderer \
disable_path_overrides=no \
optimize=size deprecated=no disable_advanced_gui=yes \
module_text_server_adv_enabled=no module_text_server_fb_enabled=yes \
module_camera_enabled=no module_csg_enabled=no module_enet_enabled=no module_fbx_enabled=no \
module_gltf_enabled=no module_gridmap_enabled=no module_jsonrpc_enabled=no module_mobile_vr_enabled=no \
module_multiplayer_enabled=no module_objectdb_profiler_enabled=no module_openxr_enabled=no \
module_raycast_enabled=no module_theora_enabled=no module_upnp_enabled=no module_webrtc_enabled=no \
module_websocket_enabled=no module_webxr_enabled=no module_lightmapper_rd_enabled=no"

docker run --rm --init --platform linux/arm64 --network none \
    -v "mun-godot4-build-$version-$variant:/build" -v "$src:/src:ro" -v "$here:/template:ro" -v "$out:/out" \
    -e "VERSION=$version" -e "NAME=$name" -e "OPTIONS=$options" -e "HARDEN_CC=$harden_cc" -e "HARDEN_LD=$harden_ld" \
    "$image" sh -euc '
cd /build
stamp=$(cat "/src/godot-$VERSION.tar.xz" /template/patches/*.patch | sha256sum | cut -c1-64)
if [ "$(cat .mun-sources 2>/dev/null || true)" != "$stamp" ]; then
    find . -mindepth 1 -delete
    tar xJf "/src/godot-$VERSION.tar.xz" --strip-components=1
    for fix in /template/patches/*.patch; do
        echo "patch: $(basename "$fix")"
        patch -p1 --no-backup-if-mismatch < "$fix"
    done
    echo "$stamp" > .mun-sources
fi
rm -rf modules/mun
cp -r /template/modules/mun modules/mun
echo "building $NAME ..."
# shellcheck disable=SC2086  # the options are a list of words
scons -j"$(nproc)" $OPTIONS "ccflags=$HARDEN_CC" "linkflags=$HARDEN_LD" > "/out/build-$NAME.log" 2>&1 ||
    { tail -40 "/out/build-$NAME.log" >&2; exit 1; }
cp bin/godot.linuxbsd.template_release.arm64 "/out/$NAME"
mkdir -p /out/licenses
cp LICENSE.txt /out/licenses/godot-LICENSE.txt
cp COPYRIGHT.txt /out/licenses/godot-COPYRIGHT.txt
{
    echo "The MUN build of the Godot 4 engine: $NAME"
    echo "source: godot-$VERSION.tar.xz, with patches:"
    (cd /template/patches && sha256sum ./*.patch | sed "s/^/  /")
    echo "options: $OPTIONS"
    echo "compiler options: $HARDEN_CC"
    echo "linker options: $HARDEN_LD, and the module'"'"'s -Wl,--wrap=main"
    echo "module sha256:"
    (cd modules/mun && sha256sum SCsub config.py ./*.cpp ./*.h | sed "s/^/  /")
    echo "environment:"
    sed "s/^/  /" /etc/mun-devkit-env
    echo "sha256:"
    (cd /out && sha256sum "$NAME" | sed "s/^/  /")
} > "/out/build-$NAME.txt"
'
echo "The MUN build of Godot $version ($variant) is in $out"
