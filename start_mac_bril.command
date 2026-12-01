#!/bin/bash
# Dubbelklik om te starten als je je bril op hebt.
cd "$(dirname "$0")"
exec ./start_mac.command --bril "$@"
