#!/bin/bash
# q.sh: works through /tmp/l1/queue, a line = "label|env|file|seed|min", results to results.txt
cd /tmp/l1; while true; do l=$(head -1 queue 2>/dev/null); if [ -z "$l" ]; then sleep 2; [ -f qstop ] && exit; continue; fi; sed -i 1d queue; IFS='|' read a b c d e <<< "$l"; echo "$a $(env $b ./run1.sh $c $d $e q)" >> results.txt; done
