# both.sh REFLEX.c TAG SEED NRUN ladders...   ; boss against passing on, same seeds
r=$1; t=$2; s=$3; n=$4; shift 4; cd /tmp/l3/t; for k in $*; do 
LAD=ladders/golf_wishes/$k.cfg ./run.sh ${t}_$k /tmp/l3/w/one.txt $s $n 8 $r >/dev/null; echo "$k"; /home/user/venv/bin/python vm.py ${t}_$k $k
[ -d /tmp/l3/w/p${s}_$k ] || LAD=ladders/golf_wishes/$k.cfg ./run.sh p${s}_$k /tmp/l3/w/p.txt $s $n 8 /tmp/l3/t/lab2.c >/dev/null;  /home/user/venv/bin/python vm.py p${s}_$k $k | tail -1; done
