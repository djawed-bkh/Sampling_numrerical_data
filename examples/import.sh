#!/bin/sh
set -eu
cd "$(dirname "$0")"
source_repo=${SAMPLER_INTERVAL_REPO:-../upstream/interval-patterns-sampling}
for name in Iris glass yacht; do
    cp "$source_repo/benchmark/$name.dat" .
done
