#!/bin/bash
# mind_wait.sh BOX LEVEL : wait (at most 100 s) for this level's next unanswered letter and print it
for i in $(seq 200); do
  for a in "$1/$2"/ask_*.md; do [ -f "$a" ] || continue; n=${a##*ask_}; n=${n%.md}; [ -f "$1/$2/ans_$n.rule" ] || { echo "LETTER $n"; cat "$a"; exit; }; done
  [ -f "$1/stop" ] && { echo STOP; exit; }; sleep 0.5
done; echo "no letter yet, wait again"
