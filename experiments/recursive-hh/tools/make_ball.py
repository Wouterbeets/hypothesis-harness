"""Adds a football and solid shoes to the feet-only G1.  make_ball.py assets/g1_feet.xml assets/g1_ball.xml
The shoe boxes touch only the ball, so standing and walking are exactly what they were."""
import sys, re
s = open(sys.argv[1]).read()
for side in ('left', 'right'):
    s = s.replace(f'<site name="{side}_foot" />', f'<site name="{side}_foot" />\n                  <geom name="{side}_shoe" type="box" pos="0.035 0 0.01" size="0.095 0.035 0.04" contype="2" conaffinity="0" mass="0" group="3" friction="0.4 0.005 0.0001" />', 1)
s = s.replace('<geom name="floor" type="plane" size="0 0 0.05" />', '''<geom name="floor" type="plane" size="0 0 0.05" contype="5" />
    <body name="ball" pos="1 0 0.11">
      <freejoint name="ball" />
      <geom name="ball" type="sphere" size="0.11" mass="0.43" contype="0" conaffinity="6" condim="6" friction="0.7 0.005 0.003" priority="2" />
    </body>''', 1)
s = re.sub(r'(<key name="stand" qpos="[^"]*)"', r'\1 1 0 0.11 1 0 0 0"', s).replace('model="g1_feet"', 'model="g1_ball"')
assert s.count('_shoe"') == 2 and 'name="ball"' in s
open(sys.argv[2], 'w').write(s)
