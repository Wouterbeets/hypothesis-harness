#!/usr/bin/env python3
"""One observation in, at most one action out. The log is the checkpoint."""

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def fits(x, v):
    if type(x) in (int, float) and isinstance(v, dict) and v and v.keys() <= {'min', 'max'}:
        return v.get('min', x) <= x <= v.get('max', x)
    return type(x) is type(v) and x == v


def holds(state, expect):
    return all(k in state and fits(state[k], v) for k, v in expect.items())


MEMORY = 0.8  # weight an outcome keeps after each newer one: about the last 5 count


class Loop:
    def __init__(self):
        self.pending = {}
        self.last = {}
        self.score = defaultdict(lambda: [1, 1])  # kept, missed
        self.tried = defaultdict(set)  # subject -> ids
        self.health = [10, 0]  # the same for all bets together, over about the last 20

    def observe(self, subject, state):
        bet = self.pending.get(subject)
        if not bet:
            return None
        if bet.get('void') and holds(state, bet['void']):
            del self.pending[subject]
            return None
        if bet.get('until') and holds(state, bet['until']):
            bet['within'] = 1
        bet['within'] -= 1
        kept = holds(state, bet['expect'])
        if bet['within'] and kept == bool(bet.get('hold')):  # `hold` needs every step, others any one
            return None
        self.health = [0.95 * n + (i != kept) for i, n in enumerate(self.health)]
        del self.pending[subject]
        self.tried[subject].add(bet['id'])
        for key in self.tried[subject]:  # a bet not tried again drifts back to even odds
            self.score[key] = [1 + MEMORY * (n - 1) for n in self.score[key]]
        self.score[bet['id']][0 if kept else 1] += 1
        self.last[subject] = {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
        return self.last[subject]

    def choose(self, state, proposals):
        best, winner = 0, None
        for key, p in proposals.items():
            if not isinstance(p['expect'], dict) or not p['expect'] or 'act' not in p:
                raise ValueError(f'{key}: need an action and a nonempty expectation')
            within, want = p.get('within', 1), p.get('want', 1)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f'{key}: invalid within or want')
            kept, missed = self.score.get(key, (1, 1))
            value = want * kept / (kept + missed)
            if value > best and (p.get('hold') or not holds(state, p['expect'])):
                best = value
                winner = dict(p, id=key, within=within)
        return winner

    def tick(self, state, propose):
        subject = state.get('subject', '')
        due = self.pending.get(subject)
        known = due and self.score.get(due['id'], (1, 1))[1] > 1.05  # it has missed before, not long ago
        result = self.observe(subject, state)
        wake = 'miss' if result and not result['kept'] else None
        bet = steer = None
        if subject in self.pending:
            if self.pending[subject].get('steer'):  # same bet, fresh action
                steer = ((propose(state) or {}).get(self.pending[subject]['id']) or {}).get('act')
        else:
            proposals = propose(state)
            if proposals is not None:  # null means the job is done
                bet = self.choose(state, proposals)
                kept, missed = self.score.get(bet['id'], (1, 1)) if bet else (0, 1)
                if 1.25 * kept >= missed:  # near even will do
                    if (known or due and bet['id'] != due['id']) and self.health[0] >= 2 * self.health[1]:
                        wake = None  # an ordinary miss, and the body still has a bet worth trying
                if bet:
                    self.pending[subject] = bet.copy()
                elif not wake:
                    wake = 'empty'
        return {'state': state, 'result': result, 'bet': bet, 'steer': steer, 'wake': wake}

    def replay(self, events):
        for line in events:
            event = json.loads(line)
            if event['name'] == 'run.started':  # nobody saw how the open bets ended
                self.pending.clear()
            if event['name'] not in ('embody.step', 'embody.wake'):
                continue
            step = event['payload']
            subject = step['state'].get('subject', '')
            self.observe(subject, step['state'])
            if step.get('promoted'):  # open bets belonged to the old body
                self.pending.clear()
            if step['bet']:
                self.pending[subject] = step['bet']


def propose(state):
    return json.loads(subprocess.check_output(['self', 'view', 'propose', json.dumps(state)]))


if __name__ == '__main__':
    loop = Loop()
    with (Path(os.environ['SELF_HOME']) / 'events.jsonl').open() as events:
        loop.replay(events)
    for line in sys.stdin:
        step = loop.tick(json.loads(line), propose)
        name = 'embody.wake' if step['wake'] else 'embody.step'
        event = json.dumps({'name': name, 'payload': step})
        subprocess.run(['self', 'hear'], input=event + '\n', text=True,
                       stdout=subprocess.DEVNULL, check=True)
        print(json.dumps(step['bet']['act'] if step['bet'] else step['steer']), flush=True)
