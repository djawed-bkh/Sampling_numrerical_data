#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p upstream
fetch() {
    if [ ! -e "$1" ]; then
        git clone --no-checkout "https://github.com/djawed-bkh/$2.git" "$1"
        git -C "$1" checkout --detach "$3"
    fi
}
fetch upstream/interval-patterns-sampling Interval-Patterns-Sampling 70bd7841dd9325e363d0ec5a10dc5f2659922005
fetch upstream/constraint-based-sampling Constraint-Based-Sampling 4dfa9830d50364246337acd77772609f9f020e33
