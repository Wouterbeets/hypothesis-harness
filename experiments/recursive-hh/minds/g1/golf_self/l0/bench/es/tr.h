static void trace(Me*me){static FILE*f;static long k;if(!f){char p[200];snprintf(p,200,"/tmp/l0/w2/trace/%d.bin",getpid());f=fopen(p,"wb");}
 if(k++%4==0){float t=me->t;fwrite(&t,4,1,f);fwrite(me->x,4,114,f);fwrite(me->V,4,128,f);float q[6]={me->qpos[0],me->qpos[1],0,0,0,0};fwrite(q,4,6,f);if(k%100==1)fflush(f);}}
