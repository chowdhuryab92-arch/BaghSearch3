/* BaghBot v2 — লিংক ফলো + sitemap.xml + কিউ (BFS)
   • seeds.txt-এর প্রতিটি পেজ থেকে একই-সাইটের <a href> লিংক তুলে কিউতে রাখে
   • সাইটের robots.txt একবারই পড়ে (Disallow, Crawl-delay, Sitemap), তারপর sitemap.xml-এর পেজও কিউতে নেয়
   • সীমা (env দিয়ে বদলানো যায়):  BAGH_MAX_PAGES=100000  BAGH_PER_HOST=1000  BAGH_DEPTH=8
   • আগের নিয়ম একই: robots.txt মানা, blocklist.txt ফিল্টার, প্রতি রিকোয়েস্টের পর অপেক্ষা (কমপক্ষে ৩ সেকেন্ড) */
#include "bagh.h"
#include <unistd.h>
#include <ctype.h>
#include <time.h>
#ifdef BAGH_NO_CURL
int crawl_all(const char *s,const char *d){ (void)s;(void)d; fprintf(stderr,"libcurl ছাড়া বিল্ড হয়েছে — ক্রল বন্ধ। README দেখো।\n"); return 1; }
#else
#ifdef BAGH_TEST_FETCH            /* টেস্ট মোড: নেটওয়ার্কের বদলে testsite/ ফোল্ডার থেকে পড়ে */
#define NAP(n) ((void)(n))
static char EFF[MAX_URL];
static char *get(const char *url){
  snprintf(EFF,sizeof EFF,"%s",url);
  const char *p=strstr(url,"://"); if(!p) return NULL; p+=3;
  char path[1024]; snprintf(path,sizeof path,"testsite/%s%s",p,strchr(p,'/')?"":"/index.html");
  size_t n=strlen(path); if(path[n-1]=='/') strcat(path,"index.html");
  FILE *f=fopen(path,"rb"); if(!f) return NULL;
  char *b=calloc(1,200001); size_t k=fread(b,1,200000,f); b[k]=0; fclose(f); return b;
}
#else
#include <curl/curl.h>
#define NAP(n) sleep(n)
typedef struct { char *d; size_t n; } Buf;
static size_t wr(void *p,size_t s,size_t m,void *u){ Buf *b=u; size_t k=s*m; if(b->n+k>2000000) return 0;
  b->d=realloc(b->d,b->n+k+1); memcpy(b->d+b->n,p,k); b->n+=k; b->d[b->n]=0; return k; }
static char EFF[MAX_URL];            /* রিডাইরেক্টের পরের আসল ঠিকানা */
static char *get(const char *url){
  snprintf(EFF,sizeof EFF,"%s",url);
  CURL *c=curl_easy_init(); Buf b={calloc(1,1),0};
  curl_easy_setopt(c,CURLOPT_URL,url);
  curl_easy_setopt(c,CURLOPT_USERAGENT,"BaghBot/2.0 (+https://bagh-search.edgeone.dev)");
  curl_easy_setopt(c,CURLOPT_FOLLOWLOCATION,1L); curl_easy_setopt(c,CURLOPT_TIMEOUT,15L);
  curl_easy_setopt(c,CURLOPT_FAILONERROR,1L);          /* 404/500 পেজ ইনডেক্সে ঢুকবে না */
  curl_easy_setopt(c,CURLOPT_WRITEFUNCTION,wr); curl_easy_setopt(c,CURLOPT_WRITEDATA,&b);
  CURLcode r=curl_easy_perform(c);
  { char *e=NULL; if(curl_easy_getinfo(c,CURLINFO_EFFECTIVE_URL,&e)==CURLE_OK&&e) snprintf(EFF,sizeof EFF,"%s",e); }
  curl_easy_cleanup(c);
  if(r!=CURLE_OK){ free(b.d); return NULL; } return b.d;
}
#endif

/* ── সাইট-রেকর্ড: robots.txt ও sitemap একবারই ── */
#define MAXQ 100000
#define MAXH 4096
#define MAXD 40
typedef struct { char origin[160]; char dis[MAXD][128]; int nd,delay,count,ready,nsm; time_t last; char sm[6][MAX_URL]; } Host;
typedef struct { char url[MAX_URL]; int depth; } Q;
static Host H[MAXH]; static int nH;
static Q Qu[MAXQ]; static int qn;            /* কিউ — যা-ই ঢুকেছে সবই এখানে, তাই এটাই "দেখা হয়েছে" তালিকা */
#ifdef BAGH_TEST_FETCH
#define WAIT(h) ((void)(h))
#else
static void WAIT(Host *h){ time_t n=time(NULL); if(h->last&&n<h->last+h->delay) sleep((unsigned)(h->last+h->delay-n)); }   /* প্রতি সাইটে ন্যূনতম বিরতি (≥৩ সেকেন্ড / Crawl-delay) — সাইট বদলালে অপেক্ষা নেই */
#endif
static DB *G; static int perhost=60,smcap,roam=1;     /* smcap: সাইটম্যাপ থেকে কতটা পর্যন্ত নেওয়া হবে (বাকিটা পেজের লিংকের জন্য) */

static int origin_of(const char *u,char *o,size_t n){
  const char *p=strstr(u,"://"); if(!p) return 0; p+=3; const char *s=strchr(p,'/');
  size_t k=s?(size_t)(s-u):strlen(u); if(k>=n) return 0; memcpy(o,u,k); o[k]=0; return 1; }
static const char *path_of(const char *u){ const char *p=strstr(u,"://"); p=p?strchr(p+3,'/'):NULL; return p?p:"/"; }

static Host *hostfor(const char *url){
  char o[160]; if(!origin_of(url,o,sizeof o)) return NULL;
  for(int i=0;i<nH;i++) if(!strcmp(H[i].origin,o)) return &H[i];
  if(nH>=MAXH) return NULL;
  Host *h=&H[nH++]; memset(h,0,sizeof *h); snprintf(h->origin,sizeof h->origin,"%s",o); h->delay=RATE_LIMIT_SEC; return h; }
static int robots_ok(const Host *h,const char *path){
  for(int i=0;i<h->nd;i++) if(!strncmp(path,h->dis[i],strlen(h->dis[i]))) return 0; return 1; }

static int skip_ext(const char *u){
  static const char *E[]={".jpg",".jpeg",".png",".gif",".webp",".svg",".ico",".pdf",".zip",".rar",".gz",".mp3",".mp4",".avi",".css",".js",".xml",".woff",".woff2",".doc",".docx",".xls",".xlsx",".apk",NULL};
  size_t n=strlen(u); for(int i=0;E[i];i++){ size_t k=strlen(E[i]); if(n>k&&!strcasecmp(u+n-k,E[i])) return 1; } return 0; }

/* /./ আর /../ গুটিয়ে ফেলে */
static void squash_dots(char *u){
  char *p=strstr(u,"://"); if(!p||!(p=strchr(p+3,'/'))) return; char *w=p,*r=p;
  while(*r=='/'){ char *s=r+1; size_t n=strcspn(s,"/?"); int last=s[n]!='/';
    if(n==1&&s[0]=='.'){ if(last) *w++='/'; }
    else if(n==2&&s[0]=='.'&&s[1]=='.'){ while(w>p&&*--w!='/'){} if(last) *w++='/'; }
    else { memmove(w,r,n+1); w+=n+1; }
    r=s+n; }
  memmove(w,r,strlen(r)+1); }

/* href → পূর্ণ URL (http/https ছাড়া সব বাদ; #ফ্র্যাগমেন্ট বাদ) */
static int resolve(const char *base,const char *href,char *out){
  while(isspace((unsigned char)*href)) href++;
  if(!*href||*href=='#') return 0;
  { const char *c=href; while(isalnum((unsigned char)*c)||*c=='+'||*c=='-'||*c=='.') c++;   /* অন্য scheme (whatsapp:, sms: …) বাদ */
    if(c>href&&*c==':'&&strncasecmp(href,"http://",7)&&strncasecmp(href,"https://",8)) return 0; }
  char o[160]; if(!origin_of(base,o,sizeof o)) return 0; int sl=(int)(strstr(base,"://")-base), n;
  if(!strncasecmp(href,"http://",7)||!strncasecmp(href,"https://",8)) n=snprintf(out,MAX_URL,"%s",href);
  else if(href[0]=='/'&&href[1]=='/') n=snprintf(out,MAX_URL,"%.*s:%s",sl,base,href);
  else if(href[0]=='/') n=snprintf(out,MAX_URL,"%s%s",o,href);
  else { const char *p=path_of(base),*ls=strrchr(p,'/'); int dl=ls?(int)(ls-p)+1:1; if(!strncmp(href,"./",2)) href+=2;
         n=snprintf(out,MAX_URL,"%s%.*s%s",o,dl,p,href); }
  if(n<=0||n>=MAX_URL) return 0;
  char *f=strchr(out,'#'); if(f) *f=0; squash_dots(out); return 1; }

static int queued(const char *u){ for(int i=0;i<qn;i++) if(same_url(Qu[i].url,u)) return 1; return 0; }
static int enqueue(const char *u,int depth,Host *h){     /* ১ = ঢুকেছে */
  if(!h||qn>=MAXQ||h->count>=perhost||queued(u)) return 0;
  if(depth>0&&G&&db_has(G,u)) return 0;                   /* আগের রানেই ইনডেক্সে আছে */
  snprintf(Qu[qn].url,MAX_URL,"%s",u); Qu[qn++].depth=depth; h->count++; return 1; }
/* লিংক গ্রহণযোগ্য? একই সাইট, ফাইল-এক্সটেনশন নয়, robots নিষেধ নয় */
static int link_ok(const Host *h,const char *u,int allowq){
  char o[160]; if(!origin_of(u,o,sizeof o)||strcmp(o,h->origin)) return 0;
  if(skip_ext(u)||(!allowq&&strchr(u,'?'))) return 0; return robots_ok(h,path_of(u)); }

/* পেজের <a href="..."> থেকে লিংক তোলে; কয়টা কিউতে ঢুকল ফেরত দেয় */
static int links(const char *html,const char *base,int depth,Host *h){
  int add=0;
  for(const char *p=html;(p=strchr(p,'<'));p++){
    if((p[1]!='a'&&p[1]!='A')||!isspace((unsigned char)p[2])) continue;
    const char *e=strchr(p,'>'); if(!e) break; const char *a=p+2,*hr=NULL;
    for(;a<e;a++) if(!strncasecmp(a,"href",4)&&isspace((unsigned char)a[-1])){ hr=a+4; break; }
    if(!hr) continue; while(isspace((unsigned char)*hr)) hr++; if(*hr!='=') continue; hr++; while(isspace((unsigned char)*hr)) hr++;
    char q=(*hr=='"'||*hr=='\'')?*hr++:0, v[MAX_URL], u[MAX_URL]; size_t k=0;
    while(*hr&&k<sizeof v-1&&(q?*hr!=q:(!isspace((unsigned char)*hr)&&*hr!='>'))) v[k++]=*hr++;
    v[k]=0; if(k>=sizeof v-1) continue;
    if(resolve(base,v,u)){ Host *t=roam?hostfor(u):h; if(t&&link_ok(t,u,0)) add+=enqueue(u,depth+1,t); }   /* roam: অন্য সাইটের লিংকও (robots.txt ফেচের আগে আবার যাচাই হয়) */
  }
  return add; }

/* sitemap.xml: <urlset> → পেজ কিউতে; <sitemapindex> → ভেতরের ২টা সাব-সাইটম্যাপ (১ স্তর) */
static void load_sitemap(Host *h,const char *su,int lvl,int *left){
  if(*left<=0) return; (*left)--; char *x=get(su); NAP(h->delay); if(!x) return;
  int idx=strcasestr(x,"<sitemapindex")!=NULL,subs=0;
  for(char *p=x;(p=strstr(p,"<loc>"));){
    p+=5; char *e=strstr(p,"</loc>"); if(!e) break; size_t k=(size_t)(e-p); char u[MAX_URL];
    if(k<sizeof u){ memcpy(u,p,k); u[k]=0; char *a=u; while(isspace((unsigned char)*a)) a++;
      if(!strncmp(a,"<![CDATA[",9)){ a+=9; char *c=strstr(a,"]]>"); if(c) *c=0; }
      for(char *m;(m=strstr(a,"&amp;"));) memmove(m+1,m+5,strlen(m+5)+1);
      size_t L=strlen(a); while(L&&isspace((unsigned char)a[L-1])) a[--L]=0;
      if(idx){ if(lvl<1&&subs<2&&!strstr(a,".gz")){ subs++; load_sitemap(h,a,lvl+1,left); } }
      else if(link_ok(h,a,1)) enqueue(a,1,h); }
    p=e; if(!idx&&h->count>=smcap) break; }
  free(x); }

/* সাইটে প্রথমবার ঢুকলে: robots.txt (User-agent: * গ্রুপ) পড়ো, তারপর sitemap */
static void hostinit(Host *h){
  h->ready=1; char ru[MAX_URL]; snprintf(ru,sizeof ru,"%s/robots.txt",h->origin);
  char *r=get(ru); NAP(RATE_LIMIT_SEC);
  if(r){ int star=0,bot=0,ua=0,botseen=0; char *sv;   /* BaghBot-এর নিজস্ব গ্রুপ থাকলে সেটাই, নইলে '*' */
    for(char *l=strtok_r(r,"\r\n",&sv);l;l=strtok_r(NULL,"\r\n",&sv)){
      char *c=strchr(l,'#'); if(c) *c=0; size_t L=strlen(l); while(L&&isspace((unsigned char)l[L-1])) l[--L]=0;
      if(!strncasecmp(l,"user-agent:",11)){ const char *v=l+11; while(*v==' ') v++; if(!ua) star=bot=0; ua=1;
        if(*v=='*') star=1;
        if(strcasestr(v,"baghbot")){ bot=1; if(!botseen){ botseen=1; h->nd=0; h->delay=RATE_LIMIT_SEC; } } continue; }
      if(!strncasecmp(l,"sitemap:",8)){ const char *v=l+8; while(*v==' ') v++; if(h->nsm<6&&*v) snprintf(h->sm[h->nsm++],MAX_URL,"%s",v); continue; }
      int dis=!strncasecmp(l,"disallow:",9),cd=!strncasecmp(l,"crawl-delay:",12);
      if(dis||cd||!strncasecmp(l,"allow:",6)) ua=0;
      int use=bot||(star&&!botseen);
      if(use&&cd){ int d=atoi(l+12); if(d>h->delay) h->delay=d>30?30:d; }
      else if(use&&dis){ char *v=l+9; while(*v==' ') v++;
        char *w=strpbrk(v,"*$"); if(w){ *w=0; if(strlen(v)<=1) continue; }   /* '*' থাকলে আগের অংশ; খুব সাধারণ নিয়ম বাদ */
        if(*v&&h->nd<MAXD) snprintf(h->dis[h->nd++],128,"%s",v); }
    } free(r); }
  if(!h->nsm) snprintf(h->sm[h->nsm++],MAX_URL,"%s/sitemap.xml",h->origin);
  smcap=h->count+(perhost/2>1?perhost/2:1); if(smcap>perhost) smcap=perhost;   /* সীমার অর্ধেক সাইটম্যাপে, অর্ধেক লিংকে */
  int left=5; for(int i=0;i<h->nsm&&i<3;i++) load_sitemap(h,h->sm[i],0,&left); }

/* adult/hate/illegal ফিল্টার: blocklist.txt-এর যেকোনো শব্দ থাকলে পেজ বাদ */
static int blocked(const char *t){
  FILE *f=fopen("blocklist.txt","r"); if(!f) return 0; char w[100]; int b=0;
  while(!b&&fgets(w,sizeof w,f)){ w[strcspn(w,"\r\n")]=0; if(w[0]&&strcasestr(t,w)) b=1; }
  fclose(f); return b;
}
static void extract(const char *h,char *title,size_t tl,char *out,size_t ol){
  const char *a=strcasestr(h,"<title"); title[0]=0;
  if(a&&(a=strchr(a,'>'))){ a++; const char *e=strcasestr(a,"</title>"); size_t n=e?(size_t)(e-a):0; if(n>=tl) n=tl-1; memcpy(title,a,n); title[n]=0; }
  size_t o=0; int intag=0,skip=0,sp=1;
  for(const char *p=h;*p&&o<ol-1;p++){
    if(*p=='<'){ if(!strncasecmp(p,"<script",7)||!strncasecmp(p,"<style",6)) skip=1;
                 else if(!strncasecmp(p,"</script",8)||!strncasecmp(p,"</style",7)) skip=0; intag=1; continue; }
    if(*p=='>'&&intag){ intag=0; if(!sp){ out[o++]=' '; sp=1; } continue; }
    if(intag||skip) continue;
    if(*p=='&'){ const char *s=strchr(p,';'); if(s&&s-p<8){ p=s; if(!sp){ out[o++]=' '; sp=1; } continue; } }
    if(*p==' '||*p=='\n'||*p=='\t'||*p=='\r'){ if(!sp){ out[o++]=' '; sp=1; } } else { out[o++]=*p; sp=0; }
  }
  out[o]=0; utf8_trim(out); utf8_trim(title);
}
static int envi(const char *k,int d){ const char *v=getenv(k); int n=v?atoi(v):0; return n>0?n:d; }

int crawl_all(const char *seeds,const char *dbf){
  FILE *f=fopen(seeds,"r"); if(!f){ fprintf(stderr,"%s পাওয়া যায়নি\n",seeds); return 1; }
  DB db; db_load(dbf,&db); G=&db;
  int maxp=envi("BAGH_MAX_PAGES",100000),maxd=envi("BAGH_DEPTH",8); perhost=envi("BAGH_PER_HOST",1000);
  { const char *r=getenv("BAGH_ROAM"); roam=!(r&&r[0]=='0'); }   /* BAGH_ROAM=0 দিলে আগের মতো শুধু একই সাইট */
#ifndef BAGH_TEST_FETCH
  curl_global_init(CURL_GLOBAL_DEFAULT);
#endif
  char url[MAX_URL]; int added=0,fetched=0;
  while(fgets(url,sizeof url,f)){                       /* সিড সবই কিউতে (আগেই ইনডেক্সে থাকলেও — নতুন লিংক খুঁজতে) */
    url[strcspn(url,"\r\n")]=0; if(!url[0]||url[0]=='#') continue;
    enqueue(url,0,hostfor(url)); }
  fclose(f);
  { FILE *fa=fopen("seeds_auto.txt","r");              /* বাইরের সার্চ/উইকি/peek থেকে আবিষ্কৃত লিংক — এখান থেকেই বাঘ নিজে ঘুরতে শুরু করে */
    if(fa){ while(fgets(url,sizeof url,fa)){ url[strcspn(url,"\r\n")]=0; if(!url[0]||url[0]=='#') continue; enqueue(url,0,hostfor(url)); } fclose(fa); } }
  for(int i=0;i<qn&&fetched<maxp;i++){
    Host *h=hostfor(Qu[i].url); if(!h) continue; if(!h->ready) hostinit(h);
    const char *u=Qu[i].url; int d=Qu[i].depth;
    if(!robots_ok(h,path_of(u))){ printf("[SKIP] robots.txt নিষেধ: %s\n",u); continue; }
    WAIT(h); char *html=get(u); h->last=time(NULL); fetched++;
    if(!html){ printf("[ERR] %s\n",u); continue; }
    char base[MAX_URL]; snprintf(base,sizeof base,"%s",EFF);
    int nl=d<maxd?links(html,base,d,h):0;
    char *txt=malloc(8001),title[MAX_TITLE]; extract(html,title,sizeof title,txt,8001);
    if(db_has(&db,u)) printf("[SKIP] আগেই আছে (লিংক +%d): %s\n",nl,u);
    else if(blocked(txt)||blocked(title)) printf("[BLOCK] ফিল্টার: %s\n",u);
    else if(strlen(txt)<50) printf("[SKIP] কনটেন্ট কম (লিংক +%d): %s\n",nl,u);
    else { db_append(dbf,u,title,txt); added++; printf("[OK] %s (লিংক +%d)\n",u,nl); }
    free(html); free(txt);
  }
  db_free(&db); G=NULL; printf("✅ নতুন পেজ: %d | আনা হয়েছে: %d | কিউ: %d\n",added,fetched,qn); return 0;
}
#endif
