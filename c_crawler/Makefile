CC     = gcc
CFLAGS = -O2 -Wall -Wextra -std=c11
LIB    = bangla_tokenizer.o bangla_stemmer.o bagh_index.o fuzzy.o phonetic.o
# libcurl থাকলে: make CURL=1  (ক্রলার চালু) — না থাকলে শুধু সার্চ-বাইনারি বিল্ড হয়
ifeq ($(CURL),1)
CURLF = -lcurl
else
CURLF = -DBAGH_NO_CURL
endif
all: search_c build_c bagh bagh_index.bin
search_c: search_c.o $(LIB)
	$(CC) $(CFLAGS) -o $@ $^ -lm
build_c: build_c.o $(LIB)
	$(CC) $(CFLAGS) -o $@ $^ -lm
bagh: main.c crawler.c database.c search.c bangla_stemmer.c
	$(CC) -O2 -Wall -Wextra -std=gnu11 -o $@ $^ $(CURLF)
bagh_index.bin: build_c bagh_index.db
	./build_c bagh_index.db $@
%.o: %.c bangla.h stem_tables.h
	$(CC) $(CFLAGS) -c $<
clean:
	rm -f *.o search_c build_c bagh
.PHONY: all clean test
test: all
	python3 test_phase7.py
	python3 test_peek.py
	python3 test_store.py
	python3 test_wikis.py
	@if which node >/dev/null 2>&1; then node test_ui.js && node test_catalog.js && node test_prayer.js && node test_oprex.js && node test_aio.js && node test_lens.js && node test_history.js; else echo 'node নেই — UI/ক্যাটালগ টেস্ট বাদ'; fi
