#!/bin/sh
# sweep.sh BINARY "DEPTHS" "LIVES" "SURGERIES": runs lives in parallel, prints mean and worst survival (%)
out=$(mktemp -d)
for s in $4; do for d in $2; do for l in $3; do echo "$d $l $s"; done; done; done |
  xargs -P4 -L1 sh -c "$1"' $0 $1 $2 > '"$out"'/$0.$2.$1'
for s in $4; do for d in $2; do
  grep -h '%' "$out/$d.$s".* | sed 's/before//;s/after//' | awk -F'|' -v d="$d" -v s="$s" '
    {k=(d>=20)?substr($1,10):""; r=(d>=20)?$2" "$3:$2; n=split(r,a," "); if(!(k in c))o[++q]=k; c[k]++; N[k]=n
     for(i=1;i<=n;i++){split(a[i],b,"%"); t[k,i]+=b[1]; if(c[k]==1||b[1]<m[k,i])m[k,i]=b[1]}}
    END{for(x=1;x<=q;x++){k=o[x]; printf "depth %-3s surgery %s lives %d %s| mean",d,s,c[k],k; for(i=1;i<=N[k];i++)printf " %3d",t[k,i]/c[k]
      printf " | worst"; for(i=1;i<=N[k];i++)printf " %3d",m[k,i]; print ""}}'
done; done
