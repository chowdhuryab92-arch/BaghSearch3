#ifndef BANGLA_H
#define BANGLA_H
#include <stddef.h>
/* ── UTF-8 ── */
size_t utf8_char_len(unsigned char c);
size_t utf8_count_codepoints(const char *s);
int    is_bangla_codepoint(unsigned cp);
/* ── নরমালাইজ + স্টেমার (bangla_stemmer.c) ── */
char  *bn_normalize(const char *s);        /* ZWJ/ZWNJ বাদ, ড় ঢ় য় একরূপ, ে+া→ো; malloc */
int    is_stopword(const char *w);
char  *stem_word(const char *w);           /* malloc করা স্টেম */
/* ── টোকেনাইজার (bangla_tokenizer.c) ── */
typedef struct { char **v; int n; } Tokens;
Tokens tokenize(const char *text, int do_stem);   /* do_stem=0: শুধু ভাগ + ছোট হাতের; 1: স্টপওয়ার্ড বাদ + স্টেম */
void   free_tokens(Tokens *t);
/* ── ইনভার্টেড ইনডেক্স (bagh_index.c) ── */
typedef struct { int doc, tf; } Posting;
typedef struct { char *term; Posting *p; int n, cap; } Term;
typedef struct { char *url, *title, *text; } Doc;
typedef struct { Term *t; int cap, nterms; Doc *d; int nd, capd; int *dl; } BaghIndex;   /* dl[doc] = ওজনসহ টোকেন-সংখ্যা (BM25-র দৈর্ঘ্য) */
typedef struct { int doc; double score; } SearchHit;
BaghIndex *index_new(void);
int        index_add_document(BaghIndex *ix, const char *url, const char *title, const char *text);
int        index_save(const BaghIndex *ix, const char *path);
BaghIndex *index_load(const char *path);
void       index_free(BaghIndex *ix);
int        index_search(const BaghIndex *ix, char **terms, int nt, SearchHit *out, int maxout);
/* ── ফাজি ম্যাচিং + অটো-সাজেস্ট (fuzzy.c) — Phase 7.2 ── */
typedef struct { const char *term; int dist, df; } FuzzyHit;
int  bn_edit_distance(const char *a,const char *b,int maxd);        /* কোডপয়েন্ট ধরে Levenshtein; maxd ছাড়ালে maxd+1 */
int  fuzzy_limit(const char *term);                                  /* শব্দের দৈর্ঘ্য অনুযায়ী সর্বোচ্চ দূরত্ব (০ = ফাজি নয়) */
int  index_df(const BaghIndex *ix,const char *term);                 /* শব্দ ইনডেক্সে থাকলে df, নইলে ০ */
int  index_fuzzy(const BaghIndex *ix,const char *term,int maxd,FuzzyHit *out,int max);
int  index_suggest(const BaghIndex *ix,const char *prefix,FuzzyHit *out,int max);
/* ── ফোনেটিক Banglish → বাংলা (phonetic.c) — Phase 7.3 ── */
char *phonetic_bn(const char *banglish);   /* malloc; ছোট হাতের ইংরেজি শব্দ */
#endif
