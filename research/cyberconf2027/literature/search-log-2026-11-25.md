# Literature search: character-level obfuscated structured PII vs a reversible redaction layer (Thai)

Search date: 2026-11-25. Searcher: subagent, tools = WebSearch (US-only general engine) and WebFetch (returns a small-model digest of a page, not raw HTML).

How to read the evidence column
- b = I opened the abstract/record page of the work (via WebFetch) and read what it returned.
- c = I opened full text (arXiv HTML, or a PDF text-extracted locally). Where a page was longer than 100,000 characters the fetch tool read only the first 100,000, so the tail (limitations, appendices) was not read. Marked "c (first 100k chars)".
- b* = metadata record only, no abstract (IDAP seed).
- "Snippet only" items are NOT in the main table. They are in section 5.

Caveats about the tools that affect every claim below
1. WebFetch summarises pages with a small model. Titles/authors/dates are what it reported; I did not see raw HTML. Fields it did not report are written "not shown".
2. `site:` filters and Boolean OR/AND were not honored by the search engine. Queries were run as written, but results were not restricted to the named site. ieeexplore.ieee.org, dl.acm.org and usenix.org pages almost never appeared.
3. The IEEE Xplore page for the IDAP seed returned empty content. I used the Crossref API record instead.
4. MDPI (403), DOAJ (403) and the Mahidol repository (empty) could not be opened.

---------------------------------------------------------------------------

## 1. Search log

All rows dated 2026-11-25. "Screened" = approx. result links returned (about 10 per search) that I looked at by title/snippet. "Included" = works first discovered through that row that ended in the main table (section 2). A work found by several queries is counted once, at first discovery.

| # | Query (as run) | Source filter | Screened | Included |
|---|---|---|---|---|
| Q1 | (PII OR "personal data" OR de-identification OR redaction OR DLP) AND (obfuscation OR evasion OR homoglyph OR "zero-width" OR "full-width" OR Unicode OR perturbation) | general web | ~10 | 0 (found vendor blog Mimecast, excluded) |
| Q1a | same | site:arxiv.org | ~10 | 1 (PRvL) |
| Q1b | same | site:aclanthology.org | ~10 | 0 |
| Q1c | same | site:ieeexplore.ieee.org | ~10 | 2 (DataSIR, text-anonymization survey) |
| Q1d | same | site:usenix.org | ~10 | 0 |
| Q1e | same | site:dl.acm.org | ~10 | 0 (RECAP surfaced here, opened later, see 5c) |
| Q2 | guardrail AND (Unicode OR "character injection" OR "invisible characters") | general web | ~10 | 1 (Hackett, seed) |
| Q2a | same | site:arxiv.org | ~10 | 0 |
| Q2b | same | site:aclanthology.org | ~10 | 0 (Hackett ACL page found) |
| Q2c | same | site:ieeexplore.ieee.org | ~10 | 0 |
| Q2d | same | site:usenix.org | ~10 | 1 (Trojan Source) |
| Q2e | same | site:dl.acm.org | ~10 | 0 |
| Q3 | reversible AND (masking OR pseudonymization OR anonymization) AND (LLM OR prompt) | general web | ~10 | 4 (Veil seed, Reversible Pseudonymisation, Impact of Anonymization, DR-SL) |
| Q3a | same | site:arxiv.org | ~10 | 1 (LOPSIDED) |
| Q3b | same | site:aclanthology.org | ~10 | 2 (Pasch and Cha, SYMMETRA) |
| Q3c | same | site:ieeexplore.ieee.org | ~10 | 0 (CAPRI, RapLI only as snippets) |
| Q3d | same | site:usenix.org | ~10 | 0 |
| Q3e | same | site:dl.acm.org | ~10 | 0 |
| Q4 | "PII" "adversarial" "named entity recognition" robustness character-level | general web | ~10 | 2 (Mind the Gap, Srinivasan and Vajjala) |
| Q5 | Thai AND (PII OR "de-identification" OR anonymization OR PDPA) AND (detection OR NER) | general web | ~10 | 0 (MDPI and Mahidol items stayed snippet-only) |
| Q5a | same | site:arxiv.org (extra) | ~10 | 2 (Thai ID exposure, PII RapidDiscover via follow-up) |
| Q6 | "data loss prevention" evasion encoding Unicode normalization | general web | ~10 | 0 (vendor/WAF blogs only) |
| Q7 | "metamorphic testing" OR "behavioral testing" NLP invariance perturbation | general web | ~10 | 2 (CheckList seed, Metamorphic Testing of LLMs for NLP) |
| Q8 | "fail-closed" OR "fail closed" OR "residual leakage" PII sanitization LLM | general web | ~10 | 0 (practitioner pages excluded; CoT-leakage paper opened, see 5c) |
| Q9 | "format-preserving" OR "surrogate" PII replacement utility LLM prompt privacy | general web | ~10 | 2 (SurrogateShield seed, Preempt) |
| Q10 | homoglyph OR "confusable" OR "Unicode normalization" security text filter bypass | general web | ~10 | 0 (blogs; UTS #39 and UAX #15 opened directly) |

Supplementary searches (not in the fixed protocol, used to resolve seeds and fill groups D/E/F and to test the gap)

| # | Query (short) | Screened | Included |
|---|---|---|---|
| S1 | exact title of IDAP seed | ~10 | 0 (not found by search) |
| S2 | DOI 10.1109/IDAP71869.2026.11727895 | ~10 | 0 (not found by search; Crossref API worked) |
| S3 | DataSIR benchmark | ~10 | (counted in Q1c) |
| S4 | Thai named-entity ACL Anthology, national ID, phone | ~10 | 1 (Thai Nested NER corpus) |
| S5 | Thai PII LLM benchmark Thai ID phone Thai digits | ~10 | 1 (REDACT) |
| S6 | Presidio paper citation | ~10 | 0 (no paper; repo page opened) |
| S7 | imperceptible jailbreaking variation selectors | ~10 | 1 |
| S8 | TextBugger NDSS 2019 | ~10 | 0 (opened, trimmed, see 5c) |
| S9 | pre-registration ML evaluation | ~10 | 3 (Preregistering NLP, Pre-registration predictive modeling, Preregistering for next LLM) |
| S10 | bootstrap CI / significance testing NLP | ~10 | 1 (Bestgen) |
| S11 | Card et al. "With Little Power..." | ~10 | 1 |
| S12 | Prεεmpt NDSS 2026 | ~10 | (counted in Q9) |
| S13 | Thai Unicode normalization | ~10 | 0 (spec/mailing-list pages only) |
| S14 | de-identification robustness char perturbation | ~10 | 0 |
| S15 | LLM DLP evasion benchmark 2026 | ~10 | 0 (tool/project pages, snippets) |
| S16 | NFKC tokenizer robustness full-width digits PII | ~10 | 0 |
| S17 | obfuscated PII zero-width full-width redaction proxy restored release (extended mode) | ~10 | 0 (only GitHub proxy repos and an issue, see 5a/5b) |
| S18 | PII detectors robustness Unicode homoglyph zero-width Presidio GLiNER | ~10 | 1 (PerceptFence) |
| S19 | metamorphic testing PII detection | ~10 | 0 |
| S20 | Thai numerals national ID normalization PII masking | ~10 | 0 |
| S21 | invisible Unicode PII regex evasion LLM gateway | ~10 | 0 |
| S22 | NIST SP 800-188, UAX #15, UTR #36 (direct page opens) | n/a | 2 (NIST, UAX #15) |

Local catalogs read (read-only): `papers.csv` (64 rows), `pdpa-extra.csv` (41 rows), `PDPA-extra2/pdpa-extra2.csv` (59 rows). 20 topical rows are listed in section 2K. Of those, 4 were also re-opened elsewhere (IDAP via Crossref, PRvL and the survey via arXiv, PII RapidDiscover via ECTI page) and appear in the main table.

---------------------------------------------------------------------------

## 2. Included works (39 in the main table, which includes all 12 seeds)

Seed status: all 12 seeds named in the brief are in the table (Boucher, Hackett, 2508.14070, 2504.12308, UTS #39, RockNER, Veil-Then-Reveal, SurrogateShield, Meddies-PII, CheckList, IDAP, Presidio). Nothing was "not found". Caveat: IDAP is metadata only (abstract not seen). Hackett's page title is "Bypassing LLM Guardrails: An Empirical Analysis of Evasion Attacks against Prompt Injection and Jailbreak Detection Systems" (v1 was titled "Bypassing Prompt Injection and Jailbreak Detection in LLM Guardrails").

### A. Character-level / Unicode evasion of NLP systems and guardrails

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| A1 | Nicholas Boucher, Ilia Shumailov, Ross Anderson, Nicolas Papernot | Bad Characters: Imperceptible NLP Attacks | "To appear in the 43rd IEEE Symposium on Security and Privacy" (IEEE S&P 2022 per seed list; page gives no year) | 2022 (seed) / arXiv v1 2021-06 | DOI not shown; arXiv 2106.09898 | https://arxiv.org/abs/2106.09898 | b | Black-box attacks using invisible characters, homoglyphs, reordering, deletions that degrade NLP services including NER while text looks unchanged to humans. | motivation, method (attack taxonomy) |
| A2 | William Hackett, Lewis Birch, Stefan Trawicki, Neeraj Suri, Peter Garraghan | Bypassing LLM Guardrails: An Empirical Analysis of Evasion Attacks against Prompt Injection and Jailbreak Detection Systems | Proceedings of the First Workshop on LLM Security (LLMSEC), ACL, Vienna, pp. 101-114 | 2025 | DOI not shown (blank on ACL page); arXiv 2504.11168 | https://aclanthology.org/2025.llmsec-1.8 ; https://arxiv.org/abs/2504.11168 ; https://arxiv.org/html/2504.11168v3 | c | Tests 12 character-injection techniques (zero-width, homoglyph, full-width, tag and emoji smuggling and others) against six injection/jailbreak detectors; reports high evasion rates. No defence evaluated. | motivation, method; closest on attack side |
| A3 | Ephraiem Sarabamoun | Special-Character Adversarial Attacks on Open-Source Language Model | arXiv preprint, no venue shown | 2025 | arXiv 2508.14070 | https://arxiv.org/abs/2508.14070 | b | Evaluates Unicode, homoglyph, structural and encoding attacks on seven open models (3.8B-32B), over 4,000 attempts, finding failures at every size. | background (weak; single author, safety-bypass focus) |
| A4 | Kuofeng Gao, Yiming Li, Chao Du, Xin Wang, Xingjun Ma, Shu-Tao Xia, Tianyu Pang | Imperceptible Jailbreaking against Large Language Models | arXiv preprint, no venue shown | 2025 | arXiv 2510.05025 | https://arxiv.org/abs/2510.05025 | b | Appends invisible Unicode variation selectors to prompts, changing tokenization without visible change, to jailbreak aligned LLMs. | motivation |
| A5 | Nicholas Boucher, Ross Anderson | Trojan Source: Invisible Vulnerabilities | USENIX Security 2023 (32nd), Anaheim | 2023 | DOI not shown | https://www.usenix.org/conference/usenixsecurity23/presentation/boucher | b | Shows Unicode encoding tricks make humans and compilers read source code differently; proposes compiler and tooling defences. | motivation, background |
| A6 | Fan Mo, Bo Liu, Yuan Fan, Kun Qin, Yizhou Zhao, Jinhe Zhou, Jia Sun, Jinfei Liu, Kui Ren | DataSIR: A Benchmark Dataset for Sensitive Information Recognition | NeurIPS 2025 (poster page; track not stated on opened page) | 2025 | DOI not shown on opened pages | https://neurips.cc/virtual/2025/poster/121867 ; https://github.com/Fan-Mo-ZJU/DataSIR (README, for the list of transformations) | b | 26 sensitive categories, 131,890 samples expanded with 21 evasion transformations (encodings, character insertion, etc.), to test recognisers. English and Chinese only. | closest prior work (DLP-style evasion benchmark); baseline context |

### B. Robustness of PII detection / de-identification / NER

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| B1 | Devansh Singh, Sundaraparipurnan Narayanan | Unmasking the Reality of PII Masking Models: Performance Gaps and the Call for Accountability | arXiv preprint, no venue shown | 2025 | arXiv 2504.12308 | https://arxiv.org/abs/2504.12308 ; https://arxiv.org/pdf/2504.12308v1 (text extracted locally) | c | Tests Presidio, Piiranha, Starpii on ~17k semi-synthetic sentences over five NER challenges plus one adversarial dimension that includes perturbations and homoglyphs; models miss PII. | closest prior work, baseline |
| B2 | Bill Yuchen Lin, Wenyang Gao, Jun Yan, Ryan Moreno, Xiang Ren | RockNER: A Simple Method to Create Adversarial Examples for Evaluating the Robustness of Named Entity Recognition Models | EMNLP 2021 (short paper, per arXiv comments) | 2021 | arXiv 2109.05620 | https://arxiv.org/abs/2109.05620 | b | Builds NER adversarial tests by swapping entities and context words; strong models degrade, suggesting reliance on memorised entity patterns. | method, background |
| B3 | Adeel Zafar, Slawomir Nowaczyk | Mind the Gap: Robustness Risks in PII Detection Systems | arXiv preprint, no venue shown | 2026 | arXiv 2609.03464 | https://arxiv.org/abs/2609.03464 ; https://arxiv.org/html/2609.03464v1 | c | Stress-tests spaCy, Presidio and a small LLM on seven natural distribution shifts (typos, run-on, code-switching, etc.). English-centred. No Unicode tests. | closest prior work (robustness framing); baseline |
| B4 | Guneesh Vats, Anubha Agrawal, Shikha Singhal, Ajita Dash, Praison Selvaraj, Vidhan Jhawar, Ranga Prasad Chenna, Bharadwaj Y M G | REDACT: A Systematically Controlled Multilingual Benchmark for Personal Information Detection | arXiv preprint, no venue shown | 2026 | arXiv 2606.19881 | https://arxiv.org/abs/2606.19881 ; https://arxiv.org/html/2606.19881 | c | 25-language, 9-script PII benchmark (Thai listed among the languages) with controlled generation axes; scores span detection. OCR-style distortions only, no Unicode obfuscation or release decisions. | closest prior work for Thai coverage; baseline |
| B5 | Asmita Negi, Neeraj Kumar Singh Beshane | PerceptFence: Content-Mediation Architecture and Deterministic Coverage for Screen-Share AI Assistants | arXiv preprint, no venue shown | 2026 | arXiv 2609.34027 | https://arxiv.org/abs/2609.34027 ; https://arxiv.org/html/2609.34027 | c (first 100k of 118k chars) | Content-layer redactor with decoders for confusables, zero-width, whitespace-split digits and full-width forms; 11 evasion families; compared with Presidio using Wilson intervals. English only. | CLOSEST PRIOR WORK |
| B6 | Akshay Srinivasan, Sowmya Vajjala | A Multilingual Evaluation of NER Robustness to Adversarial Inputs | Repl4NLP workshop at ACL 2023 (per arXiv comment) | 2023 | arXiv 2305.18933 | https://arxiv.org/abs/2305.18933 | b | Perturbs inputs in English, German and Hindi; NER F1 moves noticeably, and adversarial training or fine-tuning helps. | background (non-English NER robustness) |
| B7 | Leon Garza, Anantaa Kotal, Aritran Piplai, Lavanya Elluri, Prajit Das, Aman Chadha | PRvL: Quantifying the Capabilities and Risks of Large Language Models for PII Redaction | arXiv preprint (the local catalog lists an IEEE TPS-ISA 2025 record, DOI 10.1109/tps-isa67132.2025.00025, not re-opened) | 2025 | arXiv 2508.05545 | https://arxiv.org/abs/2508.05545 | b | Compares LLM architectures and training for PII redaction on accuracy, meaning preservation and leakage; releases fine-tuned models. | baseline, background |
| B8 | Tobias Deusser, Lorenz Sparrenberg, Armin Berger, Max Hahnbuck, Christian Bauckhage, Rafet Sifa (spelled as the page gave: Deußer, Hahnbück) | A Survey on Current Trends and Recent Advances in Text Anonymization | Accepted at IEEE DSAA 2025 (per arXiv page; catalog has DOI 10.1109/dsaa65442.2025.11247969, not re-opened) | 2025 | arXiv 2508.21587 | https://arxiv.org/abs/2508.21587 | b | Survey of NER-based and LLM-based text anonymization, formal privacy models, evaluation metrics, toolkits, open issues. | background |
| B9 | Linh Uyen Le, Ho Dinh Tri, Christian Hoang, Huy Hoang Ha | Meddies-PII: A Multilingual Framework for Personally Identifiable Information Extraction in Clinical De-identification | arXiv preprint, no venue shown | 2026 | arXiv 2609.12544 | https://arxiv.org/abs/2609.12544 | b | 1M synthetic clinical documents in 17 languages, 9 PII labels, deterministic validation gates; BIOES token classifier beats baselines on 15 benchmarks. Not about obfuscation. | background (seed; low relevance) |

### C. Reversible masking and prompt sanitisation for LLMs

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| C1 | Mohamed Elmahallawy, Mohamed Shaaban, Thomas E. Carroll | Veil-Then-Reveal: Protecting PII Privacy via Reversible Pseudo-Anonymization in Zero-Trust User--LLM Interaction | arXiv preprint, no venue shown | 2026 | arXiv 2610.22800 | https://arxiv.org/abs/2610.22800 ; https://arxiv.org/html/2610.22800 | c (first 100k of 155k chars) | User-side surrogates (format-preserving encryption for phone/card/SSN, vaulted dictionary for names), restored in replies; 97.9% recall, 99.9% round trip. No obfuscation test, no runtime leak check. | closest prior work (reversible layer); baseline |
| C2 | Sherwin Vishesh Jathanna | SurrogateShield: Beyond Redaction for High-Utility, Privacy-Preserving LLM Interactions | arXiv preprint, no venue shown | 2026 | arXiv 2606.29567 | https://arxiv.org/abs/2606.29567 ; https://arxiv.org/html/2606.29567 | c (first 100k of 101k chars) | Client-side proxy swapping 22 PII types for type-consistent surrogates and restoring them; 98.87% F1 on 1,124 synthetic queries. English, no obfuscated inputs, not fail-closed (corrupt map treated as empty). | baseline, closest prior work (secondary) |
| C3 | Vladimir Beskorovainyi | Reversible Pseudonymisation of Documents Sent to External LLMs: an Open Bilingual Benchmark and an Engine | arXiv preprint, no venue shown | 2026 | arXiv 2610.34012 | https://arxiv.org/abs/2610.34012 ; https://arxiv.org/html/2610.34012 | c (first 100k of 104k chars) | Benchmarks open reversible-pseudonymisation tools (Russian, UK English) and builds an engine with checksum IDs (cards, IBAN, passports); reports whole-value-visible rates and restoration rates. | CLOSEST PRIOR WORK |
| C4 | Wen Hu, Ya Yu, Xutong Wang | Reversibility-Verified De-identification for Cloud-Local LLM Inference: A Locally Certified Dehydrate-Rehydrate Loop with Layered Assurance (DR-SL) | arXiv preprint, no venue shown | 2026 | arXiv 2609.14883 | https://arxiv.org/abs/2609.14883 ; https://arxiv.org/html/2609.14883 | c (first 100k of 186k chars) | De-identify, send, rehydrate loop with a local verifier and deterministic identifier gate; each instance is PASS (release) or INFEASIBLE (refuse and route to human). | CLOSEST PRIOR WORK (release-gate framing) |
| C5 | Furkan Aksoy, Emre Olca | Privacy at No Accuracy Cost: Reversible, Checksum-Aware PII Masking for Turkish Text-to-SQL | 2026 10th International Artificial Intelligence and Data Processing Symposium (IDAP), Malatya, 5-6 Sept 2026 | 2026 | DOI 10.1109/idap71869.2026.11727895 | https://api.crossref.org/works/10.1109/idap71869.2026.11727895 (metadata only; ieeexplore.ieee.org/document/11727895/ returned empty) | b* | Abstract not seen. From title only, reversible masking with checksum awareness for Turkish text-to-SQL. | motivation (seed); cannot judge overlap |
| C6 | Jayden Serenari, Stephen Lee | Semantically-Aware LLM Agent to Enhance Privacy in Conversational AI Services | "Accepted to IEEE Big Data 2025" (arXiv comment) | 2025 | arXiv 2510.27016 | https://arxiv.org/abs/2510.27016 | b | LOPSIDED agent replaces PII with consistent pseudonyms and restores them in replies; about five times lower semantic utility error than baselines. | baseline, background |
| C7 | Tobias Deusser, Max Hahnbuck, Lorenz Sparrenberg, Tobias Uelwer, Christian Bauckhage, Rafet Sifa (as given: Deußer, Hahnbück) | On the Impact of Anonymization on the Performance of Large Language Models | arXiv preprint, no venue shown | 2026 | arXiv 2609.11335 | https://arxiv.org/abs/2609.11335 | b | Five models, eleven benchmarks, original vs pseudonymised input; anonymisation generally hurts, reversible methods beat irreversible redaction. | motivation (why reversibility) |
| C8 | Stefan Pasch, Min Chul Cha | Balancing Privacy and Utility in Personal LLM Writing Tasks: An Automated Pipeline for Evaluating Anonymizations | PrivateNLP 2025 (Sixth Workshop on Privacy in NLP), pp. 32-41 | 2025 | DOI 10.18653/v1/2025.privatenlp-main.3 | https://aclanthology.org/2025.privatenlp-main.3 | b | Compares masking, contextual masking and pseudonymisation with entity back-mapping; 97-99% entities masked, about one point quality drop on a ten-point scale. | baseline, method |
| C9 | Seongsu Moon, Juyeon Jeong, Taejune Park | SYMMETRA: Semantic prompt sanitization for end-to-end utility-preserving privacy protection in LLM interactions | Findings of EMNLP 2026, pp. 19729-19749 | 2026 | DOI as shown on page: 10.18653/2026.findings-emnlp.935 | https://aclanthology.org/2026.findings-emnlp.935 | b | Sanitises context-dependent spans before the external call and rebuilds the answer locally; reports direct leakage 0.13 and adversarial recovery 0.42. | related (semantic leakage), baseline |
| C10 | Amrita Roy Chowdhury, David Glukhov, Divyam Anshumaan, Prasad Chalasani, Nicolas Papernot, Somesh Jha, Mihir Bellare | Prεεmpt: Sanitizing Sensitive Prompts for LLMs | NDSS Symposium (year not stated on the NDSS page I opened; the same work appeared in search results as NDSS 2026) | 2026 (see venue note) | arXiv 2504.05147 | https://www.ndss-symposium.org/ndss-paper/prεεmpt-sanitizing-sensitive-prompts-for-llms/ ; https://arxiv.org/abs/2504.05147 (authors, dates only) | b | Prompt sanitiser using format-preserving encryption for SSN/card-like tokens and metric differential privacy for value-dependent tokens; reversible with a key. | method (format-preserving for structured PII), baseline |

### D. Thai PII / PDPA technical work

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| D1 | Weerayut Buaphet, Can Udomcharoenchaikit, Peerat Limkonchotiwat, Attapol Rutherford, Sarana Nutanong | Thai Nested Named Entity Recognition Corpus | Findings of ACL 2022, pp. 1473-1486 | 2022 | DOI 10.18653/v1/2022.findings-acl.116 | https://aclanthology.org/2022.findings-acl.116 | b | First nested NER dataset for Thai (about 265k mentions, 104 classes, news and reviews). General entities, not PII. | background (Thai NER resource) |
| D2 | Somchart Fugkeaw, Pattavee Sanchol | Enabling Efficient Personally Identifiable Information Detection with Automatic Consent Discovery | ECTI Transactions on Computer and Information Technology 17(2), pp. 245-254 | 2023 | DOI 10.37936/ecti-cit.2023172.252270 | https://ph01.tci-thaijo.org/index.php/ecticit/article/view/252270 | b | PII RapidDiscover finds PII in Thai and English text, built on Presidio plus NLP, with automatic consent discovery. Also in local catalog. | background, baseline (Thai plus Presidio) |
| D3 | Suphannee Sivakorn, Sasawat Malaivongs, Nuttaya Rujiratanapat | Analysis of Personal Data Exposure in Thailand | International Journal of Information Security (accepted 2026-04-30 per arXiv comment) | 2026 | arXiv 2604.23538 | https://arxiv.org/abs/2604.23538 | b | Finds over 1.2 million distinct Thai national ID numbers exposed through search-engine indexing, mostly on government sites. Also in local catalog. | motivation (Thai national ID is real, high-stakes structured PII) |

### E. Evaluation methodology (behavioural/metamorphic testing, pre-registration, bootstrap)

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| E1 | Marco Tulio Ribeiro, Tongshuang Wu, Carlos Guestrin, Sameer Singh | Beyond Accuracy: Behavioral Testing of NLP Models with CheckList | ACL 2020 (58th), pp. 4902-4912 | 2020 | DOI 10.18653/v1/2020.acl-main.442 | https://aclanthology.org/2020.acl-main.442/ | b | Task-agnostic behavioural testing with capability-by-test-type matrix and a generator; reveals failures in commercial and SOTA models. | method (invariance tests) |
| E2 | Steven Cho, Stefano Ruberto, Valerio Terragni | Metamorphic Testing of Large Language Models for Natural Language Processing | IEEE ICSME 2025, pp. 174-186 | 2025 | DOI 10.1109/ICSME64153.2025.00025; arXiv 2511.02108 | https://arxiv.org/abs/2511.02108 | b | Collects 191 metamorphic relations for NLP, implements 36, runs about 560,000 tests on three LLMs. | method |
| E3 | Emiel van Miltenburg, Chris van der Lee, Emiel Krahmer | Preregistering NLP Research | NAACL 2021 (per arXiv comment) | 2021 | arXiv 2103.06944 | https://arxiv.org/abs/2103.06944 | b | Argues NLP should adopt preregistration and proposes sample preregistration questions and registered reports. | method |
| E4 | Jake M. Hofman, Angelos Chatzimparmpas, Amit Sharma, Duncan J. Watts, Jessica Hullman | Pre-registration for Predictive Modeling | arXiv preprint, no venue shown | 2023 | arXiv 2311.18807 | https://arxiv.org/abs/2311.18807 | b | Proposes a lightweight pre-registration template for predictive modelling and reports a qualitative study with ML researchers. | method |
| E5 | Maria Thomas, Kristina Gligoric, Nihar B. Shah | Mitigating LLM-based p-Hacking by Preregistering for the Next LLM | arXiv preprint, no venue shown | 2026 | arXiv 2606.27687 | https://arxiv.org/abs/2606.27687 | b | Preregisters analysis plus eligible future models, confirming on the next released model; blocked 73.9% and 72.7% of p-hack transfers on two tasks. | method |
| E6 | Dallas Card, Peter Henderson, Urvashi Khandelwal, Robin Jia, Kyle Mahowald, Dan Jurafsky | With Little Power Comes Great Responsibility | EMNLP 2020, pp. 9263-9274 | 2020 | DOI 10.18653/v1/2020.emnlp-main.745 | https://aclanthology.org/2020.emnlp-main.745 | b | Meta-analysis showing many NLP experiments are underpowered; outlines power-analysis practice and releases notebooks. | method (justify sample sizes) |
| E7 | Yves Bestgen | Please, Don't Forget the Difference and the Confidence Interval when Seeking for the State-of-the-Art Status | LREC 2022 (per arXiv comment) | 2022 | arXiv 2205.11134 | https://arxiv.org/abs/2205.11134 | b | Recommends bootstrap confidence intervals for comparing NLP systems, with two case studies and a Python module. | method (bootstrap) |

### F. Standards and tools

| id | authors | title | venue | year | DOI / arXiv | URL opened | ev. | what it does | relation |
|---|---|---|---|---|---|---|---|---|---|
| F1 | Editors Josh Hadley, Roozbeh Pournader | Unicode Security Mechanisms (Unicode Technical Standard #39), version 18.0.0, revision 34 | Unicode Consortium | 2026 (dated 2026-08-27) | not shown | https://www.unicode.org/reports/tr39/ (first 100k of 104k chars read) | b | Specifies confusable detection via skeleton comparison, identifier profiles, mixed-script checks and restriction levels. | background, method (confusables) |
| F2 | Editor Ken Whistler | Unicode Standard Annex #15: Unicode Normalization Forms, Unicode 18.0.0, revision 58 | Unicode Consortium | 2026 (dated 2026-08-12) | not shown | https://www.unicode.org/reports/tr15/ | b | Defines NFD, NFC, NFKD, NFKC so equivalent strings share one binary form. NFKC is the form that folds full-width compatibility characters. | method, background |
| F3 | Simson Garfinkel, Barbara Guttman, Joseph Near, Aref Dajani, Phyllis Singer | De-Identifying Government Datasets: Techniques and Governance (NIST SP 800-188) | NIST, final 2023-09-14 | 2023 | DOI not shown | https://csrc.nist.gov/pubs/sp/800/188/final | b | Guidance on de-identification goals, risk assessment, disclosure review and techniques; notes simple masking tools often fall short of true de-identification. | background |
| F4 | maintainers not named on page (organisation shown: data-privacy-stack) | Presidio: context aware, pluggable and customizable PII de-identification service (GitHub repository) | open-source tool, MIT licence (per page) | not shown | none; page cites no paper | https://github.com/microsoft/presidio | b | Detection and anonymisation SDK for text, images and structured data. Page does not mention Unicode normalisation or reversible deanonymisation. I found no paper to cite. | baseline |

### 2K. From local catalog; bibliographic record not re-opened (relevance judged from title only)

Source files under C:\Users\teera\dev\jcsse2027-aiguard\IEEE-papers-2025-2026. Fields copied from the CSV. None of these were opened by me.

| id | catalog row | authors | title | venue | year | DOI | likely group / relation |
|---|---|---|---|---|---|---|---|
| K1 | papers.csv #5 | Sayantan Mandal; Ashish Tiwari | IndoClinNER: Overcoming Medical Prior Bias in Clinical De-Identification Via Adversarial Surname Injection | Proc. IEEE Symposium on Computer-Based Medical Systems | 2026 | 10.1109/cbms69103.2026.00299 | B, adversarial robustness of de-id |
| K2 | papers.csv #8 | Zejun Zhou; Ruoqian Zhang; Zhicheng Jiao; Grayson Baird; Ugur Cetintemel | Improving Clinical Note De-identification via Post-NER Verification and Candidate Expansion | 2026 IEEE/ACM CHASE | 2026 | 10.1109/chase69719.2026.00072 | B, verification stage after detection |
| K3 | papers.csv #11 | Zhenxin Zhang; Yucheng Long; Ziyu Ding; Fuan Xiao; Yu Wang; Jin Li | Beyond Literal PII: Measuring and Defending Against Implicit Leakage in LLM Prompt Sanitization | Intl. Conf. on Digital Media, Communication and Information Systems (DMCIS) | 2026 | 10.1109/dmcis71493.2026.11749498 | C, prompt sanitisation leakage |
| K4 | papers.csv #12 | Xianghui Meng; Jionghao Lin | Beyond De-Identification: Contextual Modeling Improves Residual Leakage Detection at the IoT Edge | IEEE Internet of Things Journal | 2026 | 10.1109/jiot.2026.3746587 | C/B, residual leakage detection |
| K5 | papers.csv #17 | Divya Singh; Satoru Watanabe; Kunju Kashalikar | Comprehensive Evaluation of Transformer Models for Multilingual PII Detection | IEEE BigData | 2025 | 10.1109/bigdata66926.2025.11400885 | B, multilingual baseline |
| K6 | papers.csv #18 | Vatsal Kishorbhai Mavani | An Autonomous Governance Framework for Generative AI: Real-Time PII Redaction and Compliance in LLM-Driven Data Pipelines | IEEE ICAIC | 2026 | 10.1109/icaic67076.2026.11395823 | C |
| K7 | papers.csv #25 | Sowmya P; Adit Aima; Alex Catchick; Rahul Krishnamurthy; Yashas C Raju | Anonymization-Based Middleware for Protecting Personally Identifiable Information in LLM Interactions | IEEE WIT conference 2026 | 2026 | 10.1109/icwite70404.2026.11764646 | C |
| K8 | papers.csv #27 | Erico Darmawan Handoyo; Spits Warnars Harco Leslie Hendric; Yohannes Kurniawan; Devi Fitri | Personally Identifiable Information Masking Pipeline for LLM-Based Conversational Banking | IEEE INFINITYS 2026 | 2026 | 10.1109/infinitys69204.2026.11665965 | C |
| K9 | papers.csv #35 | Bharti Meena; Joanna Skubisz; Harshit Rajgarhia; Nand Dave; Kiran Ganesh; Shivali Dalmia; (author list cut short in my extraction) | Scalable Multilingual PII Annotation for Responsible AI in LLMs | IEEE ICDMW 2025 | 2025 | 10.1109/icdmw69685.2025.00049 | B, multilingual annotation |
| K10 | papers.csv #43 | Gayathri Surianarayanan; Srikanth Singireddy; Abinaya Mettupatti Sivagnanam | A Responsible AI Validation Framework for Generative Chatbots Handling PII/PHI | Intl. Conf. on Smart Futuristic Technology 2026 | 2026 | 10.1109/icsft66733.2026.11506902 | E, validation framework |
| K11 | papers.csv #49 | Gowtham G; Meenaksi K | A Hybrid AI-Based Data Loss Prevention Framework for Indian PII | CONIT 2026 | 2026 | 10.1109/conit69683.2026.11621338 | B, DLP |
| K12 | papers.csv #52 | Amit Phulware; Utkarsha Meshram; Nitin Nandkumar Sakhare; Amol Dhumane; Mubin Shoukat Tamb... (author list cut short in my extraction) | PII Leak Guardian: A Gateway-Based Approach for Detecting Sensitive Data Exposure in Web Applications | ICCUBEA 2026 | 2026 | 10.1109/iccubea69821.2026.11701861 | C/B, gateway leak detection |
| K13 | papers.csv #55 | Milind Dinesh; Jinesh M. Kannimoola | A Transformer-Based System for Scalable and Reversible PII Redaction from Log Files | ASIANCON 2025 | 2025 | 10.1109/asiancon66527.2025.11280899 | C, reversible redaction |
| K14 | pdpa-extra2 #6 | Kerdkiat Suvirat; Sawrawit Chairat; Kanakorn Horsiritham; Chanon Kongkamol; (author list cut short in my extraction) | De-identification of Thai Free-text Clinical Notes | BMEiCON 2023 | 2023 | 10.1109/bmeicon60347.2023.10321968 | D |
| K15 | pdpa-extra2 #9 | Jiraphat Lapwattanaworakul; Chetneti Srisa-An; Supanit Angsirikul | Guideline for Data Anonymization for Data Privacy in Thailand | InCIT 2022 | 2022 | 10.1109/incit56086.2022.10067859 | D |
| K16 | pdpa-extra2 #11 | Chanoksuda Wongvises; Assadarat Khurat; Thanapon Noraset | Thai Privacy Notice Analysis Based On Named-Entity Recognition Technique | ICSEC 2022 | 2022 | 10.1109/icsec56337.2022.10049321 | D (search snippet agreed it is about privacy notices, not PII in free text) |
| K17 | pdpa-extra2 #14 | Somchart Fugkeaw; Ananya Chaturasrivilai; Pitchayapa Tasungnoen; Weerawat Techaudomthaworn | AP2I: Adaptive PII Scanning and Consent Discovery System | KST 2021 | 2021 | 10.1109/kst51265.2021.9415803 | D |
| K18 | pdpa-extra2 #45 | Virach Sornlertlamvanich; Sumeth Yuenyong | Thai Named Entity Recognition Using BiLSTM-CNN-CRF Enhanced by TCC | IEEE Access | 2022 | 10.1109/access.2022.3175201 | D |
| K19 | pdpa-extra #9 | Watcharet Kuntichod; Wilaiporn Lee; Kanabadee Srisomboon; Luepol Pipanmekaporn; (author list cut short in my extraction) | Modeling Label Dependency and Sequencing of Boundary in Named Entity | iEECON 2026 | 2026 | 10.1109/ieecon68065.2026.11707026 | D? language not confirmed from title |
| K20 | pdpa-extra #10 | Parinya Thetbanthad; Benjaporn Sathanarugsawait; Prasong Praneetpolgrang | Automated Redaction of Personally Identifiable Information on Drug Labels Using OCR and LLMs for Compliance with Thailand's PDPA | Applied Sciences | 2025 | 10.3390/app15094923 | D (MDPI page returned 403 to me; only snippet seen) |

Catalog entries not picked (PDPA law and policy papers, face blurring, medical imaging, blockchain, OCR forms) were judged off-topic by title.

---------------------------------------------------------------------------

## 3. Closest prior work (the five most likely to threaten a novelty claim)

1. PerceptFence (B5, arXiv 2609.34027, Sept 2026). Overlap: it builds a content-mediation layer with decoders for Unicode confusables, zero-width/format insertion, whitespace-split digits and full-width/compatibility forms, runs 11 evasion families, reports neutralisation recall with Wilson intervals, and compares against Presidio (0.828 vs 0.183 on digit-PII payloads over five paired seeds). The authors also froze a protocol. Not done: English only, no Thai or other non-ASCII digit scripts, no restore step described (placeholders only, so reversibility is not established), no per-message safe/blocked/unsafe release outcome (the metrics are exposure rate, neutralisation recall, benign-literal loss), the target is screen-share assistants not chat to an LLM, the census and oracle are self-authored, and I did not read the last 18k characters. This is the work to differentiate from first.

2. Reversible Pseudonymisation of Documents Sent to External LLMs (C3, arXiv 2610.34012, Oct 2026). Overlap: reversible mask-and-restore round trip to an LLM, checksum-validated identifiers (bank cards, IBAN, passports and others), a leak metric that matches digits split by up to three spaces/hyphens/dots/slashes, masking of long digit sequences with any separators, digits written in words, held-out sets with decision rules and a stopping rule published before runs. Not done: no zero-width/format characters, no full-width forms, no non-ASCII digit scripts, no adversarial test set, no block-on-residual step (the fetch summary says it is not described), only Russian and UK English, run by the engine author. Reports whole-value-visible rate per document, which is a release-style metric but not a safe/blocked/unsafe split.

3. DR-SL (C4, arXiv 2609.14883, Sept 2026). Overlap: a dehydrate-send-rehydrate loop where each instance ends PASS (released) or INFEASIBLE (egress refused, routed to a human), with a deterministic identifier matcher before egress and reported literal leakage at egress (0.000 on 160 instances) and share auto-released (67.5% on one benchmark). That is the nearest release-decision framing I found. Not done (in the 100k characters read): no character-level obfuscation test mentioned, Chinese medical QA data, quasi-identifier and Pufferfish-style certification focus rather than structured-ID obfuscation, and the page does not say the gate fails closed on errors.

4. Unmasking the Reality of PII Masking Models (B1, arXiv 2504.12308, Apr 2025). Overlap: evaluates Presidio, Piiranha and Starpii and includes an adversarial dimension with minor perturbations and homoglyphs, showing deployed masking models miss PII. Not done: general PII mix (India, UK, US types), LLM-generated paragraphs rather than controlled per-character mutation of structured values, no zero-width/full-width/Thai digit conditions named in the text I extracted, no reversibility, no release decisions. It supports the claim that obfuscation breaks maskers but does not quantify the specific mechanisms.

5. DataSIR (A6, NeurIPS 2025). Overlap: benchmark for sensitive-information recognition against evasion, 21 transformations including Unicode encoding and insertion of special characters, 1.6M samples, recognisers compared on original vs transformed data. Not done: English and Chinese only, per the README no full-width or zero-width transformation is named, evaluates recognition not a redaction layer, no reversible masking, no release outcomes.

Honourable mentions that bound the claim from the attack and system sides: Hackett et al. (A2) and Boucher et al. (A1) establish that zero-width/homoglyph/full-width injection defeats classifiers and NER, but target guardrails and general NLP, not PII masking; Veil-Then-Reveal (C1) and SurrogateShield (C2) are reversible LLM-facing layers with phone/card handling but neither tests obfuscated inputs; IDAP (C5) is a reversible, checksum-aware masker whose abstract I could not read, so its overlap with checksum handling is unknown.

---------------------------------------------------------------------------

## 4. Gap statement

Among the works I could open, I found no peer-reviewed paper or arXiv preprint that measures release outcomes (safe release, blocked, unsafe release) of a reversible PII redaction layer when structured identifiers (phone, national ID, email, card, IBAN, bank account) are obfuscated at the character level with zero-width/format characters, full-width forms, non-ASCII digits (Thai) and repeated separators, nor any that does so on Thai data. The pieces exist separately: character-level evasion of classifiers (A1, A2, A6), detector robustness to homoglyphs or distribution shift (B1, B3), obfuscation decoders for English-language redaction without restore (B5), reversible round-trip engines with checksum IDs and a leak metric but no zero-width/full-width/Thai-digit conditions (C3), reversible loops with a PASS/INFEASIBLE gate (C4), and format-preserving reversible sanitisers with no obfuscated inputs (C1, C2, C10). Confidence in the negative is moderate, not high. Reasons: the search engine ignored `site:` and Boolean operators; IEEE Xplore and ACM Digital Library pages were essentially never returned; I did not query Semantic Scholar, dblp, Google Scholar or the ACL/arXiv search interfaces directly; I ran no Thai-language queries; several key preprints (B5, C3, C4) are only weeks old, so more may appear; full text was read only to 100,000 characters for the longest papers; the IDAP abstract was never seen; and several GitHub proxy projects (see section 5) claim fail-closed behaviour, byte-exact restore and zero-width or full-width folding, which are not peer-reviewed and which I saw only as search snippets, so I cannot say how much of the claimed contribution they pre-empt. Recommended before submission: run direct arXiv and Semantic Scholar searches on "zero-width" and "full-width" with PII, search ACL Anthology and IEEE Xplore with their own interfaces, and read the unread tails of B5, C3, C4.

---------------------------------------------------------------------------

## 5. Unverified leads and exclusions

### 5a. Unverified leads (search snippet only; I did not open a page for these)

| lead | what the snippet suggested | why not included |
|---|---|---|
| Mahidol repository record, "Thai Privacy Notice Analysis Based On Named-Entity Recognition Technique" (ICSEC 2022, in local catalog as K16) | Thai privacy-notice NER | repository page returned no content to me |
| MDPI Applied Sciences 15(9):4923, Thai PDPA drug-label redaction with OCR and LLM (K20) | OCR plus prompted LLM redaction | page returned 403 |
| SeqAttack, EMNLP 2021 demo (aclanthology 2021.emnlp-demo.35) | character-level NER attacks | not opened (the arXiv ID the snippet paired with it belonged to a different paper) |
| Araujo et al. 2020, biomedical BERT character perturbations | typos degrade NER | seen only as described in another paper's snippet |
| CAPRI (IEEE Access vol. 13, ieeexplore 10916629) and RapLI (IEEE TIFS 2026) | pseudonym re-identification; risk-aware LLM privacy | snippet only |
| arXiv 2305.09550 "Life of PII" | PII obfuscation transformer | snippet only |
| arXiv 1910.08902 | multivariate perturbation text privacy | snippet only (2019) |
| arXiv 2604.10271 (homoglyph substitution against stylometry), 2601.09056 (zero-width steganography for style) | Unicode tricks used for authorship privacy | snippet only, topic adjacent |
| arXiv 2610.18151 (AI-text detector robustness) | stripping zero-width and mapping homoglyphs restored detection | snippet only |
| arXiv 2509.23459 MaskSQL (NeurIPS 2025 workshop) | reversible schema/value masking for text-to-SQL | snippet only; possibly relevant to the IDAP-style setting |
| arXiv 2609.33903, 2605.30848, 2604.01039, 2606.10304, 2010.04382 | prompt anonymity, agentic re-identification, encoding-based leakage, homoglyph detection | snippet only |
| ACL Anthology 2025.acl-long.1404, 2026.eacl-long.276, 2026.acl-long.778 | LLM anonymisation, multi-token completion, span masking limits | snippet only |
| PEPR 2024 talk (usenix.org/conference/pepr24/presentation/gangadharaiah) | de-identification workflow for user text | snippet only; talk summary |
| NeurIPS DataSIR DOI 10.52202/085713-1321 | proceedings DOI | seen only in a search snippet, not on an opened page |
| Septum benchmark (Thai 87.1% detection, 18 obfuscated inputs) | project self-report | project page, snippet only |
| GitHub anything-llm issue #99 (full-width digits never matched; a Thai ID in full-width digits passes) and proxies swapback, redaction-proxy, PrivAiTe, token-proxy | practice has the problem and some tools claim fail-closed plus restore plus zero-width/full-width folding | issues and READMEs, not peer reviewed, snippet only |

### 5b. Excluded (looked relevant but fail the inclusion rule)

| item | reason |
|---|---|
| Mimecast blog "5 keystrokes that defeat a privacy filter" (several language versions) | vendor blog, author describes a synthetic filter demo. Strong practical motivation, cite only as grey literature if at all |
| Mindgard blog on invisible characters; govinfosecurity and securitybrief news pieces | vendor/news summaries of A2 |
| AWS Security Blog on Unicode tag smuggling; promptfoo vulnerability database entries; DEV Community posts; ctx-guard blog | vendor or blog |
| Trustwave SpiderLabs ModSecurity posts on full-width/half-width evasion; F5 WAF docs | vendor blogs/product docs, mostly older WAF context |
| LangChain Presidio reversible-anonymisation guide; Microsoft Purview Thai citizen ID classifier page; SAS Thai locale docs; NVIDIA NeMo PII replacement docs; OpenAI guardrails GitHub PR | product documentation |
| TrueFoundry PII-redaction checklist, OneUptime guide, MLflow article, Red Gate and DZone articles, WSO2 page | vendor or practitioner guidance (source of the "fail closed" wording in Q8) |
| evadex (PyPI DLP evasion test suite) | tool, not a paper |
| Tilleke and Gibbins article on Thai de-identification criteria | law-firm blog |
| Thai NER 2.0 (Zenodo 7761354) | dataset record, not a paper. Opened. Has a PHONE label, no national ID label, CC BY 4.0, WangchanBERTa baseline. Useful as a pointer only |
| Dror et al., The Hitchhiker's Guide to Testing Statistical Significance in NLP (ACL 2018, DOI 10.18653/v1/P18-1128) | opened and verified, outside the 2019-2026 year window |
| UTR #36 Unicode Security Considerations | opened, stabilised and partly superseded by UTS #39 and others, page gave no content summary; redundant with F1 |
| Rahman and Alouani, arXiv 2602.00750 | opened, prompt-injection detector evasion by adversarial suffix, not character-level |

### 5c. Opened and verified, left out only to hold the main table near the 40-item target (all abstract-page level, b, unless noted)

| item | URL opened | note |
|---|---|---|
| Dirkson, Verberne, Kraaij. Breaking BERT: Understanding its Vulnerabilities for Named Entity Recognition through Adversarial Attack. arXiv 2109.11308 | https://arxiv.org/abs/2109.11308 | BERT NER misclassifies 20-45% of entities after small edits |
| Li, Ji, Du, Li, Wang. TextBugger. NDSS 2019, arXiv 1812.05271 | https://arxiv.org/abs/1812.05271 | character/word bugs fool commercial text services |
| Lukas et al. Analyzing Leakage of PII in Language Models. IEEE S&P 2023, arXiv 2302.00539 | https://arxiv.org/abs/2302.00539 | model-side PII extraction, not input redaction |
| Rajgarhia et al. An Evaluation Study of Hybrid Methods for Multilingual PII Detection (RECAP). arXiv 2510.07551 | https://arxiv.org/abs/2510.07551 | regex plus LLM hybrid, 13 low-resource locales |
| Shen et al. PII-Bench. arXiv 2502.18545 | https://arxiv.org/abs/2502.18545 | query-aware PII judging, not obfuscation |
| Jha. PIIBench. arXiv 2604.15776 | https://arxiv.org/abs/2604.15776 | pooled corpus, Presidio best at 0.1385 span F1 |
| Zaratiana et al. GLiNER2-PII. arXiv 2605.09973 | https://arxiv.org/abs/2605.09973 | multilingual PII model, languages not listed, Thai not mentioned |
| Panjwani. CAMP. arXiv 2604.16521 | https://arxiv.org/abs/2604.16521 | multi-turn cumulative exposure with a de-masking layer |
| Albanese, Ronco, D'Ippolito. Anonymous-by-Construction. arXiv 2603.17217 | https://arxiv.org/abs/2603.17217 | local-LLM realistic substitutes, compared with Presidio and Google DLP |
| Ahrend et al. Safer Reasoning Traces: Measuring and Mitigating Chain-of-Thought Leakage in LLMs. arXiv 2603.05618 | https://arxiv.org/abs/2603.05618 | output-side PII leakage and four filter types as gatekeepers |
| Jeon, Kim, Shin. RedacBench. arXiv 2603.20208 | https://arxiv.org/abs/2603.20208 | policy-based redaction benchmark |
| Jiang et al. Paradox of De-identification. arXiv 2602.08997 | https://arxiv.org/abs/2602.08997 | position paper on quasi-identifier re-identification |
| Zhou, Mireshghallah, Li. Operationalizing Data Minimization for Privacy-Preserving LLM Prompting. arXiv 2510.03662 | https://arxiv.org/abs/2510.03662 | minimal-disclosure prompts |
