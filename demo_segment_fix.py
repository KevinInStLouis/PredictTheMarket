"""
Demo of the new article segmentation logic on your actual data patterns.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from modules.article_processor import ArticleProcessor, ProcessingConfig

# This mimics the exact structure from your articles.txt
SAMPLE_TEXT = """============================================================
TITLE: =?utf-8?B?T2N0LiAyOCAtIDIwMjYgSVQgYnVkZ2V0IHBsYW5uaW5nIHRpcHMg?=

 =?utf-8?B?fCBNaWNyb3NvZnQgYnVuZGxpbmcgdW5kZXIgZmlyZSDigJQgYWdhaW4=?=
SOURCE: CIO Dive <newsletter@divenewsletter.com>
URL: https://link.ciodive.com/view/6297a4fa5d6cb1de470d0d38p4quy.1exh/19988eb2
============================================================

View online | Signup
 
 
CIO Dive
Daily Dive
Oct. 28, 2025 | Today's news and insights for tech leaders
 
 
 
 
1PasswordBROUGHT TO YOU BY - 1Password
 
Your guide to taming SaaS chaos
1Password's latest guide explores proven strategies and tools to manage every app -- yes, even shadow IT. Read the guide.
 
 
 
 
Australian regulators sue Microsoft over misleading pricing structure
 
The consumer watchdog said the vendor failed to disclose the existence of a cheaper Microsoft 365 plan sans Copilot, the latest query into the company's bundling practices.


10 metrics to track enterprise AI success
 
CIOs must help businesses weed out the AI duds as use cases advance beyond pilot projects. Here's what IT leaders are watching.
 
 
2026 budget planning strategies for CIOs
 
Executives can polish up their spending plans for next year by recalibrating AI strategies, cutting waste and bolstering security spending.

============================================================
URL: https://www.wired.com/ai-issue/
============================================================

Skip to main content
AI OF A
THOUSAND FACES
Hundreds of millions of people use it. Trillions of dollars fuel it. In 2025, the conversation around AI turned from what it could be to what it is: Large language models are now everywhere, in our schools and our homes, on therapist couches and government computers. We feed it our data, and tell it our secrets. The world is collectively engaged in a live experiment, with few controls and almost no regulation; the best-case and the worst-case scenarios all seem to end with our planet being forever transformed.

WIRED can't tell the future, but we can try to make sense of it. Behold: 17 readings from the furthest reaches of the AI age.

Interactive Design & Development Tim Klimowicz
Illustration Jérôme Berthier
Art Direction & Design Anjali Nair, Oliver Hazelwood
WIRED
WIRED is obsessed with what comes next. Through rigorous investigations and game-changing reporting, we tell stories that don't just reflect the moment-they help create it. When you look back in 10, 20, even 50 years, WIRED will be the publication that led the story of the present, mapped the people, products, and ideas defining it, and explained how those forces forged the future. WIRED: For Future Reference.
More From WIRED
SubscribeNewslettersLivestreamsTravelFAQWIRED StaffWIRED EducationEditorial StandardsArchiveRSSSite MapAccessibility Help
Reviews and Guides
ReviewsBuying GuidesStreaming GuidesWearablesCouponsGift Guides
AdvertiseContact UsManage AccountJobsPress CenterCondé Nast StoreUser AgreementPrivacy PolicyYour California Privacy Rights
Ac 2026 Condé Nast. All rights reserved. WIRED may earn a portion of sales from products that are purchased through our site as part of our Affiliate Partnerships with retailers. The material on this site may not be reproduced, distributed, transmitted, cached or otherwise used, except with the prior written permission of Condé Nast. Ad Choices

============================================================
TITLE: Oct. 28 - The perpetual presence of skeletons | Target needs a holiday win
SOURCE: "Retail Dive: Holiday Edition" <retail@divenewsletter.com>
URL: https://link.retaildive.com/click/42211831.50139/aHR0cHM6Ly93d3cuaW5kdXN0cnlkaXZlLmNvbS8/6297a4fa5d6cb1de470d0d38Bc6e337cd
============================================================

Informa Tech Target Logo
|
CX Dive
Grocery Dive
Marketing Dive
Supply Chain Dive
Explore our brands
Informa Tech Target Brands
Retail Dive
Deep Dive
Podcasts
Library
Events
Press Releases
Topics 
search
Sign up
Search
Search
 searchclose search
Operations Marketing Technology DTC Distressed Retail Department Stores Executives Financial News Trends E-Commerce
How skeletons transcended Halloween
Once a standard spooky time decoration, these figurines now play sports, walk their dogs and otherwise hold court in yards year-round.

Published Oct. 28, 2025
Cara Salpini's headshot
Cara Salpini
Senior Editor
Share this article
Share
License this article
License
Set preferred source
Add us on Google
A skeleton walks a skeleton pet in a yard.
A skeleton walks a skeleton pet in a yard in Northern Virginia in November, 2024. Cara Salpini/Retail Dive
In today's day and age, you don't need a calendar to tell you what holiday is right around the corner. Look instead, good people, to your neighbor's skeleton display.

Once thought of as purely Halloween decor, skeletons have become so much more than that - and are staying in yards oh so much longer. One group of skeletons in a Denver yard this year welcomed the back-to-school season with a tableau that spoke to the sentiments of parents, students and more on returning for another year.

Skeletons in a back-to-school tableau in a yard.
Skeletons displayed in a back-to-school tableau in a yard in Denver in August 2025.
Cara Salpini/Retail Dive
 
Another in early October in Virginia showed a group of six skeletons playing a game of flag football, complete with jerseys. One commenter on a Reddit thread about year-round skeleton decor postulated that "skeletons are the new gnomes."

They might be right. PwC U.S. Consumer Markets Industry Leader Ali Furman said sales of skeletons outside of the Halloween season are up 20% over a three-year period on Amazon.

But with werewolves, witches, spiders and pumpkins to choose from, what has earned skeletons this venerated spot?

A 12-foot impact
When inspecting the skeleton craze, most people point to the launch of Home Depot's 12-foot skeleton, affectionately called Skelly, in 2020. Reddit teems with posts detailing the joys and trials of owning a 12-foot skeleton. What is your Skelly's latest outfit? What to do about Skelly thieves? Thoughts on the neighbors leaving it out year-round?

Lisa Morton, author of "Trick or Treat: A History of Halloween," couldn't even nab one the first year Skelly came out. She notes that for some people, leaving Skelly up is purely practical: Assembling and dissembling a 12-foot skeleton gets old fast. At $300 at full price, they're also expensive. Why not benefit a bit longer from the investment?

It's not a coincidence that the success of the 12-foot skeleton came during the height of the pandemic, according to Morton. "In 2020, there were a lot of fears that there would be no Halloween that year. And people were talking about things like handing out candy via six-foot-long tubes."

A skeleton dressed for winter in a yard.
A giant skeleton decorated for winter in a yard in Northern Virginia in December 2023.
Cara Salpini/Retail Dive
To some, buying Skelly and proudly displaying it on the front lawn that year was a symbol: this house is showing up for Halloween. Aubrey Horowitz, merchant of decorative holiday at The Home Depot, told Retail Dive in an email that Skelly was "flying off the shelves" in 2020, attributing it to "a time when people were eager to find joy through decor."

Since then, The Home Depot has introduced characters like Skelly's dog and cat, and a new "Ultra Skelly" that allows shoppers to record their own voices into the giant figurine.

Morton expected this last innovation to cause more of an uproar than it did, as it's an oft-discussed desire in the Halloween decorating community.

More broadly, though, the fandom around yard skeletons - big and small - remains strong.
Keep up with the story. Subscribe to the Retail Dive free daily newsletter
Email:
Work email address
Sign up
"The rise of year-round skeletons is part of the broader 'spooky season' trend - consumers are holding onto what makes them happy for longer," PwC's Furman said via email, noting that shopping for the season often begins in July and August now. "The appeal of 'spooky' is that it's playful, nostalgic, and a little rebellious."
"""

proc = ArticleProcessor(config=ProcessingConfig())
articles = proc._fast_segment_by_separators(SAMPLE_TEXT)

print(f"Extracted {len(articles)} articles\n")
for i, art in enumerate(articles, 1):
    print(f"{'='*60}")
    print(f"Article {i}")
    print(f"{'='*60}")
    print(f"TITLE: {art['title']}")
    print(f"SOURCE: {art['source']}")
    print(f"CONTENT LENGTH: {len(art['content'])} chars")
    print(f"CONTENT (first 500 chars):")
    print(art['content'][:500])
    print()
