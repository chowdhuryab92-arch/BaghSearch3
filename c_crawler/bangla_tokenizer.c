#include "bangla.h"
#include <ctype.h>
#include <stdlib.h>
static unsigned decode(const unsigned char *p,size_t l){
  if(l==1) return p[0];
  if(l==2) return ((p[0]&0x1Fu)<<6)|(p[1]&0x3Fu);
  if(l==3) return ((p[0]&0x0Fu)<<12)|((p[1]&0x3Fu)<<6)|(p[2]&0x3Fu);
  return ((p[0]&0x07u)<<18)|((p[1]&0x3Fu)<<12)|((p[2]&0x3Fu)<<6)|(p[3]&0x3Fu); }
static void push(Tokens *t,int *cap,char *w,int do_stem){      /* w-এর মালিকানা নেয় */
  if(do_stem){
    if(is_stopword(w)||(w[0]&&!w[1])){ free(w); return; }      /* স্টপওয়ার্ড ও ১-অক্ষরের ইংরেজি বাদ */
    char *s=stem_word(w); free(w); w=s; }
  if(t->n==*cap){ *cap=*cap?*cap*2:16; t->v=realloc(t->v,sizeof(char*)*(size_t)*cap); }
  t->v[t->n++]=w; }
Tokens tokenize(const char *text,int do_stem){
  Tokens t={NULL,0}; int cap=0; char *s=bn_normalize(text);
  const unsigned char *p=(const unsigned char*)s,*st=NULL;
  for(;;){
    size_t l=*p?utf8_char_len(*p):1; int word=0;
    if(*p){ for(size_t i=1;i<l;i++) if(!p[i]){ l=i; break; }
      unsigned cp=decode(p,l); word=cp<128?isalnum((int)cp):is_bangla_codepoint(cp); }
    if(word){ if(!st) st=p; }
    else if(st){ size_t n=(size_t)(p-st); char *w=malloc(n+1);
      for(size_t i=0;i<n;i++) w[i]=st[i]<128?(char)tolower(st[i]):(char)st[i];
      w[n]=0; push(&t,&cap,w,do_stem); st=NULL; }
    if(!*p) break;
    p+=l; }
  free(s); return t; }
void free_tokens(Tokens *t){ for(int i=0;i<t->n;i++) free(t->v[i]); free(t->v); t->v=NULL; t->n=0; }
