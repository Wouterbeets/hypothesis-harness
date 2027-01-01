// onto rest
/* 4 s random commands, same for every variant */
static unsigned s; static float c[3]; static double nx=-1;
static float u(){s=s*1103515245u+12345u;return ((s>>12)&0xffff)/65535.f;}
void tick(Me *me){
  if(!s)s=(unsigned)(fabs(me->qpos[0])*1e6)+7;
  if(me->t>nx){nx=me->t+1;float m=getenv("VM")?atof(getenv("VM")):2.67;int k=u()*6;c[0]=(2*u()-1)*m;c[1]=(2*u()-1)*1.67;c[2]=2*u()-1;
    if(k==0)c[0]=c[1]=c[2]=0;if(k==1)c[1]=c[2]=0,c[0]=m;if(k==2)c[2]=0;if(k==3)c[1]=0;}
  for(int i=0;i<2*me->nv;i++)me->a[i]=0;
  int g[3]={G_vel_x,G_vel_y,G_spin_z};for(int i=0;i<3;i++)me->a[g[i]]=c[i],me->a[g[i]+me->nv]=1;
  me->a[W_height]=me->a[W_lean_x]=me->a[W_lean_y]=me->a[W_com_x]=me->a[W_com_y]=me->a[W_goal_x]=me->a[W_goal_y]=me->a[W_goal_yaw]=me->a[W_down]=me->a[W_pace]=1;me->a[G_pace]=5; for(int j=0;j<15;j++)me->a[W_q_l_hip_pitch+j]=.03;
}
