#!/usr/bin/env python3
"""One observation in, at most one action out. The log is the checkpoint."""

import json
import math
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path


def fits(x, v):
    if type(x) in (int, float) and isinstance(v, dict) and v and v.keys() <= {'min', 'max'}:
        return v.get('min', x) <= x <= v.get('max', x)
    if type(x) is not type(v):
        return False
    if v and isinstance(v, dict):  # nested values only have to be contained
        return all(k in x and fits(x[k], w) for k, w in v.items())
    if v and isinstance(v, list):
        return all(any(fits(y, w) for y in x) for w in v)
    return x == v


def look(state, path):
    """state[path], or for 'imu.rpy.1' the value at that path, or None."""
    if path in state:
        return state[path]
    for key in path.split('.'):
        try:
            state = state[int(key) if isinstance(state, list) else key]
        except (KeyError, IndexError, ValueError, TypeError):
            return None
    return state


def holds(state, expect):
    return all((x := look(state, k)) is not None and fits(x, v) for k, v in expect.items())


MEMORY = 0.8  # weight an outcome keeps after each newer one: about the last 5 count


class Loop:
    def __init__(self):
        self.pending = {}
        self.flight = []  # (subject, bet) of `async` bets: they hold no subject, every state is checked
        self.last = {}
        self.score = defaultdict(lambda: [1, 1])  # kept, missed
        self.tried = defaultdict(set)  # subject -> ids
        self.alarm = False  # did a miss just now call for the mind?
        self.doubt = defaultdict(float)  # log evidence that a bet stating its `odds` is wrong about them

    def observe(self, subject, state):
        bet = self.pending.get(subject)
        if not bet:
            return None
        done, result = self.settle(subject, bet, state)
        if done:
            del self.pending[subject]
        return result

    def land(self, state):
        """Settle every async bet this state decides, whatever its subject."""
        settled = [(subject, bet, *self.settle(subject, bet, state)) for subject, bet in self.flight]
        self.flight = [(subject, bet) for subject, bet, done, _ in settled if not done]
        return [result for *_, result in settled if result]

    def stake(self, subject, bet):
        if bet.get('async'):
            self.flight.append((subject, bet.copy()))
        else:
            self.pending[subject] = bet.copy()

    def drop(self):
        """Withdraw every open bet unscored."""
        self.pending.clear()
        self.flight.clear()

    def settle(self, subject, bet, state):
        """(done, result). A void bet is done without a result."""
        if bet.get('void') and holds(state, bet['void']):
            return True, None
        if bet.get('until') and holds(state, bet['until']):
            bet['within'] = 1
        bet['within'] -= 1
        kept = holds(state, bet['expect'])
        if bet['within'] and kept == bool(bet.get('hold')):  # `hold` needs every step, others any one
            return False, None
        return True, self.mark(subject, bet, kept)

    def mark(self, subject, bet, kept):
        """Score a bet that just ended."""
        self.tried[subject].add(bet['id'])
        for key in self.tried[subject]:  # a bet not tried again drifts back to even odds
            self.score[key] = [1 + MEMORY * (n - 1) for n in self.score[key]]
        self.score[bet['id']][0 if kept else 1] += 1
        alarm = not kept
        if bet.get('odds'):  # is it right as often as it says, or only half as often?
            p, q = bet['odds'], bet['odds'] / 2
            doubt = max(0., self.doubt[bet['id']] + math.log(q / p if kept else (1 - q) / (1 - p)))
            alarm = doubt > math.log(1e5)  # true odds then raise a false alarm about once in 400,000 bets
            self.doubt[bet['id']] = 0. if alarm else doubt
        self.alarm |= alarm
        self.last[subject] = {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
        return self.last[subject]

    def forfeit(self, subject):
        """A steered bet that the body no longer proposes is missed at once: nothing steers it now."""
        self.last[subject] = dict(self.mark(subject, self.pending.pop(subject), False), dropped=True)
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
        self.alarm = False
        results = self.land(state)
        result = self.observe(subject, state)
        results += [result] if result else []
        bet = steer = None
        held = self.pending.get(subject)
        if not held or held.get('steer'):
            proposals = propose(state)
            if held and proposals is not None and held['id'] not in proposals:
                results.append(self.forfeit(subject))
                held = None
        result = next((r for r in results if not r['kept']), results[-1] if results else None)
        wake = 'miss' if self.alarm else None
        if held:
            if held.get('steer'):  # same bet, fresh action
                steer = ((proposals or {}).get(held['id']) or {}).get('act')
        elif proposals is not None:  # null means the job is done
            bet = self.choose(state, proposals)
            if bet:
                self.stake(subject, bet)
            elif not wake:
                wake = 'empty'
        step = {'state': state, 'result': result, 'bet': bet, 'steer': steer, 'wake': wake}
        return dict(step, results=results) if len(results) > 1 else step

    def replay(self, events):
        for line in events:
            event = json.loads(line)
            if event['name'] == 'run.started':  # nobody saw how the open bets ended
                self.drop()
            if event['name'] not in ('embody.step', 'embody.wake'):
                continue
            step = event['payload']
            subject = step['state'].get('subject', '')
            self.land(step['state'])
            self.observe(subject, step['state'])
            if any(r and r.get('dropped') for r in step.get('results') or [step['result']]):
                self.forfeit(subject)
            if step.get('promoted'):  # open bets belonged to the old body
                self.drop()
            if step['bet']:
                self.stake(subject, step['bet'])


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
