#!/usr/bin/env bash
# Build the Ubuntu Noble MATE desktop variant for uDroid.
# shellcheck disable=SC1091

set -Ee -o pipefail
source plugins/envsetup

export OVERRIDER_COMPRESSION_TYPE SUITE ENABLE_EXIT ENABLE_USER_SETUP INCLUDE_PACKAGES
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

    # Install MATE in the image, then configure it for an external Termux:X11
    # server. No display manager or in-container Xorg server is installed.
    run_shell_script "${VARIENT}-setup.sh"
    run_shell_script "${VARIENT}-fixes.sh"
    run_shell_script "${VARIENT}-cleanup.sh"
}

case "${1:-arm64}" in
    arm64|armhf|amd64) _architectures="${1:-arm64}" ;; 
    all|-a) _architectures="arm64 armhf amd64" ;; 
    *)
        die "Noble MATE supports ARM64, ARMHF, and AMD64 (usage: $0 [arm64|armhf|amd64|all])"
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

    shout "Unmounting Noble MATE root filesystem..."
    do_unmount "$build_target"
    current_build=""

    # Android's Termux app sandbox can reject hard-link creation while extracting
    # a rootfs. Store each hard-linked path as a regular file so tar extraction
    # works without root privileges or linkat permissions inside the app sandbox.
    archive="${build_target}.tar.gz"
    shout "Packing a Termux-compatible Noble MATE root filesystem..."
    $SUDO tar \
        --hard-dereference \
        --one-file-system \
        --exclude='./data' \
        --exclude='./apex' \
        --exclude='./vendor' \
        --exclude='./system' \
        --exclude='./sdcard' \
        --exclude='./dev/*' \
        --exclude='./proc/*' \
        --exclude='./sys/*' \
        --exclude='./tmp/*' \
        --exclude='./mnt/*' \
        --exclude='./media/*' \
        --exclude='./lost+found/*' \
        --exclude='*.l2s.*' \
        --exclude-caches-all \
        -czf "$archive" \
        -C "$build_target" .
    gzip --test "$archive" || die "Termux-compatible rootfs archive is corrupt"
done

shout "Noble MATE build complete. Output:"
ls -lh "${frn}"-*.tar.gz
