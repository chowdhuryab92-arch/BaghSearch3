#include "bagh.h"
#include "bangla.h"
#include <ctype.h>
#include <time.h>
/* বাংলা টোকেনাইজার + Banglish অভিধান + স্টেমার + TF-IDF — সবই নিজস্ব C কোড */
typedef struct { char k[40], v[80]; } Map;
static Map MP[600]; static int NM=-1;
static void load_map(void){
  NM=0; FILE *f=fopen("banglish_map.txt","r"); if(!f) return;
  char l[200];
  while(NM<600&&fgets(l,sizeof l,f)){
    l[strcspn(l,"\r\n")]=0; char *t=strchr(l,'\t');
    if(!t||l[0]=='#') continue;
    *t++=0; snprintf(MP[NM].k,sizeof MP[NM].k,"%s",l); snprintf(MP[NM].v,sizeof MP[NM].v,"%s",t); NM++;
  }
  fclose(f);
}
static const char *lookup(const char *w){ if(NM<0) load_map(); for(int i=0;i<NM;i++) if(!strcmp(MP[i].k,w)) return MP[i].v; return NULL; }
/* স্টেমিং: নতুন নিয়ম-ভিত্তিক স্টেমার (bangla_stemmer.c) — C/Python/JS তিনেই একই নিয়ম */
static void stem(char *w){ char *s=stem_word(w); snprintf(w,MAX_TERM,"%s",s); free(s); }
/* সেপারেটর: ASCII বিরামচিহ্ন/স্পেস এবং বাংলা দাঁড়ি (। ॥) */
#define SEP(p) (((p)[0]<0x80&&!isalnum((p)[0]))||((p)[0]==0xE0&&(p)[1]==0xA5&&((p)[2]==0xA4||(p)[2]==0xA5)))
/* query → টোকেন: ছোট হাতের অক্ষর → Banglish হলে বাংলা → স্টেম। shown = স্টেম ছাড়া রূপান্তরিত query */
static int query_terms(const char *q,char t[][MAX_TERM],char *shown,size_t sl){
  const unsigned char *p=(const unsigned char*)q; int nt=0; size_t sp=0; if(shown) shown[0]=0;
  while(*p&&nt<MAX_TERMS){
    while(*p&&SEP(p)) p+=(*p==0xE0)?3:1;
    if(!*p) break;
    char w[MAX_TERM]; int n=0;
    while(*p&&!SEP(p)){ if(n<MAX_TERM-1) w[n++]=(*p<0x80)?(char)tolower(*p):(char)*p; p++; }
    w[n]=0;
    const char *m=lookup(w); if(m) snprintf(w,sizeof w,"%s",m);
    if(shown){ size_t l=strlen(w); if(sp+l+2<sl){ if(sp) shown[sp++]=' '; memcpy(shown+sp,w,l); sp+=l; shown[sp]=0; } }
    stem(w); snprintf(t[nt++],MAX_TERM,"%s",w);
  }
  return nt;
}
static int cont(char c){ return ((unsigned char)c&0xC0)==0x80; }
static int count(const char *h,const char *n){
  int c=0; size_t l=strlen(n); if(!l) return 0;
  for(const char *p=h;(p=strcasestr(p,n));p+=l) c++;
  return c;
}
static int cmp(const void *a,const void *b){ double d=((Hit*)b)->score-((Hit*)a)->score; return (d>0)-(d<0); }
static double ln(double x){ /* নিজস্ব ln — libm লাগে না */
  int k=0; while(x>2){ x/=2; k++; } while(x<0.5){ x*=2; k--; }
  double y=(x-1)/(x+1),y2=y*y,s=0,t=y; for(int n=1;n<40;n+=2){ s+=t/n; t*=y2; }
  return 2*s+k*0.6931471805599453;
}
/* TF-IDF: tf = কনটেন্টে গণনা + শিরোনামে গণনা×৩; স্কোর = (1+ln tf) × idf; idf = ln((N+1)/(df+1))+1।
   যত বেশি query-শব্দ মেলে তত বেশি গুণক (hit/nt)। substring মিল, তাই "বাংলাদেশের" ধরলে "বাংলাদেশ" খুঁজেও পাওয়া যায় */
int search_run(const DB *db,const char *q,Hit *out){
  char t[MAX_TERMS][MAX_TERM]; int nt=query_terms(q,t,NULL,0),N=db->n;
  if(!nt||!N) return 0;
  int *tf=calloc((size_t)N*nt,sizeof(int)),df[MAX_TERMS]={0};
  for(int i=0;i<N;i++) for(int k=0;k<nt;k++){
    int v=count(db->p[i].content,t[k])+3*count(db->p[i].title,t[k]); tf[i*nt+k]=v; if(v) df[k]++;
  }
  Hit *all=malloc(sizeof(Hit)*N); int m=0;
  for(int i=0;i<N;i++){
    double s=0; int hit=0;
    for(int k=0;k<nt;k++){ int v=tf[i*nt+k]; if(!v) continue; hit++; s+=(1+ln(v))*(ln((N+1.0)/(df[k]+1))+1); }
    if(hit){ all[m].idx=i; all[m].score=s*hit/nt; m++; }
  }
  qsort(all,m,sizeof(Hit),cmp);
  if(m>MAX_RESULTS) m=MAX_RESULTS;
  memcpy(out,all,sizeof(Hit)*m); free(all); free(tf); return m;
}
static void esc(const char *s){ for(;*s;s++){ unsigned char c=*s;
  if(c=='"'||c=='\\'){ putchar('\\'); putchar(c); } else if(c<0x20) putchar(' '); else putchar(c); } }
static void snippet(const char *c,const char *term,char *o){
  const char *p=strcasestr(c,term); if(!p) p=c;
  const char *s=(p-c>60)?p-60:c; while(s<p&&cont(*s)) s++;
  size_t n=strlen(s); if(n>240) n=240; while(n>0&&cont(s[n])) n--;
  memcpy(o,s,n); o[n]=0;
}
void search_json(const DB *db,const char *q){
  struct timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a);
  Hit h[MAX_RESULTS]; int n=search_run(db,q,h);
  char t[MAX_TERMS][MAX_TERM],shown[512]; int nt=query_terms(q,t,shown,sizeof shown);
  clock_gettime(CLOCK_MONOTONIC,&b);
  double ms=(b.tv_sec-a.tv_sec)*1e3+(b.tv_nsec-a.tv_nsec)/1e6;
  printf("{\"engine\":\"C\",\"query\":\""); esc(q); printf("\",\"translated\":\""); esc(shown);
  printf("\",\"count\":%d,\"ms\":%.2f,\"results\":[",n,ms);
  for(int i=0;i<n&&nt>0;i++){ Page *p=&db->p[h[i].idx]; char sn[300]; snippet(p->content,t[0],sn);
    printf("%s{\"url\":\"",i?",":""); esc(p->url); printf("\",\"title\":\""); esc(p->title);
    printf("\",\"snippet\":\""); esc(sn); printf("\",\"score\":%.2f}",h[i].score); }
  printf("]}\n");
}
