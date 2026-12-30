#!/bin/sh
# sweep.sh BINARY "DEPTHS" "LIVES" "SURGERIES" : runs in parallel, prints mean survival per shove size
out=$(mktemp -d)
for s in $4; do for d in $2; do for l in $3; do echo "$d $l $s"; done; done; done |
  xargs -P4 -L1 sh -c "$1"' $0 $1 $2 > '"$out"'/$0.$2.$1'
for s in $4; do for d in $2; do
  grep -h '%/' "$out"/$d.$s.* | awk -F'|' -v d=$d -v s=$s '{n=split($2,a," ");for(i=1;i<=n;i++){split(a[i],b,"%");t[i]+=b[1];if(NR==1||b[1]<m[i])m[i]=b[1]}split($3,c," ");ns+=c[1]}
    END{printf "levels %s surgery %s lives %d | mean%%",d,s,NR;for(i=1;i<=n;i++)printf " %3d",t[i]/NR;printf " | worst";for(i=1;i<=n;i++)printf " %3d",m[i];printf " | %d ns\n",ns/NR}'
done; done
echo "logs: $out"
