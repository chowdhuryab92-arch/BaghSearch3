#ifndef BAGH_H
#define BAGH_H
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define DB_FILE "bagh_index.db"   /* প্রতি লাইন: url \t title \t content */
#define MAX_URL 512
#define MAX_TITLE 256
#define MAX_RESULTS 20
#define MAX_TERM 64
#define MAX_TERMS 8
#define RATE_LIMIT_SEC 3          /* সম্মানজনক rate limit */
typedef struct { char url[MAX_URL]; char title[MAX_TITLE]; char *content; } Page;
typedef struct { Page *p; int n; } DB;
typedef struct { int idx; double score; } Hit;
/* UTF-8 অক্ষরের মাঝখানে কাটা পড়লে অসম্পূর্ণ অংশটা ফেলে দেয় */
static inline void utf8_trim(char *s){ size_t n=strlen(s),i=n; while(i&&((unsigned char)s[i-1]&0xC0)==0x80) i--; if(!i) return;
  unsigned char c=(unsigned char)s[i-1]; size_t need=c<0x80?1:(c>>5)==6?2:(c>>4)==14?3:4; if(n-(i-1)<need) s[i-1]=0; }
/* শেষের '/' বাদ দিয়ে URL তুলনা */
static inline int same_url(const char *a,const char *b){ size_t x=strlen(a),y=strlen(b); while(x>8&&a[x-1]=='/') x--; while(y>8&&b[y-1]=='/') y--; return x==y&&!memcmp(a,b,x); }
int  db_load(const char *f, DB *db);
int  db_has(const DB *db, const char *url);
int  db_append(const char *f, const char *url, const char *title, const char *content);
void db_free(DB *db);
int  search_run(const DB *db, const char *query, Hit *out);
void search_json(const DB *db, const char *query);
int  crawl_all(const char *seeds, const char *db_file);
#endif
