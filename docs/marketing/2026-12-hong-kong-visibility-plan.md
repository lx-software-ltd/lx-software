# Every neighbourhood: Hong Kong visibility plan, December 2026 to September 2027

**Owner**: the Executive Board (CEO chairs, CMO runs growth, CTO runs the product work)
**Approver**: the founder
**Window**: Friday 4 December 2026 to Thursday 30 September 2027
**Status**: A proposal. Nothing in this document has been applied. No board setting was changed, nothing was posted, and no product code was written. It sits on top of `2026-12-stanley-launch-campaign.md`, which stays in force for Stanley.

## 1. The plan on one page

**The goal.** A Hong Kong parent who looks for something for a child near
home finds a Siu Tin Dei page, and every organiser on the site knows how
many families we sent them. The second half is what makes a placement
worth buying later.

**The problem.** The site is honest and small: 122 listings in one
village are open and indexable. The catalog has 1,567 activities and 123
neighbourhoods. At one neighbourhood every five weeks, the last one opens
in about twelve years. Posting more will not fix that. The unit of
rollout has to change (§3).

**The bet.** Visibility that lasts comes from three things that keep
working after the work is done, not from the feed:

1. **Pages that answer a neighbourhood question** in English and 繁體中文,
   for Google, Bing and the AI assistants. Classbee, the nearest
   competitor, says most of its parents arrive from Google.
2. **Organisers who link to and share their own page.** There are 1,408
   of them in the catalog. Each has customers, a website and an Instagram
   account. They are the distribution network and the future buyers.
3. **Parents who forward one useful list a week.** WhatsApp is where a
   Hong Kong parent decides what to do on Saturday.

Press, partners and street work amplify those three. Paid advertising
stays off, as the founder directed on 3 December 2026.

**The path to a sale.** Organisers pay for proof, not for promises.
From February every listed organiser gets a monthly note saying how many
families saw their page and tapped through. The first labelled featured
slots are tested in the Easter camps guide (after the February date the
founder set), and sold in the Summer Camp Guide 2027, which is the one
moment in the year when every Hong Kong parent searches for the same
thing.

**The five things only the founder can do in the next ten days.**

1. Decide the rollout unit in §3 (decision D1).
2. Verify the site in Google Search Console and Bing Webmaster Tools and
   submit the sitemap (§12, day 1). There is no Google verification
   record on the domain today.
3. Paste the directive block in §8.1 into the board brief, if D1 is
   agreed.
4. Approve the first batch of "you are listed" notes to Stanley
   organisers. The pipeline shows 0 organisers contacted.
5. Post the first nine Instagram squares. The feed is empty and the
   profile is linked from the site.

## 2. Where we stand on 4 December 2026

Read from the live site, the board and both repositories on this date.

| | Figure |
| --- | --- |
| Open area | Stanley, live since the evening of 2 December |
| Pages in the sitemap | 274 (122 listings and 10 category pages, each in 2 languages, plus home, about, hub, privacy, terms) |
| Catalog | 1,567 activities, 1,408 organisers |
| Catalog quality, all areas | completeness 37%, photos 9%, prices 9%, schedules 37%, map point 91% |
| Catalog quality, Stanley | 127 activities, completeness 66%, photos 86%, prices 37%, schedules 54% |
| What the catalog is made of | kindergartens 960, playgrounds and parks 171, libraries 103, pools and pitches 71, indoor play 46, music dance drama 44, eat with kids 36, swimming 29, art 29, sports 26, outdoors 21, tutoring 8 |
| Last 7 days | 68 listing views, 0 contact taps |
| Organiser pipeline | 74 discovered, 7 qualified, 0 contacted |
| Social | Instagram feed empty, 0 posts scheduled on any channel for the next 7 days |
| Search engines | no `google-site-verification` record on the domain, no Bing verification file |

**What already works in our favour.**

- The search plumbing is in place: sitemap with both languages, canonical
  links, structured data on every listing, `llms.txt`, AI search crawlers
  allowed, an IndexNow script, consent-gated analytics, and
  `utm_source=siutindei` on every link out to an organiser.
- The board can already draft posts, render cards, send approved
  outreach, import catalog rows, run a newsletter with double opt-in, and
  open pull requests on the product through the engineering runner.
- Every staff seat is active.

**What is missing.** Each item is a work order in §7 or §8.

- No page for a neighbourhood, a district, an age, or a neighbourhood and
  category together. Those are the queries parents type.
- Nowhere to publish an article. The board plans two search articles a
  week and the product has no route that renders them.
- No newsletter form on the site. The board's public subscribe route has
  no caller.
- No way for a parent outside Stanley to say "tell me when you open here".
- No "this is my organisation" or "suggest a correction" on a listing.
- No WhatsApp share button. No link preview image per page.
- Nothing an organiser can put on a counter, a website or a story.
- No number we can show an organiser about their own page.

**Small leaks to close this week.**

- One story from 2 December is still marked scheduled and links to
  `/news/siu-tin-dei-updates`, which does not exist.
- The board crawler tells every site it visits to read
  `https://siutindei.com/bot`, which returns 404.
- The GitHub description of the product still says "searching and
  booking". The site says the opposite.
- The daily review digest has no recipient.
- Ten outreach approvals were rejected and none was sent. The reason
  needs to become a lesson for the prospector, or the sequence needs
  rewriting.

## 3. The decision that shapes everything: the unit of rollout

The founder's rule is one neighbourhood at a time, with honest data. It
is the right rule for classes. It is the wrong unit for a city.

| Option | What it means | Result |
| --- | --- | --- |
| A. Keep one neighbourhood at a time | Repulse Bay in January, then the next | Honest, slow. Hong Kong-wide visibility never arrives. |
| B. Two speeds (recommended) | Public places open across Hong Kong when each listing meets a quality bar. Classes and camps open cluster by cluster, parent-checked, as today. | Honest and city-wide within four months. |
| C. Open everything now | Flip the scope to all areas | Fails our own rule. Other areas are 27% to 51% complete with almost no photos. Thin pages put the whole domain at risk under Google's scaled-content policy. |

**Option B in detail.**

- **Layer 1, places, Hong Kong-wide.** Playgrounds, parks, libraries,
  pools, pitches and beaches from the LCSD and other official data: 345
  rows are already imported. They are public, stable and free, and a
  parent in Tuen Mun gets a useful answer on day one. Each page is marked
  "From official records" with the source and date. That label is
  separate from Parent-Verified and never borrows it. A place is opened and indexed
  only when it has a name in both languages, an address, a map point,
  opening hours, facilities and at least three other open places within
  walking distance to show beside it.
- **Layer 2, classes and camps, by cluster.** The existing ready rule
  stays: 80% of classes and camps complete and 50% of organisers
  verified. The unit grows from a village to a cluster of neighbourhoods
  that parents treat as one area. The board design already expects this
  ("Stanley, then the rest of Southern, then Hong Kong Island, then
  everywhere").
- **The catalog has to grow first.** About 600 rows are not
  kindergartens, and only about 160 of those are classes (music, art,
  swimming, sports, outdoors, tutoring). Before a cluster opens, the
  board's discovery and import run on its neighbourhoods until the ready
  rule can be met. That is why the classes layer cannot be rushed.
- **Order of clusters.** Southside first (Stanley, Repulse Bay, then
  Aberdeen, Ap Lei Chau, Wong Chuk Hang and Pok Fu Lam). After that the
  next cluster is the one parents ask for (§5.5, "Next stop"), not the
  one next door.
- **Kindergartens** are 61% of the catalog and are not opened as a layer
  yet. Kindergarten search is crowded and our rows add nothing a parent
  cannot find elsewhere. They become useful later as anchors ("near this
  kindergarten after 3 pm").

**What the public sees.** A page called "Where we are open" with the
eighteen districts: open, next, and how many families have asked for
each. The site stops looking like a Stanley site with a Hong Kong title
and starts looking like a Hong Kong site that is honest about its
progress.

If the founder prefers Option A, sections 5.2 to 5.8 still hold. Only
§7 items S10 and S11 and the Phase 2 dates in §6 fall away, and the
targets in §10 should be halved.

## 4. How visibility compounds

Every channel in §5 is judged by one question: does the work still bring
a family next month without anyone touching it?

| Asset | Compounds because | What we own at the end |
| --- | --- | --- |
| Pages | A page that ranks keeps ranking | Search traffic by neighbourhood and season |
| Organisers | A link or a counter card stays up | Backlinks, referrals, and a relationship with every future buyer |
| Parents | A list that was useful once is opened again | Subscribers and a WhatsApp habit |

Feed posts do not compound. They are the shop window: proof to a parent
or an organiser who checks us out that the list is alive. The board keeps
the window dressed. The founder's hours go to the three assets.

## 5. Channels: every one, with a verdict and the first step

Verdicts: **now** (start in December), **build** (needs a work order
first), **later** (named trigger), **no** (with the reason).

### 5.1 Search and AI assistants

| Channel | Verdict | Exactly how |
| --- | --- | --- |
| Google Search | now | Founder adds a Domain property for `siutindei.com` in Search Console (one TXT record in DNS), submits `https://siutindei.com/sitemap.xml`, and requests indexing for the home page, the hub and the ten category pages in both languages. Check "Pages" after seven days. |
| Bing, Yahoo Hong Kong, DuckDuckGo | now | Bing Webmaster Tools, "Import from Search Console". Confirm the `INDEXNOW_KEY` variable is set in the product's production environment so each deploy pings new pages. Bing's index also feeds ChatGPT search and Copilot. |
| AI assistants | now | Nothing to build. Once a week the data-analyst lists visits whose referrer is an assistant. In March, raise the 200-link cap in `llms.txt` or split it by area (S14). |
| Neighbourhood and category pages | build | S7. One page per open neighbourhood, and one per neighbourhood and category when at least three listings exist. Never below three. |
| Guides | build | S8. Evergreen and seasonal articles made from catalog data: "Rainy day in Stanley with a toddler", "Easter camps on the Southside 2027". Each one links to listings and is linked from them. |
| Dated camps as events | build | S15. Holiday camps carry dates in structured data so they can show as rich results. |
| Backlinks | now | Come from §5.2 (organisers), §5.6 (press) and §5.7 (partners). No link buying, no directory spam. |
| Google Business Profile | no | An online-only directory is not eligible. Do not invent an address. |
| Wikidata entry | later | After two independent press mentions. Not Wikipedia. |
| Startup listings (StartmeupHK and similar) | later | Free, one hour, one backlink each. February. |

Search terms to own first, in both languages: "things to do with kids in
Stanley", "赤柱 親子好去處", "swimming class Stanley", "赤柱 游泳班", "playground
Repulse Bay", "淺水灣 遊樂場", then the same pattern for every open
neighbourhood. The market-analyst keeps the list and adds the queries
Search Console shows.

### 5.2 Organisers as distribution

This is the channel no competitor uses well, and it is the same list as
the sales pipeline.

| Step | Verdict | Exactly how |
| --- | --- | --- |
| "You are listed" note | now | One short email from `partnerships@` to each Stanley organiser: here is your page, it is free, tell us what is wrong. No ask. The prospector drafts, the founder approves the batch. Existing rules hold: no public bodies, no members-only clubs, no schools' internal programmes, Stanley only until the founder widens. |
| Walk-in | now | The founder visits twelve Stanley businesses with the page open on a phone. Already in the Stanley campaign. Each visit ends with one question: "is anything wrong on your page?" |
| Correct or claim | build | S6. A link on every listing: "Run this place? Tell us what to fix." It opens an email to `partnerships@` with the listing in the subject. A form comes later. |
| Listing kit | build | B3. For each organiser the board renders a QR code to their page, a "Find us on Siu Tin Dei 小天地" badge, and one square card to repost. Sent as a link in the second note. |
| Link from their site | now | Ask once, in the kit note: "If you link to your page from your website, parents can see your timetable next to the map." The link is natural and helps both sides. |
| Instagram collaboration | now | When a "meet the neighbour" spotlight is approved, the community-manager asks the organiser to accept it as a collaborator post so it appears on both profiles. |
| Monthly page report | build | B2. "Your page in January: 84 families viewed it, 9 tapped WhatsApp, 6 opened your website." Sent on the first Tuesday of each month. This is the bridge to §9. |
| Founding organiser mark | now | Already in the Stanley campaign ("Founding 50"). Extend the same offer to the first organisers in each new cluster. |

Rules that keep this legal and welcome: every email carries the sender's
name, a postal address, a phone number, a contact email and a working
unsubscribe, and an unsubscribe is honoured within ten working days
(Unsolicited Electronic Messages Ordinance). The provider-success seat
checks the footer of every template before the first send.

### 5.3 Parent communities

| Channel | Verdict | Exactly how |
| --- | --- | --- |
| WhatsApp class and estate groups | now | The Thursday List. Every Thursday at 20:00 the board produces a copy pack: five lines, one link, in English and 繁中. The founder forwards it to their own groups and to two parents per neighbourhood who agreed to forward it. Nobody is added to anything. |
| WhatsApp Channel | now | The founder creates "Siu Tin Dei 小天地" as a Channel (one-way, followers stay private). The same Thursday List goes there. The link sits in the site footer and the Instagram bio. |
| Facebook groups | now | Southside Mums first, then one group per cluster as it opens (Pokfulam Mums, Kennedy Town Mums, Sai Kung Mummies, Tai Wai Moms and so on), and Hong Kong Moms for city-wide guides. The founder joins as a parent, reads the rules, and answers questions with the specific listing link. Ask the admin before any post that is not an answer. One helpful answer a day beats one announcement a month. |
| Baby Kingdom, GeoExpat, Reddit r/HongKong | later | Same answer-first rule, from cluster three onward when there is an answer for most districts. The community-manager prepares answers as copy packs. |
| Neighbourhood parent editors | build | Two volunteer parents per cluster who check listings and forward the list. They are how the 50% verified rule is met outside Stanley. Thanked by first name on the area page if they wish. |
| "Mark our homework" | now | Already in the Stanley campaign. Repeat in each cluster's opening fortnight. |

Each group and forum, with the rule it publishes, is in
`2026-12-free-reach-plan.md` §4.1. That document corrects two rows
here: forums are open now for answers and never for an announcement, and
Hong Kong Moms sells its business posts, so it is for member answers
only.

### 5.4 Our own social accounts

| Channel | Verdict | Exactly how |
| --- | --- | --- |
| Instagram feed and stories | now | Board plan as set: 4 posts and 5 stories a week. First job is nine squares so the profile is not empty. No photographs of children, ever. |
| Instagram reels | later | From February: 15-second walk-throughs of a place with no children in frame, filmed by the founder on a visit already planned. One a week at most. |
| Facebook Page | now | Mirror of Instagram. It exists so the founder can act in groups as a real person with a real Page behind them. |
| Threads | build | Widely used in Hong Kong and it rewards plain text. Founder voice, three short notes a week drafted by the content-marketer. Needs B6 to appear as a copy pack. |
| Xiaohongshu | later | Copy packs already exist. Start with the Summer Camp Guide. Traditional Chinese only unless D5 changes. |
| LinkedIn | now | Not for parents. One founder post a month about building the directory reaches organisers, partners and journalists. The admin console already drafts these. |
| YouTube | later | Shorts reuse the reels. Start only if reels earn views. |
| TikTok | no | Not available in Hong Kong. |
| Telegram, Signal, LINE | no | Parents here are on WhatsApp. |

### 5.5 Audience we own

| Channel | Verdict | Exactly how |
| --- | --- | --- |
| Parents' newsletter | build | S4. A one-field form in the footer and after a search. It calls the board's existing subscribe route (double opt-in from `news@`). The Thursday List is the issue. |
| "Next stop" waitlist | build | S4 and B10. A parent outside an open area picks their neighbourhood and leaves an email. The count per neighbourhood is public on "Where we are open". The next cluster is chosen by this count, and the count is the first thing an organiser there hears from us. |
| Organisers' newsletter | build | B2 is the monthly report. Once a quarter it carries one page of what parents searched for and did not find. |
| RSS for guides | build | Part of S8. Costs nothing and feeds aggregators. |

### 5.6 Press and data stories

Editors do not cover a new directory. They cover a number.

| Story | When | Source |
| --- | --- | --- |
| "Made in Stanley": a parent maps one village | December | Southside magazine, community pages. In the Stanley campaign. |
| Playgrounds per 1,000 children, by district | March | LCSD rows in the catalog and census figures. Needs layer 1. |
| What a week of summer camp costs in Hong Kong, 2027 | mid-May | Prices in the catalog. Needs price coverage above 60% for camps. |
| Where the free things are: a map of no-cost activities | August | Catalog filter. |

How: the market-analyst builds the table and method note, the
content-marketer writes a 300-word summary in both languages with one
chart, and the founder sends it personally to the editor of each title,
one at a time, starting with the one most likely to say yes.

- English: Sassy Mama, Little Steps Asia, The HK HUB, Honeycombers,
  Localiiz, Hong Kong Living, Time Out, SCMP.
- Chinese: Oh!爸媽, Sunday Kiss, MamiDaily, 親子頭條, TOPick, HK01,
  U Lifestyle, Baby Kingdom.
- Radio: pitch the summer camp cost story to parenting programmes in May.

No payment for coverage. Advertorials are paid advertising under the
3 December directive.

The outlet list above was checked on 5 December 2026 and four names in
it are out of date: Localiiz is inactive, the Southside print magazine
appears to have stopped, 親子頭條 is now MamiDaily's own section, and
Baby Kingdom has the same owner as MamiDaily. The corrected list, with
the tip line each outlet publishes and the order to write to them, is in
`2026-12-free-reach-plan.md` §2 and §4.2.

### 5.7 Partnerships

| Partner | Verdict | Exactly how |
| --- | --- | --- |
| Stanley Plaza and the shops in it | now | In the Stanley campaign. Ask for a counter card and a mention on the mall's family page. |
| Children's charities and centres (YMCA, YWCA, BGCA, HKFYG, Caritas, Playright) | later | From February. They run hundreds of low-cost classes. Offer accurate free listings and a page for each centre, and ask for a link on their centre pages. Email the centre manager, not head office. |
| Sports associations | later | Many keep a "find a club" page. Offer our neighbourhood page as the parent-friendly version. March. |
| Kindergartens | later | A printable one-page sheet, "After school near us", made from the neighbourhood page. Offered in person in Stanley first. Needs D9 because the outreach rules exclude schools' own programmes. |
| Estates and clubhouses | later | One poster on the noticeboard with written permission from the management office. Start with the estates the parent editors live in. |
| Clinics, dentists, bookshops, toy shops, children's hairdressers, cafes | now | Counter card with a QR code. Stanley now, then each cluster. |
| Relocation agents, serviced apartments, newcomer groups | later | A "new to the neighbourhood" page per cluster. Useful to them, a link for us. April. |
| Churches and community halls | later | Same counter card. Ask in person. |
| Public bodies (LCSD, libraries, District Offices) | no | Excluded by the outreach rules. We use their open data and credit it. |

A gathering for Stanley's small organisers, with a local non-profit as
host, is set out in `2026-12-stanley-gathering.md`. It is an idea until
the founder decides on 31 January 2027.

### 5.8 On the street

| Channel | Verdict | Exactly how |
| --- | --- | --- |
| Stickers and the holiday trail | now | In the Stanley campaign, 19 December to 3 January. |
| Counter cards and posters | now | Only with written permission from the owner of the wall. Unauthorised posters carry a fine. Each location gets its own QR code so the data-analyst can see which wall works. |
| A table at Stanley Plaza or the market | now | Two hours on a Saturday in an opening fortnight. In the Stanley campaign. |
| School fairs | later | Spring fairs, March to May. A table costs little and the audience is exact. One per cluster. |
| Baby and education expos | later | Visit, do not exhibit. The children's education fair at the Convention Centre on 19 to 21 February 2027 is a hall full of organisers. The founder walks it with the catalog open and collects corrections and contacts. |
| Lucky draws | no | Needs a licence applied for two weeks ahead and attracts the wrong crowd. The sticker trail does the same job without one. |
| Letterbox flyers, minibus, MTR, outdoor | no | Paid, and not measurable at this size. |

### 5.9 Parked: anything paid

Meta ads, Google Ads, boosts, sponsored articles and creator fees stay
off. Proposed trigger to revisit, for the founder to accept or strike
(D7): on Saturday 1 May 2027, look at the Summer Camp Guide. If it has at
least five paying featured organisers and organic reach is short of the
§10 target, consider a capped test funded only from placement income.
Unpaid visits by parent creators to a place we list are organic and may
start in March, with the same no-children-in-frame rule on our accounts.

## 6. Calendar

| Phase | Dates | Theme | Must be true at the end |
| --- | --- | --- | --- |
| 0 | 4 to 13 Dec 2026 | Close the leaks, switch on measurement | Search Console and Bing verified. Nine squares on Instagram. First organiser notes sent. D1 decided. |
| 1 | 14 Dec to 31 Jan | Win the Southside, build the engines | Stanley campaign targets met. Repulse Bay gate on 2 January, open on 9 January. S2 to S9 shipped. Monthly organiser report built, first send on 2 February. |
| 2 | 1 Feb to 31 Mar | Places across Hong Kong, first seasonal guide | Layer 1 open in all 18 districts. Chinese New Year guide live by 18 January, Easter camps guide live by 22 February. Rest of the Southside open. First featured pilot run. Expo walked. |
| 3 | 1 Apr to 30 Jun | The Summer Camp Guide 2027 | Guide live by 12 April and updated weekly. Two more clusters open, chosen by the waitlist. Camp cost story pitched mid-May. First placements sold. |
| 4 | 1 Jul to 30 Sep | Summer use, then the new term | New-term classes guide live by 2 August. Placement review and a year-two price list. |

Dates that drive the calendar: Christmas break from about 24 December to
2 January, Lunar New Year on 6 February, Easter break from about
24 to 31 March, summer holiday from about 9 July to 31 August. Parents
search four to eight weeks ahead of each. A guide published after that
window is a year early.

Call for camp dates: on Monday 1 March the prospector's note to every
organiser we list changes to "send us your Easter and summer dates and we
will add them free". That fills the guide and opens the conversation
that §9 needs.

## 7. Work order for the siutindei repository

Zones are from the product's `docs/architecture/zones.md`. "Runner" means
the board's engineering runner can do it in one task (under 400 changed
lines, no protected path, merge to `staging`, founder promotes).

| # | Item | Zone | Who | Notes |
| --- | --- | --- | --- | --- |
| S1 | Repository description and homepage on GitHub | none | founder | Settings, one minute. "A free directory of children's activities in Hong Kong." |
| S2 | `/bot` page | green | runner, `fix` | A static `public/bot/index.html` that says who the crawler is, what it reads, and how to opt out. |
| S3 | Search engine verification | none | founder | DNS record, no code. |
| S4 | Newsletter and "Next stop" form | green | runner, `feature` | Footer and the out-of-area state of search. Posts to the board's public subscribe route. Add that origin to `connect-src` in `apps/public_www/scripts/inject-csp-meta.mjs`. Update the privacy page in the same change. Depends on B10 for the neighbourhood tag. |
| S5 | WhatsApp share button | green | runner, `feature` | On listings, category pages and guides. Prefilled text in the page language, link tagged `utm_source=whatsapp&utm_medium=share`. |
| S6 | "Run this place?" and "Something wrong?" links | green | runner, `feature` | Email links to `partnerships@` and `hello@` with the listing in the subject. |
| S7 | Neighbourhood pages | green | human or two runner tasks | `/[locale]/areas/[area]/` and `/[locale]/areas/[area]/[category]/`. Open areas only, three listings minimum, short written introduction, map, list, breadcrumb and list structured data, both languages in the sitemap. Reads `shared/home_wizard` and does not edit it. |
| S8 | Guides | green | human for the route, then runner `content` | `/[locale]/guides/[slug]/` rendering Markdown from `content/guides/`. Article structured data, sitemap, RSS. After this the board's two articles a week have a home. |
| S9 | Link preview image per page | green | runner, `feature` | Built at export: name, neighbourhood, brand colours. Today every listing without a photo shares the same default picture in a WhatsApp forward. |
| S10 | Layer 1 scope | yellow, may reach red | human, plan first | Lets official-source places be open outside the class scope. Touches the scope gate and the snapshot. Write the plan under the product's `docs/plans/` and update `data-quality.md` with the per-listing bar in §3. |
| S11 | "Where we are open" page | green | runner, `feature` | Districts, state, waitlist counts read at build time. |
| S12 | For organisers page | green | runner, `feature` | Free to list, how to correct, the kit. Says nothing about paid placement, so `honest-copy.test.ts` stays green. |
| S13 | Badge and link snippet | green | runner, `feature` | Static SVG and three lines of HTML on S12. |
| S14 | `llms.txt` beyond 200 listings | green | runner, `fix` | Before layer 1 opens. |
| S15 | Dates on camps | yellow | human | Structured data for dated sessions. Needs schedule data to be reliable first. |
| S16 | Age and "free" pages | green | runner | Only when each has three or more listings and its own introduction. April. |
| S17 | Featured slot | red in part | human | Not before February. Needs `decisions.md` §15 changed by the founder, the honest-copy test updated, and a labelled slot that never alters default order or the Parent-Verified mark. The pilot can run from a dated JSON list of listing ids per guide, with no database change. |

Order: S1 to S3 this week. S5, S6, S9 and S2 are four small runner tasks
for the week of 7 December. S4 and S8 the week after. S7 before the
Repulse Bay opening so it opens with its own page. S10 and S14 in
January. S11 to S13 by the end of January. S15 and S16 in March.

New short addresses without a language prefix (for example `/guides`)
need a line in the CloudFront path function, which is infrastructure and
red. Use the prefixed addresses in every link until a human adds them.

## 8. Playbook for the Executive Board

### 8.1 Directive block for the brief

Proposed text. It adds to the existing directives and removes none.

> **Visibility plan, December 2026 to September 2027.**
> 1. The aim is that a parent anywhere in Hong Kong finds a Siu Tin Dei
>    page when they look for something for a child near home, and that
>    every organiser we list knows how many families we sent.
> 2. Three engines, in this order: pages that answer a neighbourhood
>    question; organisers who link to and share their page; parents who
>    forward the Thursday List. Feed posts support these and are not the
>    goal.
> 3. Organic only. Paid advertising stays off as directed on 3 December.
> 4. Two speeds. Public places from official records may open across
>    Hong Kong when each listing meets the quality bar. Classes and camps
>    open by cluster under the ready rule. The Southside is the first
>    cluster. Later clusters follow the waitlist count.
> 5. Never publish a page, post or article about a place that is not in
>    the catalog, and never a page with fewer than three listings.
> 6. Every organiser we list hears from us once, politely, with their
>    page and no ask. Outreach stays inside open clusters until the
>    founder widens it.
> 7. No public mention of paid placement. A featured pilot may be
>    proposed to the founder after 1 February 2027 and not before.
> 8. Report every Monday: indexed pages, search clicks, listing views,
>    contact taps, subscribers, waitlist by neighbourhood, organisers
>    contacted and replied.

### 8.2 Settings to change

| Setting | Today | Proposed | When |
| --- | --- | --- | --- |
| Daily review recipient | empty | the founder's mailbox | now |
| Content pillars | thursday list, meet the neighbour, new this week, seasonal guide, founder note, next stop | unchanged | |
| Content per week | Facebook 4, Instagram 4, stories 5, search articles 2 | unchanged until S8 ships, then keep 2 and require each to target one query from the market-analyst's list | after S8 |
| Catalog focus areas | `stanley` | add Repulse Bay on the gate date, then the Southside areas one at a time | from 2 January |
| Catalog micro-batch | off | on. Focus areas are served first. | now |
| Outreach districts | Southern | unchanged until D3 | |
| Outreach daily cap | 20 | unchanged. Twenty a day is more than Stanley holds. | |
| Watchlist | 14 competitors | add each competitor's area and camp pages for our open clusters, and the camp pages of the parenting titles in §5.6 from March | January |
| Spend caps and ad tools | off | unchanged | |

The stale story from 2 December should be cancelled from the content
screen by the founder.

### 8.3 What each seat does every week

| Seat | Standing job in this plan | Output | Gate |
| --- | --- | --- | --- |
| CEO | Keeps the board on the three engines. Chairs the Monday readout. | One paragraph and the numbers in directive 8 | none |
| CMO | Owns the calendar in §6 and the channel verdicts in §5 | Weekly plan on Sunday | founder approves posts |
| content-marketer | Thursday List, two guides a week once S8 ships, card renders, catalog enrich | Copy packs and drafts | founder approves |
| community-manager | Answers for groups as copy packs, collaborator requests to organisers, parent editor notes | Five prepared answers a week | founder posts them |
| growth-specialist | Link tagging, QR codes per location, share and subscribe rates, one test a fortnight | Test note with a result | none |
| prospector | "You are listed" notes, then the kit note, then the call for camp dates | Approved batch each Monday | founder approves the batch |
| provider-success | Replies and corrections within two working days, footer check, monthly report | Corrections logged as catalog edits | none for edits, founder for sends |
| support | `hello@` and WhatsApp questions, turns each into a missing-listing or correction task | Tasks | none |
| market-analyst | Query list, competitor pages, data stories | One table a month | none |
| data-analyst | Search Console and events into the Monday pack, wall-by-wall QR results, assistant referrals | Weekly attribution | none |
| business-analyst | Cluster readiness against the ready rule and the waitlist, the "open next" recommendation | One page before each gate date | founder decides |
| product-dev and architect | Turn §7 into runner tasks under 400 lines each, in the order given | Groomed backlog on Monday | none |
| engineer-1 and engineer-2 | Run the tasks | Draft pull requests to `staging` | founder promotes |
| CFO and accountant | From April: invoices and a placement ledger | Month-end memo | none |
| CISO and security-analyst | Review S4 for personal data and the privacy text before it ships | One review note | none |

### 8.4 New board capabilities (lx-software work)

Zones are from this repository's `docs/architecture/zones.md`. Yellow
items need a plan under `docs/plans/` and tests first. Red items need the
founder's approval in chat before any write.

| # | Capability | Zone | Why |
| --- | --- | --- | --- |
| B1 | "You are listed" and kit templates in the outreach sequences | yellow | §5.2. Red if the template list sits in `contracts/`. |
| B2 | Monthly page report per organiser from the product's daily listing events | yellow | The proof behind every later sale. Confirm first that the nightly rollup is writing rows. |
| B3 | Listing kit: QR, badge and repost card per listing from the card engine | yellow | §5.2. |
| B4 | Tracked link and QR per poster location | yellow | Already in the Stanley campaign backlog. |
| B5 | "Approve the week" screen for posts and outreach batches | yellow | Keeps the founder's approvals to twenty minutes. Already in the Stanley backlog. |
| B6 | Copy-pack channels for WhatsApp, Threads, forums and press | red | The channel list is in `contracts/board-staff.json`. |
| B7 | Content link check accepts `/areas` and `/guides` | yellow | Otherwise the board refuses its own guides. Ship with S7 and S8. |
| B8 | Read-only Search Console tool for the data-analyst | red | New tool in the registry. Until then the founder exports a CSV on Mondays. |
| B9 | Focus areas outside Hong Kong Island in `board_catalog_focus.py` | yellow | Needed before the third cluster. |
| B10 | Neighbourhood on the public subscribe route and a count per neighbourhood | yellow | The waitlist. Touches the public OpenAPI. |

Order: B7 and B10 with their product halves in December. B1 and B5
before Christmas. B2 and B3 in January. B9 in February. B6 and B8 when the
founder approves the contract changes.

## 9. From visibility to a paid placement

**What competitors charge.** Classbee asks about HKD 45 for 30 days or
HKD 540 a year per listing. KidsClub and Tickikids list for free.
Nobody can sell a basic listing for much. What an organiser will pay for
is a labelled place in front of the right parents at the moment they
choose, with a number that proves it.

**What we would sell, in the terms decisions §15 already sets.** A
labelled featured slot, in its own position, on a guide or a
neighbourhood page, for a season. It never changes the default order,
the category, or the Parent-Verified mark. Founding listings stay free.

| Stage | When | What happens |
| --- | --- | --- |
| 0. Be known | now to January | Every organiser hears from us once and can correct their page. |
| 1. Show the number | from 2 February | Monthly page report (B2). No ask. |
| 2. Pilot | Easter guide, 22 February to 31 March | Three to five featured slots given free to founding organisers in return for a quote and permission to publish the uplift. This is the February test already named in the Stanley campaign. Requires D4. |
| 3. Sell | Summer Camp Guide, April to June | Featured slots for the season. The CFO seat sets the price from three conversations with organisers, as the Stanley campaign says. A figure to test in those conversations: HKD 380 per camp for the season, three slots per neighbourhood and category, half price for founding organisers. |
| 4. Renew | September | A year bundle: summer guide, new-term guide and a neighbourhood slot. |

**Who to ask.** Only an organiser to whom we sent at least ten contact
taps in the previous thirty days. Below that we have nothing to sell
them and asking burns the relationship.

**What must be true before stage 3.** The site sends at least 400
contact taps a month in total, 300 organisers have had at least one
report, and the featured pilot showed a measurable difference. If not,
the summer guide runs free and the sale moves to the new-term guide.

Until the founder changes decisions §15, public copy says only "free to
use, free to list", and placement is discussed in private email only.

## 10. Measures

Targets are proposals. The data-analyst resets them on 4 January with
four weeks of Search Console data.

| Measure | 4 Dec | 31 Jan | 31 Mar | 30 Jun | 30 Sep |
| --- | --- | --- | --- | --- | --- |
| Open listings | 122 | 200 | 600 | 1,000 | 1,400 |
| Pages indexed by Google | unknown | 400 | 1,300 | 2,300 | 3,200 |
| Search clicks a week | unknown | 150 | 1,200 | 5,000 | 6,000 |
| Listing views a week | 68 | 600 | 3,000 | 12,000 | 12,000 |
| Contact taps a week | 0 | 30 | 150 | 700 | 700 |
| Newsletter subscribers | 0 | 300 | 1,200 | 4,000 | 5,000 |
| Waitlist sign-ups | 0 | 150 | 800 | 2,000 | 2,500 |
| Organisers contacted | 0 | 60 | 300 | 700 | 900 |
| Organisers who replied or corrected | 0 | 25 | 100 | 250 | 350 |
| Sites linking to us | unknown | 15 | 60 | 150 | 200 |
| Paying featured organisers | 0 | 0 | 0 | 15 | 30 |

Two numbers decide whether the plan is working: contact taps per week
(parents found something) and organisers who replied (organisers
noticed). Followers and impressions are reported and not chased.

## 11. Founder time and money

**Ten hours a week, at most.**

| When | What | Time |
| --- | --- | --- |
| Sunday evening | Approve the week's posts and the Thursday List | 20 min |
| Monday | Read the pack, approve the outreach batch, promote `staging` | 60 min |
| Tuesday | Two organiser visits or calls | 90 min |
| Thursday 20:00 | Forward the Thursday List | 15 min |
| Daily | One answer in a Facebook group | 10 min a day |
| Saturday, opening fortnights only | Street table or sticker round | 120 min |
| Monthly | One editor pitch, one LinkedIn post, one partner meeting | 120 min a month |

**HKD 2,000 a month, at most.**

| Item | HKD a month |
| --- | --- |
| Stickers, counter cards, permitted posters | 800 |
| Thank-you coffees for corrections and parent editors | 400 |
| Expo entry, fair table, transport | 300 |
| Reserve | 500 |

Search Console, Bing Webmaster Tools, WhatsApp Channels, Threads and the
QR codes cost nothing. The board's model spend runs under its own daily
caps and is not part of this budget. The Stanley campaign keeps its own
one-off budget for its window, less the advertising line that the
3 December directive switched off.

## 12. The first fourteen days

| Day | Founder | Board |
| --- | --- | --- |
| Fri 4 Dec | Decide D1. Search Console and Bing, sitemap submitted. Fix the GitHub description. Cancel the stale story. Set the digest recipient. | Prospector drafts the Stanley "you are listed" batch. Content-marketer drafts nine squares. |
| Sat 5 Dec | Stanley Plaza table (Stanley campaign). Approve the nine squares. | |
| Sun 6 Dec | Approve the week. Paste §8.1 if D1 is agreed. | Sunday plan. |
| Mon 7 Dec | Approve the outreach batch. Create the WhatsApp Channel. | Architect grooms S2, S5, S6, S9 into four tasks. Engineers start. |
| Tue 8 Dec | Two organiser visits. | Provider-success checks the email footer against the ordinance. |
| Wed 9 Dec | Join Southside Mums as a parent and read the rules. | Market-analyst delivers the first query list. |
| Thu 10 Dec | Forward the first Thursday List to groups and the Channel. | Copy pack at 20:00. |
| Fri 11 Dec | Review the four draft pull requests on staging. | Plans for B7 and B10 under `docs/plans/`. |
| Mon 14 Dec | Promote. Approve batch two (the kit note waits for B3). | S4 and S8 start. First Monday pack with search data. |
| Tue 15 to Thu 17 Dec | Visits. Second Thursday List. | Business-analyst drafts the Repulse Bay readiness page for the 2 January gate. |

## 13. Rules and risks

| Risk | Guard |
| --- | --- |
| Thin or near-duplicate pages hurt the whole domain | Three-listing floor, a written introduction per page, layer 1 quality bar, no page for a closed area |
| Wrong details on a listing | "Something wrong?" on every page, corrections within two working days, parent editors, source and date shown on official-record pages |
| Outreach read as spam | One note, no ask, full sender details, unsubscribe honoured, founder approves batches, public bodies and schools excluded |
| Removal from a Facebook group | Answer-first, admin asked before any post, founder as a real member |
| Personal data | Email only on the forms, double opt-in, privacy page updated with S4, no children's data, no photographs of children |
| Posters | Written permission, kept on file by location |
| Generated articles that say nothing | Every guide is built from catalog rows, names real places, and is read by the founder before it merges |
| The board refuses its own work | B7 ships with S7 and S8 |
| Founder hours | The approve-the-week screen (B5). If a week runs over ten hours, street work is dropped first and organiser notes last |
| A competitor copies the neighbourhood pages | They cannot copy the organiser relationships or the parent checks. Keep both ahead of the pages |
| Paid placement damages trust | Labelled, own slot, never the order or the mark. Stated in decisions §15 before the first sale |

## 14. Decisions for the founder

| # | Decision | Recommendation |
| --- | --- | --- |
| D1 | Rollout unit | Option B in §3: places across Hong Kong, classes by cluster |
| D2 | How the next cluster is chosen | By waitlist count, checked against the ready rule |
| D3 | Outreach beyond Stanley | Widen with each cluster on its gate date. Approve batches, not single emails, once twenty have gone without a complaint |
| D4 | Featured pilot in the Easter guide | Yes, free to founding organisers, labelled, after the decisions §15 text is updated |
| D5 | Simplified Chinese and Xiaohongshu for newly arrived families | Not yet. Revisit with the Summer Camp Guide |
| D6 | Say publicly that an AI board helps run the directory | Only on LinkedIn and to technology press. Parents hear "a parent in your neighbourhood" |
| D7 | Paid advertising | Stays off. Revisit on 1 May 2027 on the terms in §5.9, or strike the trigger |
| D8 | Voice outside Stanley | "Checked by parents in your neighbourhood", carried by the parent editors |
| D9 | Offering kindergartens the "near us" sheet | Yes, in person, Stanley first. It is a courtesy, not outreach about their programmes |
