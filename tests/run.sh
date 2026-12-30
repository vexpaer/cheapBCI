#!/bin/sh
set -eu
mkdir -p .cache
cc -O2 -std=c11 -Wall -Wextra -Werror tests/chain.c -o .cache/chain
cc -O2 -std=c11 -Wall -Wextra -Werror tests/recovery.c -o .cache/recovery
.cache/recovery
python tests/client.py

# Linux transport smoke tests include an actual pyserial reader on a PTY.
if [ "$(uname -s)" = Linux ]; then python tests/transport.py; fi
