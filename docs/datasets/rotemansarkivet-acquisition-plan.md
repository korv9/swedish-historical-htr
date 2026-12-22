# Rotemansarkivet: acquisition plan for further ledgers (Sprint 1.5, draft)

Status: plan only. **No institution has been contacted and no request has been sent** (owner instruction, 2026-12-22). Facts were read on 2026-12-22 from the public pages listed at the end. Anything marked *unverified* must be checked before it is relied on.

## Why more material

- Ledger 07393 is fully seen. All 15 folios were used for development in Sprints 1.4 and 1.5, so an honest held-out evaluation of the segmentation needs pages from other volumes.
- The 07393 scans are 100 ppi JPEGs. A birth-year cell is about 48×46 px, and rendering at a higher dpi adds no information ([Phase 1](ledger-07393-v3-segmentation.md#phase-1-resolution)). Better resolution can only come from new scans.

## Candidate ledgers (owner-supplied ids)

21287, 21292, 07948, 21430, 06299, 40124, 40566 and 07608.

- The ids match ledger numbers in the local SwedPop extract.
- The per-ledger facts (period, parish, rote, pages with records, birth-year range) are SwedPop-derived aggregates, so they stay in the local, restricted file `data/rotemansarkivet/acquisition/candidates-local.md` until the SwedPop publication review.
- The layout of each volume is *unverified* until a page has been seen.

| Question | Answer from public sources (2026-12-22) |
|---|---|
| Are scans of these volumes online? | *Not found.* Stockholmskällan post 8502 publishes only the two Strindberg PDFs (07393 and a single return). No other Rotemansarkivet volume was found there. |
| Holding institution | Stockholms stadsarkiv: Rotemansarkivet, SE_SSA_0032 (the object id on post 8502). |
| Online database | Stadsarkivet's "Rotemannen" search, which links records, not images, is temporarily closed for a technical upgrade, planned to reopen in spring 2027. The online version is stated to be incomplete; the full archive is available on the reading-room computers. A new database, "Stockholms befolkning 1878-1926", is announced for spring 2027. |
| Ordering copies | Copies of records are ordered through Stadsarkivet's order form or by email. The 2026 reproduction price list states 300 ppi as standard (JPEG, A3, 100 SEK simple; camera reproduction up to A1, 300 SEK for 1–5 items; above 300 ppi charged double; TIFF 8-bit full service). Larger orders are charged 900 SEK per hour. Whether whole bound volumes can be ordered, and at what price, is *not stated*. |
| Resolution available | 300 ppi standard on order, three times the 07393 PDF. |
| Licence of new scans | *Not stated.* Post 8502 is CC BY. A newly ordered scan needs its own licence statement before anything derived from it is published. |
| Download | No bulk download found. |

## Alternative Swedish tabular sources (not acquired)

| Source | Why relevant | Status |
|---|---|---|
| Other Stockholmskällan posts with Rotemansarkivet pages | Same form, CC BY on post 8502 | Search Stockholmskällan for SE_SSA_0032; none found in this sprint |
| Riksarkivet image viewer (husförhörslängder, folkräkningar, mantalslängder) | Ruled tabular forms with handwritten birth dates, mostly 19th century | Images are viewable online. Reuse licence and download options *unverified*: the pages read gave neither. |
| Folkräkningar 1880–1930 (Riksarkivet) | Census lists with birth year per person; transcribed databases exist | Reuse terms *unverified*; check whether a transcription may be used as a weak label |

## Plan

1. **Wait or visit.** The Rotemannen database is closed until spring 2027. Until then, check record-level facts in the reading room or wait.
2. **Ask before ordering.** Send the draft request below once the owner approves it. The archive's answer on volumes, price, resolution and licence decides the next step.
3. **Start small.** Order a few spreads from two volumes, chosen from the local candidate file (one close to 07393 in period, one later), at 300 ppi as TIFF or high-quality JPEG.
4. **Reserve before looking.** On arrival, record a reserved evaluation subset (folio list, hash) before any image is viewed or tuned on.
5. **Same rules as 07393.** Raw scans go in gitignored `data/raw/`. Public figures only with a confirmed licence and a credit line. SwedPop links stay local.

This is not a blocker for Sprint 1.5.

## Draft request to Stockholms stadsarkiv (NOT SENT)

> **Ämne:** Förfrågan om digitala kopior ur Rotemansarkivet för forskning om handskriftsigenkänning
>
> Hej,
>
> Jag bedriver ett icke-kommersiellt forskningsprojekt om automatisk igenkänning av handskrivna födelseår i svenska folkbokföringsregister. Projektet utgår från de rotemansböcker som publicerats på Stockholmskällan (post 8502, Rotemansarkivet H07393, CC BY).
>
> Jag skulle vilja beställa digitala kopior av några uppslag ur följande volymer i Rotemansarkivet (SE_SSA_0032): 06299, 40566, 21287, 21292, 21430, 07948, 40124 och 07608. Till att börja med räcker 5–10 uppslag per volym.
>
> Mina frågor:
> 1. Går det att beställa skanningar av hela uppslag ur dessa volymer, och vad kostar det per uppslag eller per volym?
> 2. Vilken upplösning och vilket filformat kan ni leverera (till exempel 300 ppi TIFF)?
> 3. Under vilka villkor får bilderna användas? Får bearbetade utsnitt (enskilda celler och figurer) publiceras i ett öppet forskningsprojekt med källangivelse, till exempel under CC BY som på Stockholmskällan?
> 4. Finns volymerna redan digitaliserade, eller planeras de att publiceras i den nya databasen "Stockholms befolkning 1878-1926"?
>
> Bilderna lagras lokalt och sprids inte vidare. Inga personuppgifter publiceras utöver det som villkoren tillåter.
>
> Vänliga hälsningar,
> [namn, kontaktuppgifter]

## Sources (read 2026-12-22)

- Stockholmskällan post 8502: <https://stockholmskallan.stockholm.se/post/8502>
- Rotemansarkivet database page: <https://stadsarkivet.stockholm/sok-och-bestall/sok-i-stadsarkivets-databaser/rotemansarkivet/>
- Closure notice, 2026-12-08: <https://stadsarkivet.stockholm/aktuellt/nyheter/2026/12/digitala-databaser-tillfalligt-nedstangda/>
- Ordering copies: <https://stadsarkivet.stockholm/sok-och-bestall/bestall-uppgifter-och-kopior/>
- Reproduction price list 2026: <https://stadsarkivet.stockholm/sok-och-bestall/bestall-uppgifter-och-kopior/skanning-och-reproduktion/>
- Riksarkivet image viewer (example page, no licence text found): <https://sok.riksarkivet.se/bildvisning/C0008156_00001>
