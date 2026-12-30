#!/bin/sh
set -eu
mkdir -p .cache
cc -O2 -std=c11 -Wall -Wextra -Werror tests/chain.c -o .cache/chain
python tests/client.py
