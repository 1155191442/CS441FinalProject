# Audit decision log (read after every context compaction)
Input = title + scrubbed `text` only. Never look at label/source/removed. Quote must be exact substring of title or text, <=20 words.
Order of precedence: free_for_review > bought > other > unstated.

## acquisition
- bought: "I bought/purchased/ordered" THIS product (or "another one of these", "a second one"), a price I paid ("Paid about $50", "worth the $7"), returning it / refund / return form, "first ... purchase", crowdfunding backer, "dropped the money", "snagged it from CL for a steal", "value for my money", "treated myself", "WASTE of $200".
- NOT bought (=unstated): bought a different item; "for the price", "good buy", "buy it", "I would buy again", "I got this", "I received it", "it arrived", "shipping was fast", "I'm planning to buy another", implied purchase without saying it ("decided to try it", "my mind was made up", "I thought I'd buy").
- free_for_review: sent/provided by maker/seller for review or test, sample/review unit, Vine, "reviewing on request", "promotional gift from <brand>", "received as a free gift to test", discount for review, asked/selected to review. Free replacement for a defect is NOT free_for_review (unstated).
- other: gift from friend/relative ("Christmas present", "gift from my brother"), prize, bundled with another purchase ("came bundled with the phone"), employer.
- A household member: "my husband bought" = bought.
## time_owned (longest stated, updates included)
- under_2_weeks: "just arrived", "today", "a few days", "about a week", "for the night", "a couple hours", "out of the box ..." first impressions, "first time using it was ...", "the next day" update, "72 hours burn in".
- 2_weeks_to_3_months: "a couple of weeks", "after 2 weeks", "a few weeks", "about a month", "several weeks", "two months", "less than two months", dated span of 1-3 months.
- over_3_months: "several months", "6 months", "a year", "since 2001", dated span > 3 months.
- unstated: "for a while", "so far", "many days", "limited time", future plans, dates without a span.
## has_later_update: UPDATE/Edit/Update/dated addition/"Up date"/"THE NEXT DAY" addition.
- "months later" (no number) -> 2_weeks_to_3_months.  Use of an hour/afternoon on day one counts as under_2_weeks.  "I gave it to my son to test" = unstated.
- "a few months"/"several months" -> over_3_months. "if I had known ... I would have bought it" (implies not bought) -> unstated, note it. "when this became available I chose it" (Vine-like but not explicit) -> unstated.
- Note artefacts like a text starting "That being said, I always try to be fair, honest..." (scrub left a seam) in NOTES.  "sent it back"/"returned it" = bought.  "I ordered X at the same time" (this item implied) = bought.
- Number of uses ("dead after two uses", "used it twice") is not a time -> unstated.  "about 3 months" -> 2_weeks_to_3_months.  Multiple events adding up but no stated span -> unstated.
- "thank <brand> for picking me" (selected for product program) -> free_for_review, consistent with Turbine Challenge.
- "picked up/pick up" alone is NOT bought (387, 1059); with a price paid or store purchase context (price matched, for $20) -> bought.
- "had/seized the opportunity to receive" (Vine-like) -> unstated but list as strong_free_hint in NOTES. Maker "contacted me" + "give it a try" -> free_for_review.

- 'I also purchased <other item>' with 'got this' -> bought (the 'also' entails this item was purchased) [k=1566]
