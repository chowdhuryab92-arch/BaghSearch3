# bagh_sites.py — বাঘের অনুমোদিত ৫০ সাইট
# CEO নিজে এই তালিকা বাড়াবে/কমাবে। শুধু পাবলিক ও অনুমোদিত সাইট।
# ব্যবহার: python bagh_sites.py            → গণনা দেখায়
#          python bagh_sites.py --export   → seeds.txt বানায় (./bagh crawl এটাই পড়ে)

BANGLA_SITES = {
    # ── সংবাদ (News) — ১৫টি ──
    "news": [
        "https://www.prothomalo.com",
        "https://www.kalerkantho.com",
        "https://bangla.bdnews24.com",
        "https://www.jugantor.com",
        "https://www.ittefaq.com.bd",
        "https://www.samakal.com",
        "https://www.banglanews24.com",
        "https://www.dhakapost.com",
        "https://www.tbsnews.net/bangla",
        "https://www.dailyinqilab.com",
        "https://www.risingbd.com",
        "https://www.bd-pratidin.com",
        "https://www.ajkalerkantho.com",
        "https://www.jaijaidinbd.com",
        "https://www.manobkantha.com.bd",
    ],
    # ── উইকিপিডিয়া / জ্ঞানভাণ্ডার — ৫টি ──
    "knowledge": [
        "https://bn.wikipedia.org/wiki/বাংলাদেশ",
        "https://bn.wikipedia.org/wiki/বাংলা_ভাষা",
        "https://bn.wikipedia.org/wiki/ঢাকা",
        "https://bn.wikipedia.org/wiki/চট্টগ্রাম",
        "https://bn.wikipedia.org/wiki/রয়েল_বেঙ্গল_টাইগার",
    ],
    # ── ব্লগ ও opinion — ১০টি ──
    "blog": [
        "https://www.somewhereinblog.net",
        "https://blog.bdnews24.com",
        "https://medium.com/tag/bangla",
        "https://www.banglablog.com",
        "https://sachaldotcom.wordpress.com",
        "https://banglaboi.blogspot.com",
        "https://banglatech24.blogspot.com",
        "https://www.banglacyber.com",
        "https://bnblogs.com",
        "https://deshiblog.com",
    ],
    # ── টেক ও শিক্ষা — ৮টি ──
    "tech_edu": [
        "https://www.banglacyber.com/category/tech",
        "https://www.techshohor.com",
        "https://www.techguru.com.bd",
        "https://bn.10minuteschool.com",
        "https://shikho.com",
        "https://www.bohubrihi.com",
        "https://www.banglatech24.com",
        "https://bn.wikihow.com",
    ],
    # ── সাহিত্য ও সংস্কৃতি — ৫টি ──
    "literature": [
        "https://www.abasar.com",
        "https://www.kaliokalam.com",
        "https://www.banglamusic.com",
        "https://bn.wikisource.org/wiki/প্রধান_পাতা",
        "https://www.banglapedia.org",
    ],
    # ── খেলা — ৪টি ──
    "sports": [
        "https://www.prothomalo.com/sports",
        "https://www.kalerkantho.com/sports",
        "https://www.cricbuzz.com/cricket-team/bangladesh",
        "https://www.bdcrictime.com",
    ],
    # ── সরকারি / তথ্যভাণ্ডার — ৩টি ──
    "govt": [
        "https://www.bangladesh.gov.bd",
        "https://www.bangladeshbank.org.bd",
        "https://www.bcc.gov.bd",
    ],
}

BANGLA_SITES['jobs'] = ['https://www.bdjobs.com', 'http://www.bpsc.gov.bd', 'https://alljobs.teletalk.com.bd']
BANGLA_SITES['service'] = ['https://www.mygov.bd', 'https://dghs.gov.bd', 'http://www.ais.gov.bd', 'https://nbr.gov.bd', 'https://bbs.gov.bd', 'https://brta.gov.bd', 'https://www.epassport.gov.bd', 'https://land.gov.bd']
BANGLA_SITES['education'] = ['https://nctb.gov.bd', 'http://www.educationboardresults.gov.bd', 'https://www.nu.ac.bd', 'https://www.du.ac.bd', 'https://www.cu.ac.bd', 'https://www.buet.ac.bd', 'https://www.sust.edu']
BANGLA_SITES['news_more'] = ['https://www.thedailystar.net/bangla', 'https://www.bbc.com/bengali', 'https://www.dw.com/bn']

BANGLA_SITES['government'] = ['https://bangladesh.gov.bd', 'https://cabinet.gov.bd', 'https://moedu.gov.bd', 'https://dshe.gov.bd', 'https://mopme.gov.bd', 'https://dghs.gov.bd', 'https://dgda.gov.bd', 'https://nidw.gov.bd', 'https://passport.gov.bd', 'https://brta.gov.bd', 'https://nbr.gov.bd', 'https://land.gov.bd', 'https://bbs.gov.bd', 'https://bmd.gov.bd', 'https://railway.gov.bd', 'https://brtc.gov.bd', 'https://tcb.gov.bd', 'https://dae.gov.bd', 'https://police.gov.bd', 'https://fireservice.gov.bd']
BANGLA_SITES['education_health'] = ['https://educationboardresults.gov.bd', 'https://dhakaeducationboard.gov.bd', 'https://ru.ac.bd', 'https://ju.ac.bd', 'https://bou.ac.bd', 'https://banglapedia.org', 'https://icddrb.org', 'https://bb.org.bd', 'https://ugc.gov.bd', 'https://teachers.gov.bd']

def all_sites():
    flat = []
    for sites in BANGLA_SITES.values():
        flat.extend(sites)
    return list(dict.fromkeys(flat))

def export_seeds(path="seeds.txt"):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# bagh_sites.py থেকে তৈরি — সরাসরি এডিট না করে সেখানে বদলাও\n")
        for cat, sites in BANGLA_SITES.items():
            f.write(f"# {cat}\n" + "\n".join(sites) + "\n")

if __name__ == "__main__":
    import sys
    if "--export" in sys.argv:
        export_seeds(); print("✅ seeds.txt তৈরি হয়েছে")
    print(f"মোট curated সাইট: {len(all_sites())}")
    for cat, sites in BANGLA_SITES.items():
        print(f"  {cat}: {len(sites)}")
