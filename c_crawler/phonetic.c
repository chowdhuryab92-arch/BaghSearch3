/* phonetic.c — Phase 7.3: নিয়ম-ভিত্তিক Banglish → বাংলা (অভ্র-ঘেঁষা)। আগে banglish_map.txt অভিধান, না মিললে এই নিয়ম;
   তারপর ফাজি ম্যাচিং ভুলটুকু শব্দভান্ডার দিয়ে ঠিক করে। স্বরচিহ্ন (া ি ু ে ো…) ও যুক্তাক্ষর (হসন্ত) সামলায়। */
#include "bangla.h"
#include <stdlib.h>
#include <string.h>
typedef struct { const char *k, *c; } Cons;      /* c: বাংলা ব্যঞ্জন */
typedef struct { const char *k, *ind, *kar; } Vow;
static const Cons CONS[]={
  {"ksh","ক্ষ"},{"chh","ছ"},{"kh","খ"},{"gh","ঘ"},{"ch","ছ"},{"jh","ঝ"},{"th","থ"},{"dh","ধ"},{"ph","ফ"},{"bh","ভ"},
  {"sh","শ"},{"ny","ঞ"},{"rh","ঢ়"},{"ng","ঙ"},
  {"k","ক"},{"g","গ"},{"c","চ"},{"j","জ"},{"t","ত"},{"d","দ"},{"n","ন"},{"p","প"},{"f","ফ"},{"b","ব"},{"v","ভ"},
  {"m","ম"},{"z","য"},{"r","র"},{"l","ল"},{"s","স"},{"h","হ"},{"y","য়"},{"w","ও"},{"q","ক"},{"x","ক্স"},{0,0}};
static const Vow VOW[]={
  {"oi","ঐ","ৈ"},{"ou","ঔ","ৌ"},{"aa","আ","া"},{"ee","ঈ","ী"},{"oo","ঊ","ূ"},
  {"a","আ","া"},{"i","ই","ি"},{"u","উ","ু"},{"e","এ","ে"},{"o","অ",""},{0,0,0}};
static int is_vowel_ch(char c){ return c=='a'||c=='e'||c=='i'||c=='o'||c=='u'; }
char *phonetic_bn(const char *w){
  size_t n=strlen(w),k=0; char *o=malloc(n*12+8); int pc=0;   /* pc=1: শেষে ব্যঞ্জন আছে, স্বর বসেনি */
  for(size_t i=0;i<n;){
    const Cons *bc=NULL; size_t bl=0; const Vow *bv=NULL; size_t vl=0;
    for(const Cons *c=CONS;c->k;c++){ size_t l=strlen(c->k); if(l>bl&&!strncmp(w+i,c->k,l)) bc=c,bl=l; }
    for(const Vow *v=VOW;v->k;v++){ size_t l=strlen(v->k); if(l>vl&&!strncmp(w+i,v->k,l)) bv=v,vl=l; }
    if(bv){                                                 /* স্বর: ব্যঞ্জনের পরে হলে চিহ্ন, নইলে স্বতন্ত্র বর্ণ */
      const char *s=pc?bv->kar:bv->ind; size_t l=strlen(s); memcpy(o+k,s,l); k+=l; i+=vl; pc=0; continue; }
    if(bc){
      const char *s=bc->c; size_t l;
      if(pc&&(!strcmp(bc->k,"w")||!strcmp(bc->k,"y"))){        /* ব্যঞ্জনের পরে w → ব-ফলা, y → য-ফলা */
        s=bc->k[0]=='w'?"্ব":"্য"; l=strlen(s); memcpy(o+k,s,l); k+=l; i+=bl; continue; }
      if(!strcmp(bc->k,"w")&&is_vowel_ch(w[i+1])) s="ওয়";      /* wala → ওয়ালা */
      if(!strcmp(bc->k,"ng")&&!is_vowel_ch(w[i+2])){        /* ng + ব্যঞ্জন/শেষ → ং (বাংলা); ng + স্বর → ঙ (বাঙালি) */
        s="ং"; l=strlen(s); memcpy(o+k,s,l); k+=l; i+=bl; pc=0; continue; }
      if(pc){ l=strlen("্"); memcpy(o+k,"্",l); k+=l; }     /* ব্যঞ্জন+ব্যঞ্জন → হসন্ত (যুক্তাক্ষর) */
      l=strlen(s); memcpy(o+k,s,l); k+=l; i+=bl; pc=1; continue; }
    o[k++]=w[i++]; pc=0; }                                  /* অজানা (সংখ্যা ইত্যাদি) যেমন আছে */
  o[k]=0; return o; }
