"""Child process that hosts the mind-written `propose.py`.

Run by `hh.reflex.Reflex`, never imported by the harness: reads one JSON state per
line on stdin and answers each with `{"ok": proposals}` or `{"error": traceback}`.
"""
import importlib
import json
import os
import sys
import traceback


def main() -> None:
    # The body replaces this script's own directory, so its modules win over ours.
    sys.path[0] = sys.argv[1]
    # Keep the protocol pipes private; stray prints in the reflex go to stderr.
    states = os.fdopen(os.dup(0), "r", encoding="utf-8")
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8")
    devnull = os.open(os.devnull, os.O_RDONLY)
    os.dup2(devnull, 0)
    os.dup2(2, 1)

    propose = None
    for line in states:
        try:
            if propose is None:
                propose = importlib.import_module("propose").propose
            state = json.loads(line)
            proposals = None if state is None else propose(state)
            reply = json.dumps({"ok": proposals})
        except (Exception, SystemExit):
            reply = json.dumps({"error": traceback.format_exc()[-4000:]})
        replies.write(reply + "\n")
        replies.flush()


if __name__ == "__main__":
    main()
