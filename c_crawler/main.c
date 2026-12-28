#include "bagh.h"
int main(int c,char **v){
  if(c>=3&&!strcmp(v[1],"search")){ DB db; db_load(DB_FILE,&db); search_json(&db,v[2]); db_free(&db); return 0; }
  if(c>=2&&!strcmp(v[1],"crawl")) return crawl_all(c>2?v[2]:"seeds.txt",DB_FILE);
  fprintf(stderr,"ব্যবহার:\n  %s search \"শব্দ\"      → JSON ফলাফল\n  %s crawl [seeds.txt]  → BaghBot চালাও\n",v[0],v[0]);
  return 1;
}
