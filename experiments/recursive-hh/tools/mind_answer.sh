#!/bin/bash
# mind_answer.sh BOX LEVEL NNN < RULES : hand in a rewrite
t="$1/$2/.ans_$3"; cat > "$t" && mv "$t" "$1/$2/ans_$3.rule" && echo "handed in $3"
