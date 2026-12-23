#!/usr/bin/env bash
# Configure MATE to run as a desktop session inside Android PRoot.
set -Eeuo pipefail

# PRoot does not run systemd/logind. Keep the D-Bus activation definition for
# reference, but prevent clients from trying to activate the unavailable
# systemd-logind service.
login1_service=/usr/share/dbus-1/system-services/org.freedesktop.login1.service
if [[ -e "$login1_service" || -L "$login1_service" ]]; then
    install -d /root/login1-disabled
    mv -f "$login1_service" /root/login1-disabled/
fi

install -d /etc/profile.d
cat > /etc/profile.d/mate-termux-x11.sh <<'EOF_PROFILE'
export DISPLAY="${DISPLAY:-:0}"
export XDG_SESSION_TYPE=x11
export XDG_CURRENT_DESKTOP=MATE
export XDG_SESSION_DESKTOP=mate
export DESKTOP_SESSION=mate
export GDK_BACKEND=x11
export XKB_CONFIG_ROOT=/usr/share/X11/xkb
export GSK_RENDERER="${GSK_RENDERER:-cairo}"
EOF_PROFILE
chmod 0644 /etc/profile.d/mate-termux-x11.sh

cat > /usr/local/bin/udroid-mate-x11 <<'EOF_LAUNCHER'
#!/usr/bin/env bash
set -Eeuo pipefail

die() {
    printf '[udroid-mate] ERROR: %s\n' "$*" >&2
    exit 1
}

# Do not reuse a stale desktop or D-Bus session inherited from another
# terminal. A fresh session bus is created below for mate-session.
unset SESSION_MANAGER DBUS_SESSION_BUS_ADDRESS DBUS_SYSTEM_BUS_ADDRESS

export DISPLAY="${DISPLAY:-:0}"
export XDG_SESSION_TYPE=x11
export XDG_CURRENT_DESKTOP=MATE
export XDG_SESSION_DESKTOP=mate
export DESKTOP_SESSION=mate
export GDK_BACKEND=x11
export XKB_CONFIG_ROOT=/usr/share/X11/xkb
export GSK_RENDERER="${GSK_RENDERER:-cairo}"
# MATE's mate-wm helper uses this variable to choose the actual window manager.
export WINDOW_MANAGER=/usr/bin/marco

# Android PRoot has no logind-managed /run/user/<uid>. Use a private,
# writable runtime directory instead.
export XDG_RUNTIME_DIR="${UDROID_MATE_RUNTIME_DIR:-/tmp/mate-runtime-$(id -u)}"
mkdir -p "$XDG_RUNTIME_DIR" || die "cannot create $XDG_RUNTIME_DIR"
chmod 0700 "$XDG_RUNTIME_DIR" || die "cannot secure $XDG_RUNTIME_DIR"

command -v mate-session >/dev/null 2>&1 || die "mate-session is not installed"
command -v dbus-send >/dev/null 2>&1 || die "dbus-send is not installed"
command -v dbus-daemon >/dev/null 2>&1 || die "dbus-daemon is not installed"
command -v dbus-run-session >/dev/null 2>&1 || die "dbus-run-session is not installed"
command -v gsettings >/dev/null 2>&1 || die "gsettings is not installed"

if command -v xdpyinfo >/dev/null 2>&1 &&
   ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    die "cannot connect to X server at DISPLAY=$DISPLAY; start Termux:X11 first"
fi

# A valid machine ID is required by the system bus.
if command -v dbus-uuidgen >/dev/null 2>&1; then
    dbus-uuidgen --ensure=/etc/machine-id ||
        die "could not create /etc/machine-id"
fi

# Start a system bus only when one is not already responding. This keeps
# repeated launcher invocations from killing a working bus.
if ! dbus-send --system --print-reply \
    --dest=org.freedesktop.DBus / org.freedesktop.DBus.ListNames \
    >/dev/null 2>&1; then
    mkdir -p /run/dbus
    rm -f /run/dbus/pid /run/dbus/system_bus_socket
    dbus-daemon --system --fork --nopidfile --nosyslog ||
        die "could not start the system D-Bus daemon"
fi

dbus-send --system --print-reply \
    --dest=org.freedesktop.DBus / org.freedesktop.DBus.ListNames \
    >/dev/null 2>&1 || die "the system D-Bus is not responding"

# The full Ubuntu MATE Mutiny desktop uses a top panel and a left Plank dock.
# Write these values to the writable user dconf database before session start;
# this avoids relying only on system defaults under a root-owned PRoot session.
exec dbus-run-session -- bash -c '
set -Eeuo pipefail

command -v plank >/dev/null 2>&1 || {
    printf "[udroid-mate] ERROR: Plank is not installed\n" >&2
    exit 1
}
command -v dconf >/dev/null 2>&1 || {
    printf "[udroid-mate] ERROR: dconf is not installed\n" >&2
    exit 1
}

# Reset stale first-login panel state once, then instantiate the packaged Mutiny
# layout. This ensures the top-right notification and indicator applets exist.
mkdir -p "$HOME/.config/mate"
if [[ ! -f "$HOME/.config/mate/udroid-mutiny-layout-initialized" ]]; then
    rm -rf "$HOME/.config/mate/panel2.d"
    dconf reset -f /org/mate/panel/
    gsettings set org.mate.panel default-layout "mutiny"
    touch "$HOME/.config/mate/udroid-mutiny-layout-initialized"
fi
gsettings set org.mate.session required-components-list "[\"panel\"]"
gsettings set org.mate.panel default-layout "mutiny"
# The session manager owns the top panel. Start the remaining desktop services
# directly: PRoot does not provide logind, and mate-session may fail to launch
# the window-manager and dock required-components reliably.
gsettings set org.mate.session.required-components dock "plank"
gsettings set com.solus-project.brisk-menu window-type "dash"
gsettings set com.solus-project.brisk-menu label-visible true
gsettings set org.mate.interface gtk-theme "Yaru-dark"
gsettings set org.mate.interface icon-theme "Suru++-Ubuntu"
gsettings set org.mate.Marco.general theme "Yaru-dark"
gsettings set org.mate.Marco.general compositing-manager false
gsettings set org.mate.caja.desktop computer-icon-visible false
gsettings set org.mate.caja.desktop home-icon-visible false
gsettings set org.mate.caja.desktop trash-icon-visible false
gsettings set org.mate.caja.desktop volumes-visible false
gsettings set org.mate.background picture-filename "/usr/share/backgrounds/warty-final-ubuntu.png"
gsettings set org.mate.background picture-options "zoom"

# These are the same values mate-tweak applies when selecting the Mutiny dock.
dconf write /net/launchpad/plank/docks/dock1/alignment "\"fill\""
dconf write /net/launchpad/plank/docks/dock1/hide-mode "\"none\""
dconf write /net/launchpad/plank/docks/dock1/icon-size 56
dconf write /net/launchpad/plank/docks/dock1/items-alignment "\"start\""
dconf write /net/launchpad/plank/docks/dock1/position "\"left\""
dconf write /net/launchpad/plank/docks/dock1/theme "\"Mutiny-dark\""
dconf write /net/launchpad/plank/docks/dock1/zoom-enabled false

panel_layout="$(gsettings get org.mate.panel default-layout)"
dock_component="$(gsettings get org.mate.session.required-components dock)"
if [[ "$panel_layout" != *mutiny* || "$dock_component" != *plank* ]]; then
    printf "[udroid-mate] ERROR: expected Mutiny with Plank, got layout=%s dock=%s\n" "$panel_layout" "$dock_component" >&2
    exit 1
fi
printf "[udroid-mate] Ubuntu MATE panel layout: %s\n" "$panel_layout"
printf "[udroid-mate] Required dock component: %s\n" "$dock_component"

wm_pid=""
session_pid=""
dock_pid=""
desktop_pid=""
cleanup_session() {
    for pid in "$desktop_pid" "$dock_pid" "$session_pid" "$wm_pid"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    for pid in "$desktop_pid" "$dock_pid" "$session_pid" "$wm_pid"; do
        if [[ -n "$pid" ]]; then
            wait "$pid" 2>/dev/null || true
        fi
    done
}
trap cleanup_session EXIT INT TERM

# Start Marco explicitly before the panel so the first panel frame is managed.
marco --replace --no-composite >> "$XDG_RUNTIME_DIR/marco.log" 2>&1 &
wm_pid=$!
sleep 1

mate-session "$@" &
session_pid=$!
sleep 2

# These are intentionally not session-managed: only one instance of each
# component is started, avoiding the repeated respawn loop caused by the
# required file-manager component in some PRoot session-manager builds.
plank >> "$XDG_RUNTIME_DIR/plank.log" 2>&1 &
dock_pid=$!
caja --no-default-window --force-desktop \
    >> "$XDG_RUNTIME_DIR/caja-desktop.log" 2>&1 &
desktop_pid=$!

# Confirm that the processes launched by this wrapper remain alive. The
# Android integration test independently checks the real process table.
sleep 5
for entry in "Marco:$wm_pid" "MATE-session:$session_pid" "Plank:$dock_pid" "Caja:$desktop_pid"; do
    label="${entry%%:*}"
    pid="${entry#*:}"
    if ! kill -0 "$pid" 2>/dev/null; then
        printf "[udroid-mate] ERROR: %s exited during startup (pid %s)\n" "$label" "$pid" >&2
        cat "$XDG_RUNTIME_DIR/marco.log" "$XDG_RUNTIME_DIR/plank.log" "$XDG_RUNTIME_DIR/caja-desktop.log" >&2 || true
        exit 1
    fi
done

panel_layout="$(gsettings get org.mate.panel default-layout)"
dock_component="$(gsettings get org.mate.session.required-components dock)"
dock_position="$(dconf read /net/launchpad/plank/docks/dock1/position)"
brisk_menu_type="$(gsettings get com.solus-project.brisk-menu window-type)"
gtk_theme="$(gsettings get org.mate.interface gtk-theme)"
icon_theme="$(gsettings get org.mate.interface icon-theme)"
marco_theme="$(gsettings get org.mate.Marco.general theme)"
background="$(gsettings get org.mate.background picture-filename)"
if [[ "$panel_layout" != *mutiny* || "$dock_component" != *plank* || "$dock_position" != *left* || "$brisk_menu_type" != *dash* || "$gtk_theme" != *Yaru-dark* || "$icon_theme" != *Suru++-Ubuntu* || "$marco_theme" != *Yaru-dark* || "$background" != *warty-final-ubuntu.png* ]]; then
    printf "[udroid-mate] ERROR: live desktop settings are not Mutiny/Plank-left (layout=%s dock=%s position=%s)\n" "$panel_layout" "$dock_component" "$dock_position" >&2
    exit 1
fi
{
    printf "layout=%s\n" "$panel_layout"
    printf "dock_component=%s\n" "$dock_component"
    printf "dock_position=%s\n" "$dock_position"
    printf "brisk_menu_type=%s\n" "$brisk_menu_type"
    printf "gtk_theme=%s\n" "$gtk_theme"
    printf "icon_theme=%s\n" "$icon_theme"
    printf "marco_theme=%s\n" "$marco_theme"
    printf "background=%s\n" "$background"
    printf "marco_pid=%s\n" "$wm_pid"
    printf "plank_pid=%s\n" "$dock_pid"
    printf "caja_pid=%s\n" "$desktop_pid"
} > "$XDG_RUNTIME_DIR/mate-desktop-state.txt"
dconf dump /org/mate/panel/ > "$XDG_RUNTIME_DIR/mate-panel-dconf.txt" 2>&1 || true
ps -eo pid,comm,args > "$XDG_RUNTIME_DIR/mate-processes.txt" 2>&1 || true
printf "[udroid-mate] Plank dock position: %s\n" "$dock_position"
printf "[udroid-mate] Caja desktop is running (pid %s)\n" "$desktop_pid"

# Only the smoke-test environment asks for a terminal window so its screenshot
# mirrors the reference. Normal user sessions start with a clean desktop.
if [[ "${UDROID_MATE_SHOWCASE:-0}" == "1" ]]; then
    if ! command -v neofetch >/dev/null 2>&1; then
        printf "[udroid-mate] ERROR: neofetch is missing from showcase image\\n" >&2
        exit 1
    fi
    mate-terminal --window \\
        --title="udroid@localhost:~ (as aid_u0_a285)" \\
        --geometry=80x24+1390+72 \\
        --command="bash -lc 'neofetch; exec bash'" \\
        >> "$XDG_RUNTIME_DIR/showcase-terminal.log" 2>&1 &
    sleep 2
    if ! pgrep -x mate-terminal >/dev/null 2>&1; then
        printf "[udroid-mate] ERROR: reference terminal window did not open\\n" >&2
        cat "$XDG_RUNTIME_DIR/showcase-terminal.log" >&2 || true
        exit 1
    fi
fi

# Allow Brisk Menu and Ayatana indicator factories to finish activating.
sleep 3
wait "$session_pid"

' udroid-mate-session "$@"
EOF_LAUNCHER
chmod 0755 /usr/local/bin/udroid-mate-x11

cat > /root/start-mate.sh <<'EOF_START'
#!/usr/bin/env bash
exec /usr/local/bin/udroid-mate-x11 "$@"
EOF_START
chmod 0755 /root/start-mate.sh
