#!/usr/bin/env bash
# Build the Ubuntu Noble MATE desktop variant for uDroid.
# shellcheck disable=SC1091


source plugins/envsetup

export OVERRIDER_COMPRESSION_TYPE
export SUITE
export ENABLE_EXIT
export ENABLE_USER_SETUP
export INCLUDE_PACKAGES

SUITE="noble"
VARIENT="mateRaw"
frn="out/${SUITE}-${VARIENT}"

OVERRIDER_COMPRESSION_TYPE="gzip"
ENABLE_EXIT=true
ENABLE_USER_SETUP=false
INCLUDE_PACKAGES="gpgv"

additional_setup() {
    cat > "$chroot_dir/etc/apt/sources.list" <<EOF_SOURCES
# Ubuntu Noble repositories for uDroid.
deb $MIRROR $SUITE main restricted universe multiverse
deb $MIRROR $SUITE-updates main restricted universe multiverse
deb $MIRROR $SUITE-backports main restricted universe multiverse
EOF_SOURCES

    # Install and configure MATE for Termux:X11.
    # Keep all desktop configuration inside the rootfs.
    run_shell_script "${VARIENT}-setup.sh"
    run_shell_script "${VARIENT}-fixes.sh"
    run_shell_script "${VARIENT}-cleanup.sh"
}

case "${1:-arm64}" in
    arm64|armhf|amd64)
        _architectures="${1:-arm64}"
        ;;
    all|-a)
        _architectures="arm64 armhf amd64"
        ;;
    *)
        die "Noble MATE supports ARM64, ARMHF and AMD64.
Usage: $0 [arm64|armhf|amd64|all]"
        ;;
esac

current_build=""

cleanup_build() {
    if [[ -n "$current_build" ]]; then
        do_unmount "$current_build" || true
    fi
}

trap cleanup_build EXIT

for arch in $_architectures; do
    build_target="${frn}-${arch}"
    current_build="$build_target"

    shout "Bootstrapping Ubuntu Noble MATE [${arch}]..."

    do_build "$build_target" "$arch"

    # All archive generation belongs to fs-cook's shared
    # compression implementation.
    shout "Compressing Noble MATE root filesystem [${arch}]..."

    do_compress "$build_target"

    shout "Verifying generated archive..."

    archive="${frn}-${arch}.tar.gz"

    if [[ ! -s "$archive" ]]; then
        die "Compression failed or archive is missing: $archive"
    fi

    gzip --test "$archive" || die "Archive verification failed: $archive"

    shout "Unmounting Noble MATE root filesystem..."

    do_unmount "$build_target"
    current_build=""

    shout "Successfully built Noble MATE [${arch}]"
done

shout "Noble MATE build complete."

ls -lh "${frn}"-*.tar.gz
