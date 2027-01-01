# site2.sh PT K NAME [extra] : a ladder /tmp/w/NAME.cfg (adapt 0 at l0) with this policy
set -e; cd /tmp/mind0/rh; [ -d /tmp/w/$3 ] || cp -r models/g1_c /tmp/w/$3
/home/user/venv/bin/python /tmp/w/export2.py /tmp/w/$1 /tmp/w/$2 /tmp/w/$3/l0/mine.c "$4"
sed "s#models/g1_c/#/tmp/w/$3/#; s#^level l0 .*#level l0 /tmp/w/$3/l0 ratio 5 cooldown 2000 adapt 0#" ladders/g1_c.cfg > /tmp/w/$3.cfg
