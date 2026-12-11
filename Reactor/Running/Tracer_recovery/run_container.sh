#!/usr/bin/env bash
printf '%s\n' 'RTD startup: loading the benchmark image environment.'
# Like the original benchmark launcher, let .bashrc finish before enabling
# errexit. Setup hooks can legitimately return nonzero internally.
if ! source ~/.bashrc; then
    printf '%s\n' 'RTD startup failed: ~/.bashrc returned an error.' >&2
    exit 1
fi
if ! micromamba activate benchmark_env; then
    printf '%s\n' 'RTD startup failed: cannot activate benchmark_env.' >&2
    exit 1
fi
set -e
trap 'printf "RTD startup failed at line %s (exit %s).\n" "$LINENO" "$?" >&2' ERR
cd /root
printf 'RTD environment: OpenFOAM %s\n' "${WM_PROJECT_VERSION:-unknown}"
command -v pimpleFoam
command -v wmake
mkdir -p /tmp/xlo-rtd-build /tmp/xlo-rtd-lib
cp -R /rtd-code/fluxObject/. /tmp/xlo-rtd-build/
cd /tmp/xlo-rtd-build
printf '%s\n' 'RTD preflight: compiling the outlet flux recorder.'
wmake libso
test -s /tmp/xlo-rtd-lib/libXloRtdFlux.so
printf '%s\n' 'RTD preflight passed: outlet flux library built.'
if [ "$1" = preflight ]; then
    exit 0
fi
cd /root
exec python -u /rtd-code/run_extended.py "$@"
