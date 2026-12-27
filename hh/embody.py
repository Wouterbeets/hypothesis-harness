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


def reach_target(act):
    """World-frame Cartesian moves whose completion must be independently measured."""
    if not isinstance(act, dict) or act.get('frame', 'world') != 'world':
        return None
    if act.get('op') != 'arm_to' and not (act.get('op') == 'arm' and act.get('cmd') == 'to'):
        return None
    return act.get('side', 'r'), act.get('pos')


def reach_error(state, target):
    side, pos = target
    measured = look(state, f'hands.{side}.ee_world')
    if not all(isinstance(v, list) and len(v) == 3 and
               all(type(x) in (int, float) and math.isfinite(x) for x in v) for v in (pos, measured)):
        return None
    return math.dist(pos, measured)


class Progress:
    """An independent, monotone world objective. Body swaps do not restart the clock."""
    def __init__(self, spec):
        self.key, self.goal, self.within = spec['key'], spec['goal'], spec['within']
        if type(self.within) is not int or self.within < 1:
            raise ValueError('progress.within must be a positive step count')
        self.best = None
        self.age = 0

    def observe(self, state):
        value = look(state, self.key)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f'world must report numeric progress: {self.key}')
        if self.best is None or value > self.best:
            self.best, self.age = value, 0
        elif self.best < self.goal:
            self.age += 1
        if self.age >= self.within:
            self.age = 0
            return {'key': self.key, 'best': self.best, 'current': value,
                    'goal': self.goal, 'steps_without_progress': self.within}
        return None


class Loop:
    @property
    def contract(self):
        return self._contract

    @contract.setter
    def contract(self, value):
        for rule in value.get('preconditions', []):
            if (not isinstance(rule, dict) or not isinstance(rule.get('when'), dict)
                    or rule.keys() - {'when', 'needs', 'after'}
                    or not isinstance(rule.get('needs', {}), dict)
                    or not (rule.get('needs') or rule.get('after'))):
                raise ValueError(f'invalid world precondition: {rule!r}')
            if 'after' in rule and not (isinstance(rule['after'], list) and rule['after']
                                        and all(isinstance(k, str) for k in rule['after'])):
                raise ValueError('after must be a nonempty list of bet IDs')
        self._contract = value

    def __init__(self):
        self.contract = {}
        self.blocked = {}
        self.origins = {}
        self.failure = None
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

    def stake(self, subject, bet, state=None):
        active = bet.copy()
        self.origins[id(active)] = {'state': state, 'bet': bet}
        if bet.get('async'):
            self.flight.append((subject, active))
        else:
            self.pending[subject] = active

    def drop(self):
        """Withdraw every open bet unscored."""
        self.pending.clear()
        self.flight.clear()
        self.origins.clear()

    def settle(self, subject, bet, state):
        """(done, result). A void bet is done without a result."""
        if bet.get('void') and holds(state, bet['void']):
            self.origins.pop(id(bet), None)
            return True, None
        if bet.get('until') and holds(state, bet['until']):
            bet['within'] = 1
        bet['within'] -= 1
        kept = holds(state, bet['expect'])
        tolerance = self.contract.get('reach_m')
        target = reach_target(bet['act']) if tolerance is not None else None
        if target is not None:
            status = look(state, 'nav.status')
            tag = bet['act'].get('tag')
            terminal = tag and status in (f'ok:{tag}', f'unreached:{tag}')
            error = reach_error(state, target)
            reached = error is not None and error <= tolerance
            if (terminal and (not reached or status == f'unreached:{tag}')) or (not bet['within'] and not reached):
                result = self.mark(subject, bet, False, force=True)
                result['reach'] = {'act': bet['act'], 'error_m': error, 'tolerance_m': tolerance}
                return True, result
            kept = kept and reached and (not tag or status == f'ok:{tag}')
        if bet['within'] and kept == bool(bet.get('hold')):  # `hold` needs every step, others any one
            return False, None
        return True, self.mark(subject, bet, kept)

    def mark(self, subject, bet, kept, force=False):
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
        origin = self.origins.pop(id(bet), None)
        self.last[subject] = {'id': bet['id'], 'expect': bet['expect'], 'kept': kept}
        if (alarm or force) and not self.alarm:
            self.failure = origin
            self.trigger = self.last[subject]
        self.alarm |= alarm or force
        return self.last[subject]

    def forfeit(self, subject):
        """A steered bet that the body no longer proposes is missed at once: nothing steers it now."""
        self.mark(subject, self.pending.pop(subject), False)['dropped'] = True
        return self.last[subject]

    def permitted(self, state, key, act, settled):
        """Check each matching world rule against this observation, never a cached success."""
        for rule in self.contract.get('preconditions', []):
            if not holds({'id': key, 'act': act, 'state': state}, rule['when']):
                continue
            if ('after' in rule and settled not in rule['after']) or not holds(state, rule.get('needs', {})):
                self.blocked[key] = {'rule': rule, 'settled': settled}
                return False
        return True

    def choose(self, state, proposals, settled=None):
        self.blocked = {}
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
                if not self.permitted(state, key, p['act'], settled):
                    continue
                best = value
                winner = dict(p, id=key, within=within)
        return winner

    def tick(self, state, propose):
        subject = state.get('subject', '')
        self.alarm = False
        self.failure = None
        self.blocked = {}
        results = self.land(state)
        result = self.observe(subject, state)
        settled = result['id'] if result and result['kept'] else None
        results += [result] if result else []
        bet = steer = None
        held = self.pending.get(subject)
        if not held or held.get('steer'):
            proposals = propose(state)
            if held and proposals is not None:
                update = proposals.get(held['id'])
                if not update or not self.permitted(state, held['id'], update['act'], settled):
                    results.append(self.forfeit(subject))
                    held = None
        result = next((r for r in results if not r['kept']), results[-1] if results else None)
        if self.alarm:
            result = self.trigger
        wake = 'miss' if self.alarm else None
        if held:
            if held.get('steer'):  # same bet, fresh action
                steer = ((proposals or {}).get(held['id']) or {}).get('act')
        elif proposals is not None:  # null means the job is done
            refused = self.blocked
            bet = self.choose(state, proposals, settled)
            self.blocked.update(refused)
            if bet:
                self.stake(subject, bet, state)
            elif not wake:
                wake = 'blocked' if self.blocked else 'empty'
        step = {'state': state, 'result': result, 'bet': bet, 'steer': steer, 'wake': wake}
        if self.contract.get('preconditions'):
            step['settled'] = settled
            if self.blocked:
                step['blocked'] = self.blocked
        return dict(step, results=results) if len(results) > 1 else step

    def replay(self, events):
        for line in events:
            event = json.loads(line)
            if event['name'] == 'run.started':  # nobody saw how the open bets ended
                self.drop()
                self.contract = {}
            if event['name'] == 'world.contract':
                self.contract = event['payload']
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
                self.stake(subject, step['bet'], step['state'])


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
