#!/bin/sh
# keep the logs of a life where they outlive this machine
cd "$(dirname "$0")"; for l in "$@"; do for k in 1 2 3 4; do [ -f /tmp/tower/$l/L$k/events.jsonl ] && mkdir -p lives/$l && gzip -9nc /tmp/tower/$l/L$k/events.jsonl > lives/$l/L$k.jsonl.gz; done; done
