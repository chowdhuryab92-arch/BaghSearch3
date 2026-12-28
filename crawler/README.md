# পিপীলিকা: বাঘ সার্চের ক্রলার

একবার সেটআপ:
1. EdgeOne Pages-এ একটা KV namespace বানিয়ে প্রজেক্টে `BAGH_KV` নামে bind করুন, আর environment variable `DEMAND_KEY`-তে নিজের একটা গোপন কথা দিন।
2. প্রজেক্ট ফোল্ডারের **বাইরে**, পাশে `pipilika_data/.env` ফাইলে লিখুন:

       DEMAND_KEY=একই-গোপন-কথা
       SEARXNG_URL=
       GEMINI_API_KEY=

চালানো: `cd crawler` → `python3 pipilika.py run` (ড্যাশবোর্ড http://127.0.0.1:8088)

ক্রলার নিজেই অ্যাপের `bagh_index.db` ও `media.json` হালনাগাদ করে (প্রথম পুরোনো কপি থাকে `pipilika_data`-তে)। সাইটে দেখাতে প্রজেক্টটা আবার deploy করুন।
