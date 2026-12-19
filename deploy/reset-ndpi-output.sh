#!/bin/sh
# Installed as /etc/ndscpp/reset-output on the machine hosting the banner.
set -eu
case "${1:-}" in
    all|49152) ;;
    *) exit 0 ;;
esac

# At boot ndpi may already be sending the three RAM passes. Let them finish.
# Queue the restart so the other canvases and dashboard can start immediately.
state=$(/usr/bin/timeout 3 /usr/bin/systemctl show --property=ActiveState --value ndpi.service)
if [ "$state" = activating ]; then
    echo "NDPi receiver setup already in progress"
    exit 0
fi
/usr/bin/timeout 3 /usr/bin/systemctl --no-ask-password --no-block restart ndpi.service
echo "Queued NDPi receiver setup"
