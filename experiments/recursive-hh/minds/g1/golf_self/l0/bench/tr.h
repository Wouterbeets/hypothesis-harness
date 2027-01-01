static void trace(Me*me){static FILE*f;static long k;if(!f){char p[200];snprintf(p,200,"/tmp/l0/trace/%d.bin",getpid());f=fopen(p,"wb");}
 if(k++%2==0){float t=me->t;fwrite(&t,4,1,f);fwrite(me->x,4,me->nx,f);fwrite(me->V,4,2*me->nv,f);if(k%100==1)fflush(f);}}
