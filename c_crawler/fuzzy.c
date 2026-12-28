/* fuzzy.c — Phase 7.2: Levenshtein (কোডপয়েন্ট-ভিত্তিক, early-exit) + ইনডেক্সের শব্দভান্ডারে কাছের শব্দ খোঁজা + প্রিফিক্স সাজেস্ট */
#include "bangla.h"
#include <stdlib.h>
#include <string.h>
#define MAXCP 96
static int to_cp(const char *s,unsigned *o,int max){
  const unsigned char *p=(const unsigned char*)s; int n=0;
  while(*p&&n<max){ size_t l=utf8_char_len(*p); unsigned cp;
    for(size_t i=1;i<l;i++) if(!p[i]){ l=i; break; }
    if(l==1) cp=p[0];
    else if(l==2) cp=((p[0]&0x1Fu)<<6)|(p[1]&0x3Fu);
    else if(l==3) cp=((p[0]&0x0Fu)<<12)|((p[1]&0x3Fu)<<6)|(p[2]&0x3Fu);
    else cp=((p[0]&0x07u)<<18)|((p[1]&0x3Fu)<<12)|((p[2]&0x3Fu)<<6)|(p[3]&0x3Fu);
    o[n++]=cp; p+=l; }
  return n; }
int bn_edit_distance(const char *a,const char *b,int maxd){
  unsigned A[MAXCP],B[MAXCP]; int la=to_cp(a,A,MAXCP),lb=to_cp(b,B,MAXCP);
  if(la>=MAXCP||lb>=MAXCP) return maxd+1;
  if(la-lb>maxd||lb-la>maxd) return maxd+1;
  int r0[MAXCP+1],r1[MAXCP+1],*prev=r0,*cur=r1;
  for(int j=0;j<=lb;j++) prev[j]=j;
  for(int i=1;i<=la;i++){ cur[0]=i; int mn=i;
    for(int j=1;j<=lb;j++){ int v=prev[j]+1, w=cur[j-1]+1, x=prev[j-1]+(A[i-1]!=B[j-1]);
      if(w<v){ v=w; }
      if(x<v){ v=x; }
      cur[j]=v; if(v<mn){ mn=v; } }
    if(mn>maxd) return maxd+1;                      /* এই সারির সবই maxd ছাড়িয়ে — থেমে যাও */
    int *t=prev; prev=cur; cur=t; }
  return prev[lb]; }
int fuzzy_limit(const char *term){ size_t n=utf8_count_codepoints(term); return n<=2?0:n<=5?1:2; }
int index_df(const BaghIndex *ix,const char *term){
  unsigned long h=5381; for(const unsigned char *p=(const unsigned char*)term;*p;p++) h=h*33+*p;   /* bagh_index.c-র djb2 ও probe-এর হুবহু একই */
  unsigned long m=(unsigned long)ix->cap-1,i=h&m;
  while(ix->t[i].term&&strcmp(ix->t[i].term,term)) i=(i+1)&m;
  return ix->t[i].term?ix->t[i].n:0; }
/* out[] সাজানো রাখি: কম দূরত্ব → বেশি df → বর্ণানুক্রম */
static int better(const FuzzyHit *a,const FuzzyHit *b){
  if(a->dist!=b->dist) return a->dist<b->dist;
  if(a->df!=b->df) return a->df>b->df;
  return strcmp(a->term,b->term)<0; }
static void put(FuzzyHit *out,int *n,int max,FuzzyHit h){
  int i=*n; if(i==max){ if(!better(&h,&out[max-1])) return; i=max-1; } else (*n)++;
  while(i>0&&better(&h,&out[i-1])){ out[i]=out[i-1]; i--; }
  out[i]=h; }
int index_fuzzy(const BaghIndex *ix,const char *term,int maxd,FuzzyHit *out,int max){
  int n=0; if(maxd<=0||max<=0) return 0; size_t lt=utf8_count_codepoints(term);
  for(int i=0;i<ix->cap;i++){ const Term *x=&ix->t[i]; if(!x->term) continue;
    size_t lx=utf8_count_codepoints(x->term); if(lx>lt+(size_t)maxd||lt>lx+(size_t)maxd) continue;   /* দৈর্ঘ্য-ছাঁকনি */
    int d=bn_edit_distance(term,x->term,maxd); if(d>maxd) continue;
    put(out,&n,max,(FuzzyHit){x->term,d,x->n}); }
  return n; }
int index_suggest(const BaghIndex *ix,const char *prefix,FuzzyHit *out,int max){
  int n=0; size_t l=strlen(prefix); if(!l||max<=0) return 0;
  for(int i=0;i<ix->cap;i++){ const Term *x=&ix->t[i];
    if(x->term&&!strncmp(x->term,prefix,l)) put(out,&n,max,(FuzzyHit){x->term,0,x->n}); }
  return n; }
