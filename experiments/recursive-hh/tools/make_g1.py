"""Strip the menagerie G1 to what the physics needs: no meshes, feet-only contacts.
usage: make_g1.py menagerie/unitree_g1/g1.xml assets/g1_feet.xml"""
import sys, xml.etree.ElementTree as ET
src, dst = sys.argv[1:3]
t = ET.parse(src); r = t.getroot()
r.set('model', 'g1_feet')
for c in r.findall('compiler'): c.attrib.pop('meshdir', None)
def feet(g): return g.get('class') == 'foot'
def strip(b):
    for j in list(b.findall('joint')):          # arms hold still: weld them
        if any(k in j.get('name') for k in ('shoulder', 'elbow', 'wrist')): b.remove(j)
    for g in list(b.findall('geom')):
        if not feet(g): b.remove(g)
    for c in b.findall('body'): strip(c)
wb = r.find('worldbody')
for b in wb.findall('body'): strip(b)
a = r.find('asset')
if a is not None: r.remove(a)
for tag in ('contact', 'sensor'):
    for e in r.findall(tag): r.remove(e)
for d in r.iter('default'):          # no materials/meshes left to refer to
    for g in d.findall('geom'): g.attrib.pop('material', None)
act = r.find('actuator')
for p in list(act):
    if any(k in p.get('name') for k in ('shoulder', 'elbow', 'wrist')): act.remove(p)
for k in r.iter('key'):
    for a_ in ('qpos', 'ctrl'):
        if k.get(a_): k.set(a_, ' '.join(k.get(a_).split()[:22 if a_ == 'qpos' else 15]))
KP = dict(hip_pitch=150, hip_roll=150, hip_yaw=100, knee=200, ankle=80, waist=200, shoulder=60, elbow=60, wrist=20)
KD = dict(hip_pitch=4, hip_roll=4, hip_yaw=3, knee=5, ankle=2.5, waist=5, shoulder=2, elbow=2, wrist=1)
for p in r.find('actuator'):
    k = next(k for k in KP if k in p.get('name'))
    p.set('kp', str(KP[k])); p.set('kv', str(KD[k])); p.set('dampratio', '0')
for d in r.iter('default'):
    for p in d.findall('position'): p.attrib.pop('dampratio', None); p.set('kp', '100')
for p in r.find('actuator'): p.attrib.pop('dampratio')
opt = r.find('option'); opt.set('timestep', '0.002'); opt.set('iterations', '10'); opt.set('ls_iterations', '10')
ET.SubElement(wb, 'geom', name='floor', type='plane', size='0 0 0.05')
ET.indent(t); t.write(dst)
