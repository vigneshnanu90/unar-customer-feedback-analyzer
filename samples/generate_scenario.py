"""Generate the two-week Unar demo scenario. All reviews are invented; no real customer data.

The story: a restaurant fixed its late deliveries (more riders at dinner time), but switched to cheaper curry
containers, so packaging complaints rose. Week 1 is Mon 7 – Sun 13 Dec 2026, week 2 is Mon 14 – Sun 20 Dec 2026.

These texts are written for the demo only and are kept apart from the evaluation dataset
(tests/product/eval/unar-multilingual-v1.jsonl); a test checks that no demo text appears there.

Usage: python samples/generate_scenario.py [--out DIR]
(deterministic: fixed seed; rewrites the scenario CSVs in samples/ unless --out is given)
"""

import argparse
import csv
import io
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEEK1 = date(2026, 12, 7)
WEEK2 = date(2026, 12, 14)
PLATFORMS = ["Google", "Zomato", "Swiggy", "Amazon"]
DISHES = ["biryani", "masala dosa", "idli sambar", "parotta", "veg meals", "paneer butter masala",
          "chettinad chicken", "curd rice", "ghee roast", "kothu parotta"]

# theme -> language -> [(text, (min rating, max rating))]. {dish} is substituted.
THEMES: dict[str, dict[str, list[tuple[str, tuple[int, int]]]]] = {
    "food_pos": {
        "English": [("The {dish} was delicious and fresh, loved every bite.", (4, 5)),
                    ("Great taste today, the {dish} was superb.", (5, 5)),
                    ("Tasty {dish} and a generous portion. Will order again!", (4, 5))],
        "Tamil": [("உணவு அருமையாக இருந்தது, மீண்டும் ஆர்டர் செய்வேன்.", (5, 5)),
                  ("பிரியாணி மிகவும் சுவையாக இருந்தது, அருமை!", (4, 5))],
        "Tanglish": [("{dish} semma taste, romba nalla irundhuchu!", (5, 5)),
                     ("Saapadu super ah irundhuchu, kandippa again order panren.", (4, 5))],
    },
    "delivery_late": {
        "English": [("Delivery was more than an hour late and the {dish} arrived cold.", (1, 2)),
                    ("The rider took forever and the order arrived very late.", (1, 2)),
                    ("Late delivery again, the food was cold by the time it came.", (1, 2))],
        "Tamil": [("டெலிவரி மிகவும் தாமதமாக வந்தது, உணவு குளிர்ந்து போயிருந்தது.", (1, 2)),
                  ("ஆர்டர் ஒரு மணி நேரம் தாமதமாக வந்தது, ரொம்ப மோசம்.", (1, 2))],
        "Tanglish": [("Delivery romba late ah vandhuchu, food ellam cold.", (1, 2)),
                     ("Order late ah thaan vandhuchu, rider ku pala thadava call panninen.", (1, 2))],
    },
    "delivery_pos": {
        "English": [("Delivery was quick and the {dish} arrived hot.", (4, 5)),
                    ("The rider was on time and polite, food came hot.", (5, 5))],
        "Tamil": [("டெலிவரி விரைவாக வந்தது, உணவு சூடாக இருந்தது.", (4, 5))],
        "Tanglish": [("Delivery on time vandhuchu, food hot ah irundhuchu.", (5, 5))],
    },
    "packaging_neg": {
        "English": [("The container leaked and the gravy spilled all over the bag.", (1, 2)),
                    ("Packaging was poor, the lid was open and the box was damaged.", (1, 2)),
                    ("The curry container was not sealed and everything leaked.", (1, 2))],
        "Tamil": [("பேக்கிங் மோசம், குழம்பு கசிவு ஏற்பட்டது.", (1, 2)),
                  ("பேக் சரியாக மூடப்படவில்லை, சாம்பார் கசிவு ஆனது.", (1, 2))],
        "Tanglish": [("Packing mosam, gravy ellam leak aachu.", (1, 2)),
                     ("Box seal illa, curry full ah spill aachu.", (1, 2))],
    },
    # Multi-aspect: delivery praised, packaging criticised (week 2's typical review).
    "mixed_good_delivery_bad_packaging": {
        "English": [("Quick delivery this time, but the container leaked and the gravy spilled into the bag.",
                     (2, 3)),
                    ("Delivery was on time and the rider was polite, but the packaging was damaged and the lid "
                     "was open.", (2, 3))],
        "Tamil": [("டெலிவரி விரைவாக வந்தது, ஆனால் பேக்கிங் மோசம், குழம்பு கசிவு ஏற்பட்டது.", (2, 3))],
        "Tanglish": [("Delivery fast ah vandhuchu, aana packing mosam, gravy leak aachu.", (2, 3))],
    },
    # Multi-aspect: food praised, delivery criticised (week 1's typical review).
    "mixed_good_food_late_delivery": {
        "English": [("The {dish} tasted great, but the delivery was very late and it arrived cold.", (2, 3))],
        "Tamil": [("சாப்பாடு சுவையாக இருந்தது, ஆனால் டெலிவரி தாமதமாக வந்தது.", (2, 3))],
        "Tanglish": [("{dish} taste nalla irundhuchu aana delivery romba late.", (2, 3))],
    },
    "price_neg": {
        "English": [("Too expensive for the portion size, the {dish} is overpriced.", (2, 3)),
                    ("The bill had an extra charge that was not on the menu.", (1, 2))],
        "Tamil": [("விலை மிகவும் அதிகம், பில்லில் அதிக கட்டணம் சேர்க்கப்பட்டது.", (1, 2))],
        "Tanglish": [("Bill la extra charge pottanga, romba expensive.", (1, 2))],
    },
    "staff_neg": {
        "English": [("Staff were rude when I asked about my order.", (1, 2))],
        "Tamil": [("ஊழியர்கள் மரியாதை இல்லாமல் பேசினார்கள்.", (1, 2))],
        "Tanglish": [("Staff romba rude ah pesunanga, attitude sari illa.", (1, 2))],
    },
    "staff_pos": {
        "English": [("Friendly staff and polite service, we felt welcome.", (5, 5))],
        "Tamil": [("ஊழியர்கள் மிகவும் நல்ல மரியாதையுடன் பேசினார்கள்.", (4, 5))],
        "Tanglish": [("Staff romba friendly, service super ah irundhuchu.", (5, 5))],
    },
    "app_neg": {
        "English": [("Payment failed on the app and the coupon did not apply.", (1, 2))],
        "Tamil": [("செயலியில் பணம் செலுத்த முடியவில்லை, இரண்டு முறை முயற்சி செய்தேன்.", (1, 2))],
        "Tanglish": [("App la payment fail aachu, kaasu cut aachu.", (1, 2))],
    },
    "neutral": {
        "English": [("Food was okay, nothing special this time.", (3, 3))],
        "Tamil": [("உணவு சாதாரணமாக இருந்தது.", (3, 3))],
        "Tanglish": [("Taste okay thaan, nothing special.", (3, 3))],
    },
    "urgent": {
        "English": [("Felt sick and was vomiting after eating the {dish}.", (1, 1)),
                    ("Found an insect in the {dish}. Disgusting.", (1, 1)),
                    ("Wrong order delivered, I got someone else's food.", (1, 1)),
                    ("I want a refund, otherwise I will complain to FSSAI.", (1, 1))],
        "Tamil": [("சாப்பிட்ட பிறகு வாந்தி வந்தது, உடல்நலம் சரியில்லை.", (1, 1)),
                  ("உணவில் பூச்சி இருந்தது, மிகவும் மோசம்.", (1, 1))],
        "Tanglish": [("Chicken saapta apram vomiting aachu, romba kashtama irundhuchu.", (1, 1)),
                     ("Wrong order vandhuchu, naan order pannathu illa.", (1, 1))],
    },
}

# Reviews per theme in each week. Delivery complaints fall from week 1 to week 2; packaging complaints rise.
WEEK1_MIX = {"food_pos": 26, "delivery_late": 22, "delivery_pos": 6, "packaging_neg": 5,
             "mixed_good_food_late_delivery": 8, "price_neg": 9, "staff_neg": 6, "staff_pos": 4, "app_neg": 6,
             "neutral": 10, "urgent": 8}
WEEK2_MIX = {"food_pos": 30, "delivery_late": 8, "delivery_pos": 16, "packaging_neg": 18,
             "mixed_good_delivery_bad_packaging": 10, "mixed_good_food_late_delivery": 2, "price_neg": 9,
             "staff_neg": 5, "staff_pos": 6, "app_neg": 5, "neutral": 10, "urgent": 6}
LANGUAGE_WEIGHTS = (("English", 0.5), ("Tanglish", 0.25), ("Tamil", 0.25))


def build_week(mix: dict[str, int], start: date, prefix: str, rng: random.Random) -> list[dict[str, str]]:
    rows = []
    for theme, count in mix.items():
        for _ in range(count):
            language = rng.choices([lang for lang, _ in LANGUAGE_WEIGHTS], [w for _, w in LANGUAGE_WEIGHTS])[0]
            text, (lo, hi) = rng.choice(THEMES[theme][language])
            rows.append({
                "date": (start + timedelta(days=rng.randrange(7))).isoformat(),
                "platform": rng.choice(PLATFORMS),
                "rating": str(rng.randint(lo, hi)),
                "review_text": text.replace("{dish}", rng.choice(DISHES)),
                "theme": theme,
                "language": language,
            })
    rng.shuffle(rows)
    rows.sort(key=lambda r: r["date"])
    for i, row in enumerate(rows, start=1):
        row["review_id"] = f"{prefix}-{i:04d}"
    return rows


def write(name: str, rows: list[dict[str, str]], out: Path = HERE) -> None:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["review_id", "date", "platform", "rating", "review_text"],
                            lineterminator="\r\n", extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    (out / name).write_bytes(b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8"))


def scenario() -> dict[str, list[dict[str, str]]]:
    rng = random.Random(20261214)
    week1 = build_week(WEEK1_MIX, WEEK1, "SCN-W1", rng)
    week2 = build_week(WEEK2_MIX, WEEK2, "SCN-W2", rng)
    combined = week1 + week2
    pick = random.Random(7)
    quick = sorted(pick.sample(week1, 12) + pick.sample(week2, 12), key=lambda r: (r["date"], r["review_id"]))
    multi = [r for r in combined if r["theme"].startswith("mixed_")]
    multi += [r for r in combined if r["theme"] in ("packaging_neg", "delivery_pos")][: 30 - len(multi)]
    return {
        "unar-scenario-previous-week.csv": week1,
        "unar-scenario-current-week.csv": week2,
        "unar-scenario-two-weeks.csv": combined,
        "unar-scenario-quick.csv": quick,
        "unar-scenario-multi-aspect.csv": sorted(multi, key=lambda r: (r["date"], r["review_id"])),
        "unar-scenario-tamil-tanglish.csv": [r for r in combined if r["language"] != "English"],
        "unar-scenario-urgent.csv": [r for r in combined if r["theme"] == "urgent"]
        + [r for r in combined if r["theme"] in ("delivery_late", "staff_neg")][:6],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=HERE, help="folder to write to (default: samples/)")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in scenario().items():
        write(name, rows, out)
    print("scenario samples written to", out)


if __name__ == "__main__":
    main()
