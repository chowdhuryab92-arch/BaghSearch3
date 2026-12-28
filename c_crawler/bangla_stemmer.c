#include "bangla.h"
#include "stem_tables.h"   /* bangla_stemmer.py থেকে gen_tables.py বানায় */
#include <stdlib.h>
#include <string.h>
size_t utf8_char_len(unsigned char c){ return c<0x80?1:(c>>5)==6?2:(c>>4)==14?3:(c>>3)==30?4:1; }
size_t utf8_count_codepoints(const char *s){ size_t n=0; for(;*s;s++) if(((unsigned char)*s&0xC0)!=0x80) n++; return n; }
int is_bangla_codepoint(unsigned cp){ return cp>=0x0980&&cp<=0x09FF; }

char *bn_normalize(const char *s){
  size_t n=strlen(s),k=0; char *o=malloc(2*n+1);
  for(size_t i=0;i<n;){
    const unsigned char *p=(const unsigned char*)s+i;
    if(p[0]==0xE2&&p[1]==0x80&&(p[2]==0x8C||p[2]==0x8D)){ i+=3; continue; }                 /* ZWNJ/ZWJ */
    if(p[0]==0xE0&&p[1]==0xA7&&(p[2]==0x9C||p[2]==0x9D||p[2]==0x9F)){                       /* ড় ঢ় য় → মূল+নুক্তা */
      static const unsigned char B[3][3]={{0xE0,0xA6,0xA1},{0xE0,0xA6,0xA2},{0xE0,0xA6,0xAF}};
      memcpy(o+k,B[p[2]==0x9C?0:p[2]==0x9D?1:2],3); k+=3; memcpy(o+k,"\xE0\xA6\xBC",3); k+=3; i+=3; continue; }
    if(k>=3&&!memcmp(o+k-3,"\xE0\xA7\x87",3)){                                               /* ে+া→ো, ে+ৗ→ৌ */
      if(p[0]==0xE0&&p[1]==0xA6&&p[2]==0xBE){ o[k-1]=(char)0x8B; i+=3; continue; }
      if(p[0]==0xE0&&p[1]==0xA7&&p[2]==0x97){ o[k-1]=(char)0x8C; i+=3; continue; } }
    size_t l=utf8_char_len(p[0]); if(i+l>n) l=n-i;
    memcpy(o+k,p,l); k+=l; i+=l; }
  o[k]=0; return o; }

static int in_list(const char *const *L,const char *w){ for(;*L;L++) if(!strcmp(*L,w)) return 1; return 0; }
static int ends_with(const char *w,size_t n,const char *s){ size_t l=strlen(s); return n>=l&&!memcmp(w+n-l,s,l); }
static size_t codepoint_len_before(const char *w,size_t k){ size_t c=0; for(size_t i=0;i<k;i++) if(((unsigned char)w[i]&0xC0)!=0x80) c++; return c; }
static size_t strip(const char *w,size_t n,const char *const *L,size_t mincp){
  for(;*L;L++){ size_t l=strlen(*L); if(n<=l||!ends_with(w,n,*L)) continue;
    size_t k=n-l; if(codepoint_len_before(w,k)<mincp) continue;
    if(k>=3&&!memcmp(w+k-3,"\xE0\xA7\x8D",3)) continue;     /* হসন্তের আগে কাটা নিষেধ — যুক্তাক্ষর লক */
    return k; }
  return n; }
int is_stopword(const char *w){ char *x=bn_normalize(w); int r=in_list(STOPWORDS,x); free(x); return r; }
char *stem_word(const char *word){
  char *w=bn_normalize(word); size_t n=strlen(w),k,i; int bn=0;
  for(i=0;i<n;i++) if((unsigned char)w[i]==0xE0&&((unsigned char)w[i+1]==0xA6||(unsigned char)w[i+1]==0xA7)){ bn=1; break; }
  if(!bn||in_list(ROOT_EXCEPT,w)) return w;
  if((k=strip(w,n,VERB_SUFFIXES,3))<n||(k=strip(w,n,CASE_SUFFIXES,2))<n){ w[k]=0; return w; }
  for(i=0;A_ENDINGS[i].e;i++) if(ends_with(w,n,A_ENDINGS[i].e)&&utf8_count_codepoints(w)>=4){ w[n-(size_t)A_ENDINGS[i].cut]=0; return w; }
  return w; }
