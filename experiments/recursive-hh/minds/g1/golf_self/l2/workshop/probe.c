#include "me.h"
#include <unistd.h>
static int md;
#define LOGX md
#include "/tmp/l2/log.h"
void tick(Me *me){ const float*x=me->x; float*a=me->a; for(int i=0;i<=W_lately;i++) a[i]=me->V[i]; md=((int)(me->t/10.24))%8; int clr=md&1, d=md>>1; 
 if(clr){ for(int i=W_height;i<=W_pace;i++) a[i]=0; for(int i=W_ball_d;i<=W_lately;i++) a[i]=0; }
 float gx=d==0?2:d==1?-2:0, gy=d==2?1.4f:d==3?-1.4f:0; a[G_vel_x]=gx;a[G_vel_y]=gy;a[G_spin_z]=0;a[W_vel_x]=a[W_vel_y]=a[W_spin_z]=1; dlog(me); }
