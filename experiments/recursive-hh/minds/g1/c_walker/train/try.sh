# try.sh PT NAME [DEFS] : make a ladder /tmp/NAME.cfg with this policy
cd /home/user/hypothesis-harness/experiments/recursive-hh
[ -d /tmp/$2 ] || cp -r models/g1_w977 /tmp/$2
/home/user/venv/bin/python /tmp/w/export.py /tmp/w/$1.pt /tmp/$2/l0/w977.c "$3"
sed "s#models/g1_w977#/tmp/$2#" ladders/g1_w977.cfg > /tmp/$2.cfg
