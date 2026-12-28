#define _GNU_SOURCE
#include "bangla.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned long hash_str(const char *s){ unsigned long h=5381; int c; while((c=(unsigned char)*s++)) h=h*33+(unsigned long)c; return h; }   /* djb2 */
static Term *slot(const BaghIndex *ix,const char *t){      /* linear probe */
  unsigned long m=(unsigned long)ix->cap-1,i=hash_str(t)&m;
  while(ix->t[i].term&&strcmp(ix->t[i].term,t)) i=(i+1)&m;
  return &ix->t[i]; }
BaghIndex *index_new(void){ BaghIndex *ix=calloc(1,sizeof *ix); ix->cap=1024; ix->t=calloc((size_t)ix->cap,sizeof(Term)); return ix; }
static Term *find_or_create_term(BaghIndex *ix,const char *t){
  Term *s=slot(ix,t); if(s->term) return s;
  if((ix->nterms+1)*2>ix->cap){                              /* লোড >০.৫ হলে টেবিল দ্বিগুণ */
    Term *old=ix->t; int oc=ix->cap; ix->cap*=2; ix->t=calloc((size_t)ix->cap,sizeof(Term));
    for(int i=0;i<oc;i++) if(old[i].term) *slot(ix,old[i].term)=old[i];
    free(old); s=slot(ix,t); }
  s->term=strdup(t); ix->nterms++; return s; }
static void add_tf(Term *x,int doc,int w){
  if(x->n&&x->p[x->n-1].doc==doc){ x->p[x->n-1].tf+=w; return; }
  if(x->n==x->cap){ x->cap=x->cap?x->cap*2:2; x->p=realloc(x->p,sizeof(Posting)*(size_t)x->cap); }
  x->p[x->n++]=(Posting){doc,w}; }
int index_add_document(BaghIndex *ix,const char *url,const char *title,const char *text){
  if(ix->nd==ix->capd){ ix->capd=ix->capd?ix->capd*2:64; ix->d=realloc(ix->d,sizeof(Doc)*(size_t)ix->capd); ix->dl=realloc(ix->dl,sizeof(int)*(size_t)ix->capd); }
  int id=ix->nd++; ix->d[id]=(Doc){strdup(url),strdup(title),strdup(text)}; ix->dl[id]=0;
  for(int pass=0;pass<2;pass++){                              /* শিরোনাম ×৩, কনটেন্ট ×১ */
    Tokens t=tokenize(pass?text:title,1);
    for(int i=0;i<t.n;i++){ add_tf(find_or_create_term(ix,t.v[i]),id,pass?1:3); ix->dl[id]+=pass?1:3; }
    free_tokens(&t); }
  return id; }
static int cmp_hit(const void *a,const void *b){ double d=((const SearchHit*)b)->score-((const SearchHit*)a)->score; return (d>0)-(d<0); }
/* Phase 7.6 — BM25: idf=ln((N-df+0.5)/(df+0.5)+1), k1=1.5, b=0.75; দৈর্ঘ্য = ওজনসহ টোকেন-সংখ্যা (dl) */
#define BM_K1 1.5
#define BM_B  0.75
int index_search(const BaghIndex *ix,char **terms,int nt,SearchHit *out,int maxout){
  if(nt<=0||!ix->nd) return 0;
  double avg=0; for(int i=0;i<ix->nd;i++) avg+=ix->dl[i]; avg/=ix->nd; if(avg<=0) avg=1;
  double *sc=calloc((size_t)ix->nd,sizeof(double)); char *hit=calloc((size_t)ix->nd,1);
  for(int k=0;k<nt;k++){ const Term *x=slot(ix,terms[k]); if(!x->term) continue;
    double idf=log((ix->nd-x->n+0.5)/(x->n+0.5)+1);
    for(int i=0;i<x->n;i++){ int d=x->p[i].doc; double tf=x->p[i].tf;
      sc[d]+=idf*tf*(BM_K1+1)/(tf+BM_K1*(1-BM_B+BM_B*ix->dl[d]/avg)); hit[d]=1; } }
  SearchHit *all=malloc(sizeof(SearchHit)*(size_t)ix->nd); int m=0;
  for(int i=0;i<ix->nd;i++) if(hit[i]) all[m++]=(SearchHit){i,sc[i]};
  qsort(all,(size_t)m,sizeof *all,cmp_hit); if(m>maxout) m=maxout;
  memcpy(out,all,sizeof(SearchHit)*(size_t)m); free(all); free(sc); free(hit); return m; }
static void ws(FILE *f,const char *s){ unsigned n=(unsigned)strlen(s); fwrite(&n,4,1,f); fwrite(s,1,n,f); }
static char *rs(FILE *f){ unsigned n; if(fread(&n,4,1,f)!=1||n>(1u<<28)) return NULL;
  char *s=malloc(n+1); if(fread(s,1,n,f)!=n){ free(s); return NULL; } s[n]=0; return s; }
int index_save(const BaghIndex *ix,const char *path){
  FILE *f=fopen(path,"wb"); if(!f) return 0; unsigned u=(unsigned)ix->nd;
  fwrite("BAGH5\0\0\0",1,8,f); fwrite(&u,4,1,f);
  for(int i=0;i<ix->nd;i++){ ws(f,ix->d[i].url); ws(f,ix->d[i].title); ws(f,ix->d[i].text); }
  u=(unsigned)ix->nterms; fwrite(&u,4,1,f);
  for(int i=0;i<ix->cap;i++) if(ix->t[i].term){ const Term *x=&ix->t[i]; ws(f,x->term); u=(unsigned)x->n; fwrite(&u,4,1,f); fwrite(x->p,sizeof(Posting),(size_t)x->n,f); }
  int ok=!ferror(f); return fclose(f)==0&&ok; }
BaghIndex *index_load(const char *path){
  FILE *f=fopen(path,"rb"); if(!f) return NULL; char m[8]; unsigned nd,nt;
  if(fread(m,1,8,f)!=8||memcmp(m,"BAGH5\0\0\0",8)||fread(&nd,4,1,f)!=1||nd>(1u<<22)){ fclose(f); return NULL; }
  BaghIndex *ix=index_new(); ix->nd=ix->capd=(int)nd; ix->d=calloc(nd?nd:1,sizeof(Doc)); ix->dl=calloc(nd?nd:1,sizeof(int));
  for(unsigned i=0;i<nd;i++){ Doc *d=&ix->d[i]; d->url=rs(f); d->title=rs(f); d->text=rs(f); if(!d->url||!d->title||!d->text) goto bad; }
  if(fread(&nt,4,1,f)!=1||nt>(1u<<24)) goto bad;
  free(ix->t); ix->cap=1024; while((unsigned)ix->cap<2*nt+2) ix->cap*=2; ix->t=calloc((size_t)ix->cap,sizeof(Term));
  for(unsigned i=0;i<nt;i++){ char *w=rs(f); unsigned n; if(!w||fread(&n,4,1,f)!=1||n>nd){ free(w); goto bad; }
    Term *s=slot(ix,w); if(s->term){ free(w); goto bad; } s->term=w; s->n=s->cap=(int)n; s->p=malloc(sizeof(Posting)*(n?n:1));
    if(fread(s->p,sizeof(Posting),n,f)!=n) goto bad;
    for(unsigned j=0;j<n;j++){ if(s->p[j].doc<0||s->p[j].doc>=(int)nd) goto bad; ix->dl[s->p[j].doc]+=s->p[j].tf; }
    ix->nterms++; }
  fclose(f); return ix;
bad: fclose(f); index_free(ix); return NULL; }
void index_free(BaghIndex *ix){ if(!ix) return;
  for(int i=0;i<ix->nd;i++){ free(ix->d[i].url); free(ix->d[i].title); free(ix->d[i].text); }
  for(int i=0;i<ix->cap;i++) if(ix->t[i].term){ free(ix->t[i].term); free(ix->t[i].p); }
  free(ix->d); free(ix->dl); free(ix->t); free(ix); }
