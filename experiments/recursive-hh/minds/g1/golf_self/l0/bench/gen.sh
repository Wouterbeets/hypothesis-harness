# gen.sh OUT TRACE(0/1)
{ echo '// onto walker'; echo '#include <unistd.h>'; [ "$2" = 1 ] && echo '#include "/tmp/l0/tr.h"' || echo '#define trace(m)'; [ "$2" = 1 ] && echo '#define P(n,d) ({static float v=-1e9;if(v<-1e8)v=getenv(n)?atof(getenv(n)):d;v;})' || echo '#define P(n,d) (d)'
sed -n '/^static const float WALKER_Q0/,$p' /tmp/l0/walkcore.h; cat /tmp/l0/steer.body; } > $1
