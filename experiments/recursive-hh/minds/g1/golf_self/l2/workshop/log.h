/* logger: every tick one line: what I saw and what I asked (exact pose from the simulator) */
static void dlog(Me *me){ static FILE *f; if(!getenv("L2LOG"))return; if(!f){ char p[200]; snprintf(p,200,"%s_%p.bin",getenv("L2LOG"),(void*)&f); static char q[300]; snprintf(q,300,"%s_%d_%ld_%p",getenv("L2LOG"),(int)getpid(),me->n,(void*)me); f=fopen(q,"wb"); }
 float r[80]; int n=0; r[n++]=me->t; for(int i=0;i<22;i++) r[n++]=me->x[i]; for(int i=0;i<23;i++) r[n++]=me->x[X_ball_d+i];
 for(int i=0;i<7;i++) r[n++]=me->qpos[i]; r[n++]=me->qpos[22]; r[n++]=me->qpos[23]; r[n++]=me->qvel[21]; r[n++]=me->qvel[22];
 int A[]={G_vel_x,W_vel_x,G_vel_y,W_vel_y,G_spin_z,W_spin_z}; for(int i=0;i<6;i++) r[n++]=me->a[A[i]]; r[n++]=LOGX; while(n<64) r[n++]=0; fwrite(r,4,64,f); fflush(f); }
