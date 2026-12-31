#!/bin/bash
# t.sh TASKS SEEDS [JOBS]: practice runs, short report
/home/user/rc/venv/bin/python run.py --tasks $1 --seeds $2 --jobs ${3:-4} -v --note "${NOTE:-dev}" ${FILM:+--film $FILM} 2>&1 | grep -E "^\{|^   \{|Error|line " | sed -E "s/np\.(float64|int32|str_)\(([^)]*)\)/\2/g" | cut -c1-${W:-330}
