#define _GNU_SOURCE
#include "bangla.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
/* ব্যবহার: ./build_c [bagh_index.db] [bagh_index.bin] — ক্রলারের খাতা (url\ttitle\tcontent) → বাইনারি ইনভার্টেড ইনডেক্স */
int main(int c,char **v){
  const char *in=c>1?v[1]:"bagh_index.db",*out=c>2?v[2]:"bagh_index.bin";
  FILE *f=fopen(in,"r"); if(!f){ fprintf(stderr,"পড়া যায়নি: %s\n",in); return 1; }
  struct timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a);
  BaghIndex *ix=index_new(); char *line=NULL; size_t cap=0;
  while(getline(&line,&cap,f)>0){ char *t1=strchr(line,'\t'); if(!t1) continue; *t1++=0;
    char *t2=strchr(t1,'\t'); if(!t2) continue; *t2++=0; t2[strcspn(t2,"\r\n")]=0; index_add_document(ix,line,t1,t2); }
  free(line); fclose(f);
  if(!index_save(ix,out)){ fprintf(stderr,"সেভ হয়নি: %s\n",out); return 1; }
  clock_gettime(CLOCK_MONOTONIC,&b);
  printf("✅ %d পেজ, %d শব্দ → %s (%.1f ms)\n",ix->nd,ix->nterms,out,(double)(b.tv_sec-a.tv_sec)*1e3+(double)(b.tv_nsec-a.tv_nsec)/1e6);
  index_free(ix); return 0; }
