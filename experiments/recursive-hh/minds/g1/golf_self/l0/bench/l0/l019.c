// onto champ
#include <unistd.h>
#include "/tmp/l0/tr.h"
void tick(Me *me){const float*x=me->x;float*a=me->a;trace(me);
  a[A_l_ankle_pitch]+=-.25f*x[X_last_l_ankle_pitch]; a[A_r_ankle_pitch]+=-.25f*x[X_last_r_ankle_pitch];
  a[A_waist_pitch]+=-.2f*x[X_lean_x]-.1f*x[X_spin_y]; a[A_waist_roll]+=-.15f*x[X_lean_y]-.07f*x[X_spin_x];}
