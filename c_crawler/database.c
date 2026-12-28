#include "bagh.h"
static void clean(char *s){ for(;*s;s++) if(*s=='\t'||*s=='\n'||*s=='\r') *s=' '; }
int db_load(const char *f, DB *db){
  db->p=NULL; db->n=0; FILE *fp=fopen(f,"r"); if(!fp) return 0;
  size_t cap=0; char *line=NULL;
  while(getline(&line,&cap,fp)>0){
    char *t1=strchr(line,'\t'); if(!t1) continue; *t1++=0;
    char *t2=strchr(t1,'\t');   if(!t2) continue; *t2++=0;
    t2[strcspn(t2,"\r\n")]=0;
    db->p=realloc(db->p,sizeof(Page)*(db->n+1));
    Page *g=&db->p[db->n++];
    snprintf(g->url,MAX_URL,"%s",line); snprintf(g->title,MAX_TITLE,"%s",t1); utf8_trim(g->url); utf8_trim(g->title); g->content=strdup(t2);
  }
  free(line); fclose(fp); return db->n;
}
int db_has(const DB *db,const char *u){ for(int i=0;i<db->n;i++) if(same_url(db->p[i].url,u)) return 1; return 0; }
int db_append(const char *f,const char *u,const char *t,const char *c){
  FILE *fp=fopen(f,"a"); if(!fp) return 0;
  char *a=strdup(t),*b=strdup(c),*v=strdup(u); clean(a); clean(b); clean(v);
  size_t n=strlen(v); while(n>8&&v[n-1]=='/') v[--n]=0;
  fprintf(fp,"%s\t%s\t%s\n",v,a,b); free(a); free(b); free(v); fclose(fp); return 1;
}
void db_free(DB *db){ for(int i=0;i<db->n;i++) free(db->p[i].content); free(db->p); db->p=NULL; db->n=0; }
