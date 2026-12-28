#define _GNU_SOURCE
#include "bangla.h"
#include "bagh.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
/* ব্যবহার:  ./search_c "query" [all|news|wiki|video|image|web]  → JSON (Phase 7: ফাজি সংশোধন, ফোনেটিক, ক্যাটাগরি, BM25)
             ./search_c --suggest "প্রিফিক্স"                   → অটো-সাজেস্ট JSON
             ./search_c --stem শব্দ...                           → স্টেম (ডিবাগ/টেস্ট)
             ./search_c --phon banglish...                       → নিয়ম-ভিত্তিক Banglish→বাংলা (ডিবাগ/টেস্ট) */
#define MAXQ 8
#define MAXRES 1000   /* v32: ফলাফলের ঊর্ধ্বসীমা ১০০ → ১০০০ */
#define HITS 5000
static char *MK[5000],*MV[5000]; static int NM;
static void load_map(void){ FILE *f=fopen("banglish_map.txt","r"); if(!f) return; char l[256];
  while(NM<5000&&fgets(l,sizeof l,f)){ l[strcspn(l,"\r\n")]=0; char *t=strchr(l,'\t'); if(!t||l[0]=='#') continue; *t++=0; MK[NM]=strdup(l); MV[NM]=strdup(t); NM++; }
  fclose(f); }
static const char *lookup_map(const char *w){ for(int i=0;i<NM;i++) if(!strcmp(MK[i],w)) return MV[i]; return NULL; }
static int latin_word(const char *s){ int a=0; for(;*s;s++){ if((unsigned char)*s>=128) return 0; if(isalpha((unsigned char)*s)) a=1; } return a; }
static void escn(const char *s,size_t n){ for(size_t i=0;i<n;i++){ unsigned char c=(unsigned char)s[i];
  if(c=='"'||c=='\\'){ putchar('\\'); putchar(c); } else if(c<0x20) putchar(' '); else putchar(c); } }
static void escs(const char *s){ escn(s,strlen(s)); }

/* ── ৭.৪ ক্যাটাগরি: URL দেখে (ফ্রন্টএন্ডের catOf-এর সাথে মিল) ── */
static const char *NEWSH[]={"prothomalo","kalerkantho","bdnews24","jugantor","ittefaq","samakal","banglanews24","dhakapost","tbsnews",
  "dailyinqilab","risingbd","bd-pratidin","ajkalerkantho","jaijaidinbd","manobkantha","news","khobor",NULL};
static const char *category_of(const char *url){
  char u[1024]; size_t n=strlen(url); if(n>=sizeof u) n=sizeof u-1;
  for(size_t i=0;i<n;i++){ u[i]=(char)tolower((unsigned char)url[i]); }
  u[n]=0;
  char *q=strpbrk(u,"?#"); size_t e=q?(size_t)(q-u):n;
  static const char *IMG[]={".jpg",".jpeg",".png",".gif",".webp",".svg",NULL};
  for(int i=0;IMG[i];i++){ size_t l=strlen(IMG[i]); if(e>=l&&!strncmp(u+e-l,IMG[i],l)) return "image"; }
  if(strstr(u,"wikipedia.org")||strstr(u,"wikimedia.org")) return "wiki";
  if(strstr(u,"youtube.com")||strstr(u,"youtu.be")||strstr(u,"vimeo.com")||strstr(u,"dailymotion.com")) return "video";
  for(int i=0;NEWSH[i];i++){ if(strstr(u,NEWSH[i])) return "news"; }
  return "web"; }
static int valid_cat(const char *c){ return !strcmp(c,"all")||!strcmp(c,"news")||!strcmp(c,"wiki")||!strcmp(c,"video")||!strcmp(c,"image")||!strcmp(c,"web"); }

static int run(const BaghIndex *ix,char **t,int nt,const char *cat,SearchHit *out,int *n_all){
  SearchHit *tmp=malloc(sizeof *tmp*HITS); int m=index_search(ix,t,nt,tmp,HITS),k=0; *n_all=m;
  for(int i=0;i<m&&k<MAXRES;i++){ if(strcmp(cat,"all")&&strcmp(category_of(ix->d[tmp[i].doc].url),cat)) continue; out[k++]=tmp[i]; }
  free(tmp); return k; }

static int do_suggest(const BaghIndex *ix,const char *in){
  const char *sp=strrchr(in,' '); const char *w=sp?sp+1:in; char *lo=strdup(w);       /* শেষ শব্দটাই সম্পূর্ণ করি */
  for(char *p=lo;*p;p++) if((unsigned char)*p<128) *p=(char)tolower((unsigned char)*p);
  const char *m=lookup_map(lo); char *ph=NULL;
  if(m) ph=strdup(m); else if(latin_word(lo)) ph=phonetic_bn(lo); else ph=strdup(lo);
  char *pre=bn_normalize(ph); FuzzyHit h[10]; int n=index_suggest(ix,pre,h,10);
  if(!n){ int d=fuzzy_limit(pre); if(d) n=index_fuzzy(ix,pre,d,h,10); }                /* ট্রাইতে না পেলে ফাজি ফলব্যাক */
  printf("{\"prefix\":\""); escs(pre); printf("\",\"suggestions\":[");
  for(int i=0;i<n;i++){ printf("%s\"",i?",":""); escs(h[i].term); putchar('"'); }
  printf("]}\n"); free(lo); free(ph); free(pre); return 0; }

int main(int argc,char **argv){
  if(argc>2&&!strcmp(argv[1],"--stem")){ for(int i=2;i<argc;i++){ char *s=stem_word(argv[i]); puts(s); free(s); } return 0; }
  if(argc>2&&!strcmp(argv[1],"--phon")){ for(int i=2;i<argc;i++){ char *s=phonetic_bn(argv[i]); puts(s); free(s); } return 0; }   /* ফোনেটিক নিয়মের ডিবাগ */
  if(argc<2){ fprintf(stderr,"ব্যবহার: %s \"শব্দ\" [ক্যাটাগরি]\n",argv[0]); return 1; }
  const char *bin=getenv("BAGH_BIN")?getenv("BAGH_BIN"):"bagh_index.bin";
  BaghIndex *ix=index_load(bin); if(!ix){ fprintf(stderr,"ইনডেক্স লোড হয়নি: %s (আগে ./build_c চালাও)\n",bin); return 1; }
  load_map();
  if(argc>=2&&!strcmp(argv[1],"--suggest")) return do_suggest(ix,argc>2?argv[2]:"");
  const char *cat=(argc>2&&valid_cat(argv[2]))?argv[2]:"all";
  struct timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a);

  Tokens raw=tokenize(argv[1],0); int nq=raw.n>MAXQ?MAXQ:raw.n,phon=0;
  char shown[512]="",*mapped[MAXQ],*stem[MAXQ]; int use[MAXQ],nuse=0;
  for(int i=0;i<nq;i++){
    const char *m=lookup_map(raw.v[i]); char *src;
    if(m) src=strdup(m);                                                               /* অভিধান */
    else if(latin_word(raw.v[i])&&!index_df(ix,raw.v[i])){ src=phonetic_bn(raw.v[i]); phon=1; }   /* ৭.৩ ফোনেটিক (ইংরেজি শব্দ ইনডেক্সে থাকলে ছোঁয়া হয় না) */
    else src=strdup(raw.v[i]);
    mapped[i]=bn_normalize(src); free(src);
    size_t l=strlen(shown); snprintf(shown+l,sizeof shown-l,"%s%s",l?" ":"",mapped[i]);
    stem[i]=stem_word(mapped[i]); use[i]=!is_stopword(mapped[i]); nuse+=use[i]; }
  if(!nuse){ for(int i=0;i<nq;i++) use[i]=1; nuse=nq; }                                /* সবই স্টপওয়ার্ড হলে ফলব্যাক */

  char *tl[MAXQ]; int nt=0; for(int i=0;i<nq;i++) if(use[i]) tl[nt++]=stem[i];
  SearchHit h[MAXRES]; int n_all=0,n=run(ix,tl,nt,cat,h,&n_all);

  /* ৭.২ ফাজি: অজানা শব্দের কাছের শব্দ খুঁজি */
  char *fixed[MAXQ]={0}; int nfix=0,unknown=0; FuzzyHit fh[3];
  for(int i=0;i<nq;i++) if(use[i]&&!index_df(ix,stem[i])){ unknown++;
    int d=fuzzy_limit(stem[i]); if(d&&index_fuzzy(ix,stem[i],d,fh,1)){ fixed[i]=strdup(fh[0].term); nfix++; } }
  char corrected[512]="",fixed_q[512]=""; const char *dym[8]; int ndym=0; char *dymbuf[8]={0};
  if(nfix){ for(int i=0;i<nq;i++){ size_t l=strlen(fixed_q); snprintf(fixed_q+l,sizeof fixed_q-l,"%s%s",l?" ":"",fixed[i]?fixed[i]:mapped[i]); } }
  if(n_all==0&&nfix){                                                                   /* ধাপ ২: সংশোধিত query দিয়ে আবার */
    char *t2[MAXQ]; int k=0; for(int i=0;i<nq;i++) if(use[i]) t2[k++]=fixed[i]?fixed[i]:stem[i];
    int n2_all=0,n2=run(ix,t2,k,cat,h,&n2_all);
    if(n2_all>0){ n=n2; n_all=n2_all; snprintf(corrected,sizeof corrected,"%s",fixed_q); memcpy(tl,t2,sizeof(char*)*(size_t)k); nt=k; } }
  if(n_all>0&&!corrected[0]&&nfix) dym[ndym++]=fixed_q;                                 /* ফলাফল আছে, তবু একটা শব্দ অজানা → শুধু পরামর্শ */
  if(n_all==0&&!corrected[0]){                                                          /* ধাপ ৪: কিছুই না → কাছাকাছি শব্দের তালিকা */
    for(int i=0;i<nq&&ndym<5;i++) if(use[i]&&!index_df(ix,stem[i])){ int d=fuzzy_limit(stem[i]); if(!d) continue; if(d<3) d++;
      FuzzyHit sg[3]; int c=index_fuzzy(ix,stem[i],d,sg,3);
      for(int j=0;j<c&&ndym<5;j++){ int dup=0; for(int q=0;q<ndym;q++) if(!strcmp(dym[q],sg[j].term)) dup=1; if(!dup){ dymbuf[ndym]=strdup(sg[j].term); dym[ndym]=dymbuf[ndym]; ndym++; } } } }

  utf8_trim(shown); utf8_trim(fixed_q); utf8_trim(corrected);
  clock_gettime(CLOCK_MONOTONIC,&b); double ms=(double)(b.tv_sec-a.tv_sec)*1e3+(double)(b.tv_nsec-a.tv_nsec)/1e6;
  printf("{\"engine\":\"C\",\"query\":\""); escs(argv[1]); printf("\",\"translated\":\""); escs(shown);
  printf("\",\"category\":\"%s\",\"phonetic\":%s,\"corrected\":",cat,phon?"true":"false");
  if(corrected[0]){ putchar('"'); escs(corrected); putchar('"'); } else printf("null");
  printf(",\"did_you_mean\":"); if(ndym){ putchar('['); for(int i=0;i<ndym;i++){ printf("%s\"",i?",":""); escs(dym[i]); putchar('"'); } putchar(']'); } else printf("null");
  printf(",\"count\":%d,\"ms\":%.2f,\"results\":[",n,ms);
  for(int i=0;i<n;i++){ const Doc *d=&ix->d[h[i].doc]; const char *p=nt?strcasestr(d->text,tl[0]):NULL; if(!p) p=d->text;
    const char *s=(p-d->text>60)?p-60:d->text; while(s<p&&((unsigned char)*s&0xC0)==0x80) s++;
    size_t len=strlen(s); if(len>240){ len=240; while(len>0&&((unsigned char)s[len]&0xC0)==0x80) len--; }
    printf("%s{\"url\":\"",i?",":""); escs(d->url); printf("\",\"title\":\""); escs(d->title);
    printf("\",\"snippet\":\""); escn(s,len); printf("\",\"category\":\"%s\",\"score\":%.2f}",category_of(d->url),h[i].score); }
  printf("]}\n"); return 0; }
