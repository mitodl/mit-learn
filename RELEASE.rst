Release Notes
=============

Version 0.90.2
--------------

- Fail CI on frontend changes once the frontend moves to learn-frontend (merge at cutover) (#4452)
- Keep user list item moves within their own list (#4525)
- Pin @j178/prek in the root package.json for the frontend split (#4451)
- Serve only the current user's profile and drop username from profiles (#4500)
- Sort warehouse MITx Online child programs by requirement tree order (#4497)
- Add a nav landmark and list markup to the shared Breadcrumbs component (#4499)
- Restyle the Support page to the new design (#4471)
- Use SummaryCard for the home page's Explore, Learn and Earn items (#4492)
- Bump smoot-design to 6.46.0 so chats follow new replies and Contact Us can hide its support button (#4511)
- Add a command to merge forked Learn accounts (#4506)
- Update the MITx Online API client to 2026.1215.1 (#4505)
- Declare tzdata as a runtime dependency (#4509)
- Share the compliance form between the just-in-time dialog and other pages (#4488)
- Update apache/apisix Docker tag to v3.21.0 (#4372)
- Update dependency prek to v0.6.1 (#4442)
- Lock file maintenance (#4375)
- Show duration on video and podcast episode cards, drop format from learning materials (#4487)
- feat: store OCW licenses for videos and video playlists (#4467)
- remove learning resources children (#4489)
- Pull the external news and events feeds from the warehouse (#4429)
- Skip a feed's prune when any of its items fails to load (#4465)
- Bump smoot-design to 6.45.0 (#4494)
- Support local decision models (e.g. local Ollama) through ol-llm (#4483)
- Hybrid Search: Store long-form content as a multivector (Rank resources by their content text in hybrid search) (#4479)
- Fix MITPE events ETL crash on mixed-timezone time ranges (#4486)
- Use MITx Online's purchasable_object type for receipt lookups (#4438)
- Match the redesigned home page's mobile design (#4485)

Version 0.89.8
--------------

- Fill the home page's Explore, Learn and Earn cards from featured lists (#4456)
- Add SummaryCard, one card for the home, Explore, Learn and Earn redesign (#4482)
- Bump @mui/material and friends to the v7 line (#4476)
- Update dependency Django to v5.2.20 [SECURITY] (#4480)
- Update dependency filelock to v4.3.0 [SECURITY] (#4443)
- add unit summary as claim (#4460)
- Honor default=False in is_enabled (#4484)
- Redesigned home page and header behind home-page-redesign (#4436)
- Upgrade Storybook to 11 on Vite and fix erroring stories (#4477)
- mitxonline languages (#4469)
- Remove the unused recommendation-bot and video-playlist-page flags (#4464)
- Remove the old resource cards and the card's root onClick (#4466)
- Remove the department-page-redesign flag (#4450)
- Read content-file search from a configurable Qdrant collection (#4430)
- Don't send subscription digest emails to inactive users (#4472)

Version 0.89.7
--------------

- Revert litellm to 1.100.4 to fix 500s on search cache hits (#4474)
- Pull learning resource view counts from the warehouse (#4445)
- chore: remove the ocw-next netlify cors origins from app_vars.sh (#4457)
- Keep learners' program certificates when their email changes or differs in case (#4449)
- Add featured lists: named slots that point pages at learning paths (#4455)
- Use Wagtail SEO title and description on product pages (#4461)
- Keep a translated course's transcript in its own language (#4453)
- Bump ol-llm to 0.0.22 and wire the Azure decision endpoint (#4454)
- Handle DOMPurify's null fragment and Celery 5.7's empty-group chain (#4462)
- Carry pytest's test settings in pytest.ini instead of CI (#4459)
- Fixes for problem figure cropping (#4433)
- feat(security): send nosniff and Referrer-Policy on learn.mit.edu, drop X-Powered-By (#4165)
- Fix figure crop offsets on PDFs with a cropped page box (#4448)
- Rename Inactive to Not active (#4463)
- hubspot page tracker (#4432)
- Bump smoot-design to 6.44.2 so Contact Us keeps the learner's email after filing (#4447)
- Bump smoot-design to 6.44.1 (#4444)
- Prepare the content summarizer for gpt-6-luna (#4435)
- Announce the learner count in the Courses menu and toggle courses with Space (#4440)

Version 0.89.4
--------------

- Reduce layout shift from the resource drawer and search AI Overview (#4441)
- Match the shorts playlist and short pages to their designs (#4422)
- Find options by text in the ContractLearnersPage 52-course menu tests (#4439)
- Show Not enrolled, Completed and Inactive across all courses (#4434)
- Open external links in CMS HTML in a new tab (#4400)
- feat: add a sitemap index of OCW course sitemaps (#4387)
- Pull Canvas courses and content files from the warehouse (#4416)
- Keep course assessments out of vector search and summaries (#4408)
- Remove unused and rarely-used prefetches on Learn homepage (#4431)
- Export Node heap, off-heap and GC metrics from the Next.js server (#4424)
- Add a command to backfill global_id from scim_external_id (#4340)
- chore(deps): mitol-django-scim 2026.10.30 -> 2026.11.13 (#4331)
- Upgrade isomorphic-dompurify to stop the SSR heap leak (#4428)
- Fix screen reader announcements in the Learners page Courses filter (#4418)
- fix: return 400 for a bad collection_name or group_by on content file search (#4390)
- fix: return DRF error responses from Qdrant views instead of 500s (#4378)
- docs: RFC 0007 — security headers for learn.mit.edu and the Learn API (#4157)
- Admin Learning Resource embedding context viewer (#4421)
- Add Optibot configuration (#4426)
- Hide the seat count on uncapped contracts' Seat utilization stat (#4419)
- Integrate Rustfs for S3 like storage support (#4407)
- fix: build the profile name from SCIM name parts when fullName is missing (#4411)
- fix: show saved certificate and education answers on the profile page (#4412)
- fix: render Vietnamese names in certificate PDFs (#4414)
- Evaluate PostHog feature flags on the Next.js server (#4350)

Version 0.89.3
--------------

- Treat an XML entity declaration as malformed in OlxArchive (#4156)
- Stop writing profile fields to the learner's shared memory (#4409)
- resource id filter (#4403)
- remove extra transcripts from content files (#4382)
- add profile claim tables (#4335)
- Add a Not enrolled tile to the B2B dashboard's Learner progress section (#4404)
- Bump smoot-design to 6.44.0 for the Contact Us Help label and admin-edited text (#4415)
- Add a --load mode to backpopulate_ovs_data for local dev (#4397)
- Show only a message when no learners match on the B2B Learners page (#4405)

Version 0.89.2
--------------

- Reorder the Support page sections (#4399)
- Show shorts playlists as a grid of vertical cards (#4376)
- Order the B2B Monthly engagement table from most recent month to least (#4406)
- Say how delivery assets send allow_mass_unpublish (#4293)
- Show one column per course and list Not enrolled members on the B2B Learners page (#4380)
- Add a command to set topic descriptions from the topic copy sheet (#4389)
- Keep omitted test_mode courses out of the warehouse unpublish limit (#4365)
- Count an edit to a published Canvas syllabus in the course checksum (#4385)
- Remove the legacy OVS video ETL (#4384)
- Update dependency katex to ^0.19.0 [SECURITY] (#4394)
- Update dependency soupsieve to v4 [SECURITY] (#4355)

Version 0.88.8
--------------

- Bump smoot-design to 6.43.0 for the Contact Us review and new-thread changes (#4392)
- Show practice problems in the learning resource drawer and cards (#4381)

Version 0.88.7
--------------

- Show vertical videos at their own aspect ratio (#4351)
- Update educator page links and copy, hide Stay connected (#4363)
- Ability to promote practice problems to searchable learning materials (#4329)
- Don't offer Start on an archived run on dashboard cards (#4344)
- Use the published API client instead of a checked-in copy (#4366)
- Assert uv.lock stays on revision 5 (#4328)
- Drop the columns left by the is_b2b and SEO override expand migrations (#4341)

Version 0.88.5
--------------

- Update Support page copy and move initiatives to the end (#4364)
- fix: leave prek out of the production image (#4360)
- Show MITx Online enrollment and checkout messages on the dashboard (#4347)
- update qdrant version (#4361)
- Test more kinds of bad cta_link in the OVS webhook (#4224)
- chore: add a 7-day npm release-age gate to Yarn (#4348)
- Refuse to merge unreleased API clients, and add a branch-client script (#4359)
- Clarify the B2B dashboard's Learner progress section and completion labels (#4349)
- Bump smoot-design to 6.42.0 for Send request and Cancel on the ticket review (#4352)
- Add the Support page at /support (#4338)
- Sweep OVS playlists left published with no published video (#4239)
- Add the extracted_content_files webhook (#4223)
- Install local-dev's dev deps before the source copy (#4345)
- Unpublish OVS playlists the webhook empties (#4225)
- fix(users): set username to the lowercased email where it is something else (#4197)
- Load a run's units from the warehouse with its content files (#4290)
- units admin and api (#4339)

Version 0.88.3
--------------

- Restyle the Cyber Sale banner and simplify its payload (#4357)
- Update dependency opentelemetry-api to v1.45.2 [SECURITY] (#4354)
- Upgrade Next.js to 16.4.6 for the 16.4.5 security fixes (#4346)
- Update dependency oauthlib to v4.0.1 [SECURITY] (#4283)
- Update dependency pyasn1 to v0.6.5 [SECURITY] (#4284)
- Update dependency prek to v0.5.9 (#4280)

Version 0.88.2
--------------

- List only published articles at /articles (#4320)
- Run the warehouse catalog syncs when the data platform rebuilds their views (#4291)
- Update the ETL cutover runbook for delivery sensors and RC rehearsals (#4292)
- Queue a resource's search upsert only after its transaction commits (#4237)
- Pin LITELLM_CUSTOM_PROVIDER in pytest.ini (#4343)

Version 0.88.1
--------------

- Remove the external-schema write guard left over from Hightouch (#4302)
- Hide dashboard details links to product pages that don't load (#4325)
- Write profile notes to the learner's shared memory (#4326)
- refactor and reduce complexity of learning_resources/converters/opendataloader_llm_converter.py (#4306)
- Export the B2B Learners CSV in 100-learner pages (#4336)
- Add the Cyber Sale banner on MIT Learn (#4332)
- Find the option by text in the 51-module ContractLearnersPage test (#4337)
- Bump smoot-design to 6.41.0 for the Contact Us escalation button (#4333)

Version 0.88.0
--------------

- handle large units (#4297)
- Put Modules before Status on the B2B Learners page, and disable Status until a module is selected (#4318)
- Remove the search-ai-overview feature flag (#4321)
- Remove the account-management and program-letters PostHog flags (#4324)
- Remove brotli uv exclude-newer override (#4314)
- Replace the website content draft filter with ?status (#4313)
- Remove the arithmix and hacksnack feature flags (#4322)
- Remove the b2b-contract-manager-dashboard, b2b-analytics-dashboard and b2b-data-consent flags (#4323)
- Expect the /switch-session redirect in the sign-up-return checkout test (#4327)
- Clamp the card's parent course name at two lines (#4317)
- fix: send checkout through MITx Online's /switch-session (#4311)
- Add the Educator page (#4260)
- Do not reject OVS webhook videos with a non-allowlisted cta_link (#4315)
- Drop the By enrollment view and hide unconsented learners (#4266)

Version 0.87.3
--------------

- Purge website content pages by path surrogate key (#4263)
- Send signed-out enroll clicks to sign-up and finish the enrollment after (#4277)
- Move the load tests to mitodl/load-testing (#4307)
- Clear channel caches when a channel is saved in admin (#4261)
- Drop the custom enum template; hardcode the profile choice labels (#4308)
- fix(widgets): remove the People widget type (#4310)
- Remove dead catalog-filter event emission (#4309)
- Update gtm docs (#4305)
- chore(deps): remove unused safety to unblock filelock 4 (#4303)
- Log in SCIM-provisioned users by their external id and prefer linked rows (#4248)
- feat(b2b-learner-analytics): Match the Progress grid's Modules filter to the topic page's facet controls (#4246)
- Keep Celery workers on the structlog logging configuration (#4289)
- Read actively_enrolled_* on the B2B analytics dashboard (#4298)
- Offer Start on a program course whose enrolled runs have all ended (#4257)
- Show the price in the mobile enroll button (#4276)

Version 0.87.2
--------------

- Remove the resource-card-redesign flag (#4295)
- Put cards' actions beside the metadata, off the image (#4294)
- run level claims (#4270)
- Management command for running pdf to markdown for arbitrary courses (#4281)
- Remove Sloan news/events ETL (#4274)
- upgrade qdrant (#4267)
- Read OLX blocks whose url_name has a colon (#4264)
- Remove the unused org-wide analytics page (#4273)

Version 0.87.0
--------------

- Show "Free", not "Free to audit", on redesigned cards (#4275)
- Fix ProgramAsCoursePage enroll-button test timeouts (#4286)
- Backport PDF processing fixes and a structuring pass to the converter (#4235)
- Delete mit_edx resources and remove ETLSource.mit_edx (#4254)
- Treat program enrollment mode "upgrade" as paid alongside "verified" (#4195)
- Prefer an upcoming run over an ended one on dashboard cards (#4256)

Version 0.86.5
--------------

- Fix render loop on news and article pages with resource cards (#4269)
- Keep the department title and Follow pill clear of the hero photo (#4243)
- Show run-specific actions only in run rows on multi-run dashboard cards (#4240)
- Don't record a decline when a learner cancels the data consent dialog (#4265)
- feat(b2b-learner-analytics): learner summary panel with activity counts (#4226)
- Upgrade posthog-js to 1.442 and use env vars as flag fallbacks instead of bootstrapping (#4236)
- Say analytics are on their way for an org or contract not loaded yet (#4247)
- Update dependency syncpack to v14.3.1 (#3851)
- Update dependency pypdf to v6.21.4 [SECURITY] (#4249)
- Anchor the login and logout URL patterns (#4181)
- Expire cached views by TTL instead of an hourly clear (#4253)
- Speed up CI: drop coverage, split out Python checks, unchain the container build (#4259)
- context and unit claim extraction tasks (#4178)
- Add an Openly Licensed Content section to the Terms of Service (#4207)
- Resource card redesign: two-line titles, inline actions, wider search spacing (#4238)
- Stop the program certificates 500 and give certificates without a MicroMasters id no letter (#4198)

Version 0.86.4
--------------

- Fix render loop on news and article pages with resource cards (#4269)

Version 0.86.3
--------------

- Redesign certificate web view and PDF to the new Figma layout (#4228)
- Add warehouse-pull sync tasks for content files (#4222)
- Read only the content file columns a YouTube shadow compares (#4245)
- Fix flaky ResourceCardView test with duplicate metadata labels (#4244)
- Fix order-dependent learning path bad-data test (#4242)
- Bump smoot-design to 6.40.0 (#4232)
- Fold the two YouTube ownership checks into one (#4221)
- Refuse a learning_resources webhook batch that would mass-unpublish (#4220)
- Update dependency prek to v0.5.6 (#4217)
- Gtm cleanup architecture refactor (#4062)
- feat(b2b-learner-analytics): show content progress, filter the grid by module, and match the enrollment view's counts (#4129)
- Update dependency pypdf to v6.21.4 [SECURITY] (#4231)

Version 0.86.2
--------------

- Pin posthog-js to 1.297.2 to restore feature flags on RC (#4230)
- feat: placement of department's images in hero banners (#4172)
- Open one letter per program from the letter link (#4218)
- fix(scim): require the scim OAuth2 scope on SCIM requests (#4191)
- Remove python-social-auth, unused since the APISIX cutover (#4215)
- Lock file maintenance (#4213)
- Load YouTube playlists inline in a shadow run (#4058)
- Resource card redesign: centre price lines beside the bookmark, "Certificate of Completion" reads "Certificate" (#4211)
- Run a webhook batch as a shadow when the webhook shadows its pairs (#4057)
- chore(deps): update prettier to 3.9 and eslint-plugin-styled-components-a11y to 2.2 (#4214)
- fix(vector_search): retrieve payloads for the final hits only (#4208)
- Add a shadow run for an ETL source's new pipeline (#4056)
- chore(load_testing): refresh lockfile (#4209)
- Remove mit_edx ingestion and the course blocklist (#4193)
- Gate the course outline section on the CMS show_course_outline toggle (#4043)
- Show the 404 page for missing or revoked program letters (#4196)
- Refuse program letters for revoked certificates (#4182)
- Update dependency pypdf to v6.21.2 [SECURITY] (#4192)
- Use the generated ol-analytics-api client for the B2B dashboard (#4127)
- refactor(b2b): read certified_learners from contract utilization (#4116)
- Remove the Unified Ecommerce cart page and EcommerceFeature (#4205)

Version 0.85.5
--------------

- Redesign learning resource cards behind the resource-card-redesign flag (#4170)
- Generate course profile claims for a run's context unit (#4180)

Version 0.85.4
--------------

- Let the Follow pill follow the end of the channel title (#4202)
- Program dashboard: show "Other courses in this program" across all tracks (#4169)
- Treat env feature flags as final when PostHog has no api key (#4189)
- feat(b2b-learner-analytics): show last activity date in progress grid cells (#4122)
- Send the learner's name and username with the Contact us intake (#4175)
- feat(b2b): add shared navigation across contract manager pages (#4125)

Version 0.85.3
--------------

- Remove the topic channel's pre-redesign page (#4200)
- Emit Review structured data for product page testimonials (#4084)
- fix(auth): link email-matched legacy users to their global_id (#4019)
- add loader that wait for Posthog api call response and then render the Topic pages (#4185)
- Open the compliance dialog on fields CyberSource rejects (#4085)
- Remove temporary certifi exclude-newer exemption (#4171)
- Update dependency litellm to v1.100.4 [SECURITY] (#4179)
- Show a requirement group's description on its program dashboard cards (#4146)
- Render user-list and learning-path pages with the condensed card (#4168)
- Update dependency Django to v5.2.18 (#4161)
- feat(auth): send an S256 PKCE challenge on account action requests (#4167)
- Add a warehouse-pull sync task for OCW courses (#4135)
- adding initial frontend changes (#4158)

Version 0.85.1
--------------

- Even out the search card's foot when nothing is filtering (#4173)
- Update dependency pypdf to v6.21.2 [SECURITY] (#4162)
- Trace LiteLLMEncoder's embedding requests to Opik through ol-llm (#4134)
- fix(deps): upgrade brotli to 1.2.1 for CVE-2026-111497 (#4163)
- fix(docker): make production the default build target (#4159)
- Channel page redesign: filter counts, the search card, the tab row, an empty state, and a white topic hero (#4133)
- Update dependency pypdf to v6.21.1 [SECURITY] (#4153)
- Update dependency @sentry/nextjs to v10.75.2 [SECURITY] (#4150)
- Add certifi>=2026.10.19 constraint (eMudhra CA compromise) (#4152)
- Update dependency pypdf to v6.21.1 [SECURITY] (#4151)
- Update dependency djangorestframework to v3.18.2 [SECURITY] (#4149)
- Fix flaky ArticleEditor autosave tests: bump happy-dom, wait for saves to settle (#4148)
- Route azure/ models to Azure OpenAI with workload identity (#4020)
- Bump smoot-design for the outlined chip fix, keeping the homepage trending chips unchanged (#4136)
- Bump certifi to 2026.10.19 (eMudhra CA compromise) (#4147)
- Mount the flag-gated Contact Us launcher (#4139)
- Add Misrepresentation to Honor Code Standards of Conduct (#4143)
- Check ETL ownership in the remaining legacy entrypoints (#4138)
- Add warehouse-pull sync tasks for MITx Online courses and programs (#4137)
- remove clause e (#4144)
- fix migration (#4145)
- Generate course profile claims for a unit (#4121)
- Exclude Sloan and Professional Education from home page featured carousel (#4141)
- Fix flaky ContractAdminPage CSV export test (#4131)
- Fixes for canvas pdf processing (#4126)
- Update opensearchproject/opensearch Docker tag to v3.3.2 (#3911)
- build(deps): bump next from 16.2.7 to 16.4.2 (#4124)
- Stop matching asset names that differ by a dropped separator (#4106)
- Hide edX content files until their release date (#4093)
- Build course units from edX OLX archives (#4095)

Version 0.84.2
--------------

- Apply the topic page redesign to department channels (#4119)
- feat(settings): add course notification preferences to dashboard settings (#3960)
- Move the OLX exclusion helpers into an OlxArchive class (#4101)
- Show program tracks on the program dashboard (#4100)
- build(deps): bump handlebars from 4.7.9 to 4.7.10 in /load_testing (#4123)
- Update dependency sharp to v0.35.5 [SECURITY] (#4053)
- Update zizmorcore/zizmor-action action to v0.6.4 (#4086)
- Update dependency cairosvg to v2.9.1 [SECURITY] (#4070)
- Search for a channel's featured list instead of scrolling to it (#4113)
- Let course staff open courseware before the start date (#4036)
- Qdrant/search: Dedup courses that change platforms (#4112)
- feat(b2b-learner-analytics): paginate the progress grid on the server and keep learner filters in the URL (#4099)
- fix(b2b-analytics): type monthly_active_learners as nullable and update its tooltip (#4114)
- chore: remove leftover Heroku artifacts (#4115)
- feat(b2b-learner-analytics): show declined vs. not-recorded consent on the learners page (#4110)

Version 0.84.0
--------------

- Topic page resdesign: Merge course and program tabs (#4094)
- Mark program as course complete when all modules are complete (#4076)
- Add warehouse-pull sync tasks for xPRO courses and programs (#4054)
- Add warehouse-pull sync tasks for YouTube and podcasts (#4050)
- feat(b2b): add a Needs attention card and keep learner directory filters in the URL (#4067)
- Import mitxonline APIs from their partitioned client versions (#4079)
- Show program tracks on the program product page (#4072)
- Identify signed-in users for HubSpot (#4074)
- build(deps): bump axios to 1.20.0 (#4098)
- Fill full description for mitxonline courses with extended detail from wagtail api (#4089)
- fix(docker): install runtime libcairo2 so the image runs on DHI Python (#4097)
- Update dependency social-auth-core to v5 [SECURITY] (#3991)
- Keep a website content item's type fixed after creation (#4083)
- fix ocw video matching (#4063)

Version 0.83.3
--------------

- Revert "fix(learning_resources): gate summary/flashcards like content on ContentFileViewSet (#3999)" (#4091)
- feat(b2b-learner-analytics): add a progress grid view to the contract learners page (#4077)

Version 0.83.2
--------------

- Use mitxonline's variant labels in the variant picker (#4066)
- Change data consent dialog's Decline button to Cancel (#4071)
- Redesign the topic channel page to match the Figma design (#4044)
- fix(ssr): send a first-party User-Agent from the SSR API client (#4061)

Version 0.83.0
--------------

- Stop caching the website content listing (#4073)
- fix: typeography issue on video series page (#4082)

Version 0.82.0
--------------

- Upgrade contract audit enrollments via one-click enroll on Continue (#4052)
- Add generic /api/v1/webhooks/learning_resources/ endpoint (Cohort 2 webhook delivery) (#3557)
- update dialog copy (#4069)
- Renumber the b2b_only migration to 0130 (#4065)
- Publish public mitxonline runs that are attached to a contract (#4055)
- Add per-source ETL write ownership (legacy, warehouse or webhook) (#3565)

Version 0.81.9
--------------

- Display backend error message on enrollment failure (#3918)
- feat(website-content): infer the SEO title and description, overridable (#4028)
- Support staff-enrolled contract runs with no b2b_contract (#4035)
- make credential metadata GET not require auth (#4049)

Version 0.81.8
--------------

- feat(b2b): enable the Last activity column and the module filter (#4025)
- Dismissable AskTim search summary (#4046)
- default to ordering by popular on the tail end of searches without queries (#4048)
- Ensure vector search does not return unpublished resources (#4040)
- Redirect /universal-learning/ai to /organizational-learning (#4031)
- Refresh uv.lock to clear pip-audit advisories (#4024)
- Fix FAQ accordion content shift when a panel closes (#4029)
- Keep deindexing after a not_found in an earlier batch (#3980)

Version 0.81.6
--------------

- Data consent follow-ups: ask before navigating, redirect on decline, fixed checkbox label color (#4026)
- Do not ingest OLX tabs, about pages and course settings learners can't reach (#4014)
- Hybrid search: default sort by featured courses  (#4033)
- feat(b2b-analytics): add a Learner progress section to org/contract analytics (#4004)
- Style fixes for AskTim search overview/summary (#4032)
- chore: remove the interim pre-commit.ci ci: block (#4037)
- fix migration (#4038)
- Generate credential metadata for programs (#3975)
- Delete runs that moved to another course (#4015)
- ci: run hooks with prek and autofix.ci (#4027)

Version 0.81.4
--------------

- gate learner analytics on its own feature flag (#4018)
- Require B2B data consent on the contract dashboard (#4006)
- Stop the first autosave navigating out of the editor (#4016)
- fix(webhooks): stop leaking the real OCW_WEBHOOK_KEY into logs/Sentry (#3988)
- fix(auth): disable ApisixUserMiddleware by default in local dev/codespaces (#4002)
- fix(b2b): show learner email and icon avatar when name is blank (#3992)

Version 0.81.3
--------------

- Asktim Summary in search results (#3994)
- Fix OLL archive content ingestion (#3973)
- Read the warehouse catalog and schema from settings (#4005)
- Fall back to the original image before the default image (#4007)
- feat(website-content): require SEO fields to publish, and align the published control bar (#4009)
- Do not follow redirects when fetching OVS transcripts (#4003)
- fix(learning_resources): gate summary/flashcards like content on ContentFileViewSet (#3999)
- fix(widgets): remove the unused RSS Feed widget type (#4000)
- Update pre-commit hooks and adapt to ruff 0.16 (#3993)

Version 0.81.1
--------------

- feat(website-content): render the SEO title and description into the page head (#3996)
- feat(website-content): persist the SEO title and description (#3985)
- fix(webhooks): make WEBHOOK_SECRET fail closed instead of using a public default (#3970)
- Smooth FAQ accordion open/close animation (#3997)
- feat(website-content): save drafts automatically, drop the draft button (#3978)
- Posthog checkout_completed event (#3982)
- fix: scope unsubscribe lookup to the requesting user's own subscriptions (#3984)
- Sanitize MITPE news and events summary/content like sibling sources (#3977)
- feat(website-content): unpublish published items from the listing card (#3963)
- Re-ingest content files of republished runs, fix inconsistent contentfile (de)indexing  (#3976)
- add back schedule and fix admin criteria text field (#3989)

Version 0.80.18
---------------

- feat(product-pages): render CMS-managed testimonials and FAQs on course and program pages (#3969)
- Re-enable Next.js image optimization (#3983)

Version 0.80.17
---------------

- fix: more design QA fixes for Organizational Learning page (#3986)
- fix(news): escape interpolated text/attrs when extracting news summaries (#3972)
- feat: add B2B contract learner directory page (#3958)
- fix: align Organizational Learning page with Figma design QA (#3971)
- feat: add hover explanation for Active learners, fix clipped month label in engagement chart (#3966)
- Track begin-checkout analytics for enrollments (#3959)

Version 0.80.15
---------------

- credential metadata task (#3950)
- Skip unreferenced static files when ingesting edX course archives (#3942)
- Mark the Django session cookie Secure by default (#3968)

Version 0.80.14
---------------

- adding link to program letter in dashboard (#3965)
- Update actions/deploy-pages action to v5 (#3897)
- feat(product-pages): render CMS-managed FAQs on course and program pages (#3954)
- feat: show a learner's own program price as an applied-savings breakdown (#3943)

Version 0.80.13
---------------

- fix: updated copy and small design edits (#3949)
- feat(learning-resources): make published website content searchable by topic (#3944)
- Pass platform parameter to AskTim (#3956)
- Make playlist unpublish assertion order-insensitive (#3938)
- hybrid search - fix program boosting, add IDF modifier to sparse vectors (#3947)

Version 0.80.9
--------------

- refactor: drop unused queries for the B2B organization/contract page endpoints (#3948)

Version 0.80.8
--------------

- Match Canvas run ids containing slashes in tutor problem routes (#3951)
- build: bump @mitodl/mitxonline-api-axios to 2026.9.16 (#3952)

Version 0.80.7
--------------

- feat(website-content): persist the settings drawer's topic selections (#3935)

Version 0.80.6
--------------

- feat: report JIT compliance dialog save failures to Sentry (#3945)
- Surface and log HubSpot form submission errors instead of failing silently (#3919)
- Admin controls for vector search (#3933)
- Remove the unused UserWebsite model and API (#3941)

Version 0.80.5
--------------

- fix: copy update for cta button (#3939)
- Ingest .py canvas tutor problem files, add TutorProblemFile admin (#3930)
- fix: copy update to hero section (#3936)
- feat(website-content): unpublished the article and remove the news feed entry on unpublish (#3927)
- feat: Add B2B organizational learning landing page (#3846)
- feat: Improve B2B analytics dashboard navigation and layout (#3906)

Version 0.80.2
--------------

- Only offer a run's courseware once it has started (#3925)
- chore: refresh drf-lint baseline for ORM003-ORM006 (#3928)
- fix(sentry): set max_request_body_size to small and scrub Postgres DETAIL rows (#3915)
- Sanitize and render rich-text descriptions from OVS (#3879)
- Build internal resource links from learn_url (#3885)
- Update dependency sharp to v0.35.4 [SECURITY] (#3917)
- Skip staff-only OLX content when ingesting edX course archives (#3909)
- Update certificate description in Product Page CertificateTrackCard (#3924)

Version 0.80.1
--------------

- Extract edX course archives with tarfile instead of shelling out to tar (#3922)
- Generate credential metadata (#3893)
- Fix PostHog search-term tracking (#3908)
- fix: flaky SessionSelect test tied to today's date (#3916)
- Return a resource's URL slug as a top-level API field (#3913)
- Use the shared smoot-design UserMenu in Learn's header (#3907)
- Add per-run context menus to the sibling runs accordion (#3894)
- fix "sort by upcoming" for learning materials in search (#3886)

Version 0.79.0
--------------

- Skip a podcast feed with an unparseable episode instead of aborting the run (#3892)
- Update actions/setup-node action to v7 (#3898)
- Run yarn zip conversion single-threaded to avoid Renovate OOM (#3904)
- fix(docker): install chromium from trixie instead of Debian sid (#3905)
- Migrate off the legacy MUI Grid API (prerequisite for #2770) (#3867)
- Rename department 21M from Music and Theater Arts to Music (#3669)
- Update actions/upload-pages-artifact action to v5 (#3899)
- Update astral-sh/setup-uv action to v10 (#3900)
- Update codecov/codecov-action action to v7 (#3901)
- Update SimenB/github-actions-cpu-cores action to v3 (#3902)

Version 0.78.6
--------------

- Update dependency @faker-js/faker to v10.5.0 [SECURITY] (#3896)
- Globally Enable Hybrid Search (#3895)
- Don't publish youtube playlists or podcasts that have no videos/episodes (#3882)
- Bump openapi-generator v7.2.0 -> v7.25.0 and regenerate the client (#3870)

Version 0.78.5
--------------

- fix(docker): force non-interactive conffile resolution for the sid chromium install (#3888)
- Trust X-Forwarded-Proto from the API gateway (#3876)
- fix: Make unenrolled module titles keyboard-focusable (#3871)
- Take the canonical page URL from learn_url (#3863)
- Bound Renovate to the service versions we actually run (#3865)
- Add refunds to the receipt page (#3823)
- vector search: add course metadata to context (#3852)
- Revert "Pin chromium to 149.0.7827.196 to avoid broken 150 headless build (#3584)" (#3878)
- Move the shared media players into page-components (#3875)
- vector search: embedding call request hedging (#3853)
- Update dependency youtube-transcript-api to >=1.2.4,<1.3 (#3861)

Version 0.78.2 (Released September 01, 2026)
--------------

- Checkout completed and account created GTM events (#3795)
- Unify actions/checkout on v7.0.1 (#3866)
- Clear the a11y findings eslint-plugin-styled-components-a11y 2.2 adds (#3868)

Version 0.78.1 (Released September 01, 2026)
--------------

- adding initial fix (#3872)
- Per-product Stay Updated HubSpot form id (frontend) (#3844)
- Update dependency tiktoken to >=0.13,<0.14 (#3860)
- feat(b2b): render the analytics dashboard scoped to a contract (#3773)
- fix: report the real status from handle_error instead of 405 (#3791)
- Use the green token instead of a hardcoded hex on product pages (#3847)
- feat: show podcast episode transcripts from the podcast:transcript tag (#3821)
- Remove remaining API endpoint N+1 queries (#3845)
- Update dependency drf-spectacular to >=0.30,<0.31 (#3858)
- Update dependency ruff to v0.16.3 (#3859)
- Submit and link each resource under one URL, from learn_url (#3843)
- Update dependency litellm to v1.96.2 (#3857)
- Update redis Docker tag to v8.10.0 (#2706)
- feat(cohort-1): MicroMasters/MITx Online certificate warehouse-pull sync (#3808)
- ci: add a ci-gate job so one required check can cover the whole suite (#3825)
- Overridable Mutation Error Toast (#3837)
- Show Stay Updated based only on the CMS page flag (#3841)
- staleness penalty for vector search results (#3834)
- Update dependency Django to v5.2.17 [SECURITY] (#3849)
- Update dependency social-auth-app-django to v5.6.0 [SECURITY] (#3850)

Version 0.77.15 (Released August 27, 2026)
---------------

- Hide course-count copy for programs made of programs (#3840)

Version 0.77.14 (Released August 27, 2026)
---------------

- Add learn_url, a resource's location within Learn (#3824)
- Query param whitelist (#3828)
- Don't let one unreachable podcast feed abort the ETL (#3836)
- Fix flaky payment-deadline date assertions in ProductSummary tests (#3838)

Version 0.77.13 (Released August 26, 2026)
---------------

- Fix ContentFile duplicates causing MultipleObjectsReturned in ingestion (#3831)
- Add some initial docs on gtm (#3797)
- Update dependency @mitodl/mit-learn-api-axios to v2026.8.17 (#3810)
- Update dependency @mitodl/smoot-design to v6.33.1 (#3811)
- fix: point LinkedIn credential link at VerifierPlus instead of raw JSON download (#3830)

Version 0.77.12 (Released August 26, 2026)
---------------

- Add department 21T (Theater Arts) (#3668)
- Preconnect to the API and Typekit origins (#3819)
- Add a content-engagement panel to the B2B analytics dashboard (#3806)

Version 0.77.11 (Released August 25, 2026)
---------------

- fix: bump version for arithmix game (#3832)
- vector search completeness penalty (#3805)
- feat(cohort-1): StarRocks warehouse-pull ETL machinery (#3807)
- Update dependency llama-index-llms-openai to >=0.7.10,<0.8 (#3826)
- Update dependency posthog to v7 (#2765)
- Update Django to 5.2 (#3768)
- fix: bullet lists and mailto links in About section  (#3802)
- Revert broken Renovate merges (#3812-#3816) (#3822)
- Update dependency tiktoken to >=0.13,<0.14 (#3816)
- Update dependency ruff to v0.16.2 (#3815)
- Update dependency llama-index-llms-openai to >=0.7.10,<0.8 (#3814)
- Update dependency litellm to v1.95.0 (#3813)
- Update dependency drf-spectacular to >=0.30,<0.31 (#3812)
- Update apache/apisix Docker tag to v3.17.0 (#2708)
- Drive React Query staleTime from the CDN TTL (#3804)
- get rid of duplicate course checks (#3803)
- feat: add a Failed filter tab to the B2B contract admin page (#3778)
- Clear redis cache on a schedule (#3789)
- adding fix for hiding offeror facets in hybrid search (#3786)
- chore(deps): mitol-django-observability 2026.3.11 -> 2026.8.19 (#3796)

Version 0.77.10 (Released August 24, 2026)
---------------

- version bump for the mynumber and hacksnack games (#3798)
- always select currently running course run for card context (#3792)
- refactor(otel): own the OpenTelemetry setup instead of patching Sentry's (#3788)
- Display price ranges on product pages (#3794)
- Make apisix userinfo updates togglable (#3747)
- make canvas etl resistant to pod culling (#3779)
- fix(otel): continue the edge trace by extracting W3C traceparent (#3787)
- Update Terms of Service (MicroMasters bundle, AI Tutor, date) (#3767)
- feat(settings): change email and password via Keycloak (#3726)

Version 0.77.8 (Released August 19, 2026)
--------------

- Batch the PostHog view-event loader instead of querying per event (#3785)
- feat: Collect required compliance fields before any enrollment or checkout (#3766)
- receipt page (#3717)
- Allow for null course ids in webhook payload (#3776)
- make healthcheck resistant to k8 pod culling (#3760)

Version 0.77.7 (Released August 18, 2026)
--------------

- Show the game sub-nav above Arithmix (#3774)
- chore(otel): delete a dead flag and fix a setting name that was never read (#3783)
- Page the podcast and video sitemaps off the summary endpoint (#3759)
- docs(otel): say plainly that the OTEL sampler is a ceiling over both destinations (#3781)

Version 0.77.6 (Released August 17, 2026)
--------------

- Stream PostHog parquet in batches instead of exploding it into Series (#3780)

Version 0.77.5 (Released August 17, 2026)
--------------

- constrain percolation to percolate index (#3764)
- perf(metadata): skip the jsdom sanitize for markup-free descriptions (#3772)
- Vector search performance enhancements (#3754)
- Update dependency sharp to v0.35.0 [SECURITY] (#3740)

Version 0.77.4 (Released August 17, 2026)
--------------

- Sitemap fix, 1 of 2: Add canonical_parent_ids and resource_type to the summary endpoint (#3758)
- Clear featured-list caches when featured learning paths are edited (#3757)
- Order topics deterministically in serialization queryset (#3765)
- Update dependency cryptography to v50 [SECURITY] (#3741)
- Update opendataloader-pdf to 2.x (#3763)
- fix: Cards only link to canonical URLs (#3745)
- fix: bump the hacksnack game version (#3762)
- fix: add navbar for games (#3744)
- fix(content_feedback): prevent anonymous rate-limit bypass via spoofed X-Forwarded-For (#3751)
- Bump cipher-base from 1.0.4 to 1.0.7 (#3755)
- Bump protobufjs from 7.5.4 to 7.6.5 (#3731)
- refactor youtube etl (#3739)
- passing canvas_course_ids to scheduled celery task (#3749)
- Bump pbkdf2 from 3.1.2 to 3.1.6 (#3732)
- Feat: Show email delivery status on ContractAdminPage seat table (#3733)
- Isolate per-file extraction failures in canvas and edX content syncs (#3753)
- prevent request forgery (#3743)
- Update @mitodl/mitxonline-api-axios to 2026.8.6 (#3734)

Version 0.77.3 (Released August 13, 2026)
--------------

- fix broken images in subscription emails (#3737)
- Fix: render podcast show descriptions as HTML instead of raw markup (#3721)
- feat(content_feedback): allow anonymous submissions (#3738)
- Fix Canvas archive change detection: deterministic checksum, save after load (#3728)
- Skip unchanged edX course archives before downloading from S3 (#3722)
- remove GITHUB_ACCESS_TOKEN (#3730)
- Fix: HTML leaking into meta description tags (#3727)
- Make recreate index resilient to pod culling (#3716)
- Fix PostHog view-event ETL crash from duplicate view events (#3714)
- Use CMS Certificate Title for program LinkedIn "Add to Profile" (#3518)
- Harden GH Actions supply chain: add zizmor static analysis + 7-day dependency cool-down (#3712)

Version 0.77.2 (Released August 10, 2026)
--------------

- Fix flaky url-matching tests with unique factory urls (#3724)
- Add course code to learning resource embedding context (#3700)
- Sort learning resources by denormalized view_count instead of live Count() (#3711)
- refactor: V1 — Clean up and de-duplicate the VideoPlaylistCollectionPage folder (#3706)
- added a fallback to populate run readable ids for contentfiles withou… (#3719)
- Include facets from urls in channel pages (#3695)
- mitxonline course numbers (#3703)

Version 0.77.1 (Released August 05, 2026)
--------------

- serializer performance - cache/re-use child serializer (#3713)
- feat: soft delete feature for news and articles content (#3681)
- Add trackFilterCourseCatalog GTM event (#3707)
- Rate-limit content_feedback submissions per user (#3705)
- Use psycopg's C implementation; drop unused psycopg2 and django-server-status (#3701)

Version 0.76.2 (Released August 03, 2026)
--------------

- fix hidden cta on product pages when the window is too short (#3704)
- test: pin course-run end dates so session options stay unambiguous (#3697)
- Readd dropped GTM calls (#3696)
- feat(b2b): org analytics dashboard for the manager surface (#3679)
- Fix flaky test:  deterministically sort  choices (#3689)
- Defer AI library imports to reduce process startup cost (#3683)
- add ocw topic to search (#3692)
- Identify posthog persons by keycloak global_id, not django pk (#3693)
- Fix oasdiff comment for large diffs (#3694)
- fix garbled non-Latin characters in certificate PDFs (#3685)
- fix: Show error message when a podcast episode fails to play (#3687)
- Strip trailing slash from channel_url (#3691)

Version 0.76.0 (Released July 29, 2026)
--------------

- Fix topic page pagination (#3682)
- Followup to #3646: skip contentless files in embed pre-pass, retry Qdrant blips, purge before embed (#3684)
- Slim learning resource API payloads and cache rendered JSON (#3675)
- one click upgrade for courses in verified program enrollments (#3671)
- Update dependency social-auth-app-django to v5.6.0 [SECURITY] (#3642)
- fix: Autocomplete chip overflow on learning path form (bump smoot-design) (#3676)
- Set Posthog Cookie on site domain, not mit.edu (#3680)
- fix: Remove course enrollment from cache on unenroll for instant UI update (#3674)
- feat: expose keycloak global_id on the users/me serializer (#3666)
- Delete micromasters resources and remove ETLSource constant (#3670)
- Skip embedding tasks and Qdrant writes for unchanged content files (#3646)
- Fix embeddings healthcheck missing-summaries filter in _missing_summaries (#3686)
- Add acks_late to ETL tasks killed by worker autoscaling scale-downs (#3678)
- fix: Flaky JS test: ProgramAsCoursePage 'Enroll CTA posts program enrollment' times out on Loading button (#3672)
- Switch cache config to use REDIS_URL as intended (#3648)

Version 0.75.5 (Released July 27, 2026)
--------------

- fix: add check for stay updated button on product pages and fix the buttons alignment  (#3658)
- fix: News pages should show publication date not creation date and hover state for featured podcasts (#3651)
- Remove micromasters ETL (#3663)
- Add one-click unsubscribe to emails (#3637)

Version 0.75.4 (Released July 23, 2026)
--------------

- fix: News, Articles, Django admin pages don't load on production (#3657)

Version 0.75.3 (Released July 23, 2026)
--------------

- facets from url (#3655)
- Only re-embed a run's content files when it is actually republished (#3662)
- multiple enrollment display updates (#3650)

Version 0.75.2 (Released July 22, 2026)
--------------

- Add unsubscribe API (#3636)

Version 0.75.1 (Released July 22, 2026)
--------------

- display programs without display_mode set on the program dashboard (#3656)
- Sanitize LLM-generated summaries/flashcards before saving ContentFile (#3629)
- feat: improve CSV export UX auto-dismiss success alert (#3652)
- index content files for programs (#3621)
- fix: block meta-externalads/1.1 crawler in robots.txt (#3653)
- fix: emit OpenTelemetry HTTP server spans under ASGI (#3641)
- refactor: Extract a PodcastPageShell for shared player/breadcrumb wiring  and Extract a shared audio engine from the two podcast players (#3628)

Version 0.75.0 (Released July 21, 2026)
--------------

- fix: raise SCAN COUNT in clear_views_cache to cut Redis scan time + clear cache less often during website_content requests (#3634)
- fix: preserve links in podcast episode descriptions (#3612)
- Expire orphaned Celery event queues in Redis (#3644)
- Preserve run.checksum when unpublishing runs during ETL prune (#3643)
- Capitalize foreign language name clean (#3633)
- feat: add content feedback model and submission endpoint (#3593)
- Bound Celery result retention to reduce mitlearn Redis memory pressure (#3625)
- fix: Align B2B admin dashboard copy across seat assignment, confirm modal, and row actions (#3630)
- dashboard card mobile design improvements (#3626)
- show textbooks (#3618)
- fix: ensure earlier env vars loading to avoid blank error page (#3614)
- Don't send non-transactional emails when opted out (#3615)

Version 0.74.3 (Released July 20, 2026)
--------------

- improve vector search endpoint performance  (#3610)
- fix: Centralize podcast duration/audio/parent logic through helpers, remove moment from pages and Consolidate duplicated podcast styled components (#3616)
- Pin asyncapi to a non-compromised version. (#3613)
- chore: Include sourcemaps for the nextjs server in our docker image (#3620)

Version 0.74.2 (Released July 16, 2026)
--------------

- Add learning material content to embeddings context (#3607)
- Sort dateless runs without crashing embeddings (#3605)
- Filter out certain edx_module_ids from queries, log others if missing (#3609)
- fix: Reconcile inconsistent parent podcast title resolution used by the podcast audio player (#3601)
- Update dependency ruff to v0.15.16 (#3498)
- [pre-commit.ci] pre-commit autoupdate (#3444)
- add a "tie breaker" if all enrollments have no certificate or grade (#3599)

Version 0.74.1 (Released July 14, 2026)
--------------

- fix: link styling in CMS rich text and News/Article content (#3591)
- Cache course blocklist in Redis to avoid GitHub rate limits (#3594)
- fix: let keyboard users skip resource carousels via a reusable skip link (#3577)
- Program Infobox Updates (#3589)

Version 0.74.0 (Released July 13, 2026)
--------------

- feat: Podcasts Listing Page (#3576)
- Route content archive ingestion tasks to the edx_content queue (#3602)
- Retry generate_embeddings on gRPC UNAVAILABLE with minutes-scale backoff (#3595)
- Scrape child courses before programs and fix missing child course sections (#3580)
- Ensure remove_qdrant_records includes platform code when deleting points from qdrant   (#3582)
- Ignore POM micromasters programs (#3597)
- bump smoot-design (#3600)
- fix: Disable failing test until new release workflow takes over
- Sync pyproject.toml version with settings.py VERSION (0.73.4) (#3604)
- Configure bump-my-version for Concourse release pipeline (#3220)

Version 0.73.6 (Released July 13, 2026)
--------------

- desktop dashboard design updates (#3578)
- chore: Remove temporary seat-cap gate on B2B Manage button (#3587)
- Fix: header stat counts not updating after bulk-assign or revoke on Contract Admin page #3581
- Mitxonline ETL: switch to consuming internal courses endpoint (#3543)

Version 0.73.4 (Released July 08, 2026)
--------------

- Fix embedding summarizer task when overwrite=True (#3585)
- Pin chromium to 149.0.7827.196 to avoid broken 150 headless build (#3584)
- Fix embeddings task oom thrashing (#3561)

Version 0.73.2 (Released July 08, 2026)
--------------

- fix: handle no-max-learners contracts in B2B seat assignment UI (#3564)
- feat: local-dev Docker targets and granian kill timeout (#3579)
- fix: changing the positions of share feature on videos and podcasts episode (#3540)
- Bound program marketing-page embedding input to avoid token overflow (#3562)
- fix(vector-search): relax qdrant-client pin to allow 1.18.x patches (#3546)
- feat: Add "Send Test Email to Me" to the seat assignment confirmation modal (#3558)
- Upgrade django-health-check from pinned git commit to PyPI 3.24.0 (#3556)

Version 0.73.1 (Released July 07, 2026)
--------------

- multiple enrollment display (#3534)
- add upgraded banner (#3550)
- Add posthog enrollment_cta_clicked event with enrollment-specific data (#3542)
- Updated InfoBox for Course Product Pages (#3523)
- hacksnack postinstall (#3555)
- Make the Profile.email_optin field writable (#3552)
- hacksnack game (#3489)

Version 0.72.3 (Released July 01, 2026)
--------------

- feat: server-side pagination and search for contract codes (#3530)
- Log missing/invalid edx_module_id in content-file API requests (#3539)
- Add course enrollment gtm (#3524)

Version 0.72.2 (Released July 01, 2026)
--------------

- update elipses css (#3533)
- fix(search): pass pool_maxsize instead of connections_per_node to opensearch-py (#3544)
- chore: remove video-shorts feature flag (#3537)
- chore: Remove podcast-detail-page feature flag (#3541)
- chore: remove video-playlist-page feature flag (#3538)
- make uai heading navigable (#3532)
- Hybrid Search: Fix "resource type" filter (#3528)
- feat: Implement timestamp-aware share/embed links for video player (#3513)
- Fix flaky test (#3536)

Version 0.72.1 (Released June 30, 2026)
--------------

- Always show CMS "Certificate Title" on program certificates (page, PDF, metadata; no flag) (#3517)
- feat: add share dialog for video series page and podcast episode resource card (#3492)
- Canvas-AI: resolve orphaned files (#3525)
- feat: adopt mitodl/ol-python-base:3.12 and add BuildKit cache mounts (#3447)
- adding wait=False to relevant calls (#3529)
- feat(vector_search): embeddings deadline resilience (retry + finalize tail) (#3526)
- feat: show duplicate emails and stats summary in B2B seat assignment modal (#3509)
- add card type and end date (#3504)
- Retry embeddings tasks on Qdrant gRPC DEADLINE_EXCEEDED (#3520)
- chore: Remove product page feature flag (#3501)
- Ingest contentfile archives for all runs (two-tier indexing) (#3503)
- Program certificate title from CMS "Certificate Title" (behind flag) (#3512)
- remove semantic chunker and dependance on langchain-experimental (#3514)

Version 0.71.12 (Released June 23, 2026)
---------------

- Improvements and fixes for issues in the vector search app (#3505)

Version 0.71.11 (Released June 22, 2026)
---------------

- fix(dashboard): enroll in the displayed variant run, not getBestRun's… (#3508)
- remove langchain-openai (#3502)
- Readable URLs for videos, podasts, and their lists (#3467)
- feat: wire up B2B seat management write actions (#3493)
- feat: embed posdcast and podcast episode inside the editor (#3491)
- feat: Add Share/Embed dialog for Video Detail Page which should have … (#3465)
- Update dependency langchain,  langchain-experimental (#3496)
- Update dependency pyarrow to v24 (#3499)
- Update dependency litellm to v1.84.0 [SECURITY] (#3494)
- Update dependency cryptography to v48 [SECURITY] (#3495)
- Update dependency langchain to v0.3.30 [SECURITY] (#3338)
- feat: implement podcast embed page (#3480)
- update button CTA for course page (#3476)

Version 0.71.9 (Released June 17, 2026)
--------------

- switch to celery.chain for certain vector_search tasks (#3484)
- Fix bug in vector resource metadata updates (#3482)
- add arithmix behind a feature flag (#3405)
- dashboard refactor phase 7d (#3473)
- feat: redemption_status migration + Assign Seats CSV flow (#3442)
- fix issues with multiple summarizer config instances (#3479)

Version 0.71.7 (Released June 17, 2026)
--------------

- fix ocw routing for playlist parent (#3481)
- adding fix for remove run embeddings task and tests (#3477)
- fix: suppress 'Add some text' placeholder inside the list and task items in tiptap editor (#3474)

Version 0.71.6 (Released June 16, 2026)
--------------

- show ocw course for video playlists (#3462)
- fix: Add Article model to Django Admin (#3471)
- fix vector resource serialization (#3468)
- feat: implement PostHog tracking for video shorts interactions (#3456)
- Add course enrollment gtm (#3461)
- feat: add title to learning resource summary endpoint (#3472)
- dashboard refactor phase 7c (#3469)
- Route /ai/* through the APISIX gateway to local learn-ai (#3451)
- Fix sitemap pagination (#3470)
- chore: bump @mitodl/mitxonline-api-axios to 2026.6.10 (#3464)
- dashboard refactor phase 7b (#3463)

Version 0.71.5 (Released June 15, 2026)
--------------

- fix ordering of course runs when none of them are enrollable (#3454)
- fix: fix the caption controls breaking on video player (#3457)
- feat: display financial aid status and discounted pricing on program pages (#3431)
- ci: run next typegen before typecheck; drop redundant CI build step (#3459)
- dashboard refactor phase 7a (#3443)
- clear out env vars before running jest tests (#3455)
- vector search program boost (#3453)
- Channels API: improver performance, remove CRUD (#3388)
- fix: create program enrollment on B2B course enrollment (#3439)

Version 0.71.4 (Released June 11, 2026)
--------------

- Exclude MicroMasters FIN programs from ETL ingestion (#3458)
- feat: add surrogate-key in the header for Fastly (#3393)
- fix: pick cover image of video if no image is inserted in article content (#3433)

Version 0.71.3 (Released June 10, 2026)
--------------

- Fix error pages after swap to runtime env vars (#3448)
- add scm as synonym to search (#3449)
- remove duplicate resource task (#3436)
- fix: add link to the creation page of article and news (#3430)
- Remove video shorts app (Phase 2) (#3385)

Version 0.71.1 (Released June 08, 2026)
--------------

- move video/{id}/embed -> video/embed/{id} (#3437)

Version 0.71.0 (Released June 08, 2026)
--------------

- fix podcasts type (#3432)
- make selected vs selected+focus-visible different (#3427)

Version 0.70.14 (Released June 08, 2026)
---------------

- boost programs index in search results (#3428)

Version 0.70.13 (Released June 08, 2026)
---------------

- feat: Added Ask TIM to product pages (#3406)
- feat: type-aware certificate descriptor badges on Learn certificate pages (#3398)

Version 0.70.12 (Released June 04, 2026)
---------------

- fix: remove event section if no event data available (#3419)

Version 0.70.11 (Released June 04, 2026)
---------------

- Sort variants + Variant Picker UI Updates (#3424)

Version 0.70.10 (Released June 04, 2026)
---------------

- feat(ContractAdminPage): add AssignSeatsSection and row action menu (phase 2 shell) (#3402)
- hide program descriptions when variant is selected (#3417)
- set default variant label (#3415)
- add s-maxage=0, fastly ignores no-store (#3422)

Version 0.70.9 (Released June 04, 2026)
--------------

- adding fix for topic page search (#3416)
- add edx_module_id back into the vector content file serializer (#3418)
- Fix for empty "Other videos in this Series" section (#3404)
- Remove video_shorts app (Phase 1) (#3384)
- feat: article listing page design implementation (#3397)
- make healthcheck route nocache (#3413)
- Ignore both SCM and DEDP micromasters programs (#3411)
- add hybrid search to topic channel pages (#3401)

Version 0.70.5 (Released June 03, 2026)
--------------

- hide courseware cards in b2b contracts when variant selected if no variant run (#3408)

Version 0.70.4 (Released June 03, 2026)
--------------

- Force pytest to render color text on GH actions (#3403)
- hybrid search sorting and dense-only cutoff score fix (#3386)
- feat(nextjs): standalone output, deterministic builds, and scoped Fastly purge (#3364)
- fix: improve keyboard and screenreader accessibility for Video Shorts (#3387)
- chore: update nextjs to 16.2.7 (#3399)

Version 0.70.2 (Released June 03, 2026)
--------------

- fix: render issue date on certificate pages (#3390)
- [pre-commit.ci] pre-commit autoupdate (#3396)
- Clarify MIT's trademark relationship with Axim Collaborative (#3175)
- Cut down on repeated APISIX user DB changes and logins (#3378)
- podcast etl cleanup (#3381)

Version 0.70.1 (Released June 02, 2026)
--------------

- fix a bug with filtering out variant runs when the default is selected (#3394)
- API Configuration, better support via runtime env vars (#3380)
- feat: B2B contract admin dashboard with stats cards and seat assignment table (#3369)
- contract variants UI (#3379)
- feat: providing support for learn url embed (#3366)

Version 0.69.0 (Released June 01, 2026)
--------------

- upgrade qdrant client (#3389)
- feat: Handle nullable page field from MITx Online client update (#3349)
- refactor test mock: use axios adapter instead of hand-rolled wrapper (#3383)

Version 0.68.8 (Released May 28, 2026)
--------------

- feat: migrate video shorts to learning resources API (#3361)
- chore: Remove embedly (#3377)
- remove authentication requirement from hybrid search  (#3371)

Version 0.68.7 (Released May 28, 2026)
--------------

- Send rejected event so Leek picks it up (#3374)
- Update styled enrolled button not to show arrow (#3372)
- Add authentication to load tests (#3246)
- refactor: make internal editor code more generic (#3344)
- Update dependency pyarrow to v23 [SECURITY] (#3358)
- Task rate limits (#3363)
- [pre-commit.ci] pre-commit autoupdate (#3370)
- Product page: list prices and actual prices (#3346)
- [pre-commit.ci] pre-commit autoupdate (#3352)

Version 0.68.5 (Released May 26, 2026)
--------------

- dashboard refactor phase 5 - extract b2b contract dashboard hooks (#3355)
- Fix ordering for mitxonline programs (#3360)
- fix run matching (#3365)
- feat: add PostHog tracking for onboarding CTA interactions (#3362)
- Dashboard Refactor, useProgramDashboardData (#3356)
- Fix eslint config to ignore node_modules (#3359)
- refactor: make our internally-authored content editing more generic ( First Part) (#3332)

Version 0.68.3 (Released May 19, 2026)
--------------

- fix: link the podcast episode to its detail page and fix the video count on collection page (#3345)

Version 0.68.2 (Released May 19, 2026)
--------------

- feat: add video embed page and route group restructure (#3327)
- dashboard refactor: useHomeDashboardData (#3342)
- fix: add heading tags to B2B org section (#3347)
- fix: certificate page being indexed in google search (#3348)
- Granian reload for local dev (#3351)

Version 0.68.1 (Released May 19, 2026)
--------------

- split EnrollmentDisplay into HomeEnrollmentsDisplay + ProgramEnrollMentDisplay… (#3341)
- Remove enrollment-dashboard feature flag (#3343)
- feat: Added Program Record Link to Learn Dashboard Program Card . (#3336)
- Update dependency drf-spectacular to >=0.29,<0.30 (#2734)

Version 0.68.0 (Released May 13, 2026)
--------------

- fix open textbooks (#3337)
- youtube etl should not unpublish ovs (#3334)
- dashboard refactor stage 2 (#3330)
- Adds a feature flag to link ocw course urls to corresponding learn urls (/courses/o/*) (#3263)
- Min score for vector learning resources endpoint (#3285)
- Update dependency granian to v2.7.4 [SECURITY] (#3309)
- Update dependency litellm to v1.83.10 [SECURITY] (#3331)
- Update dependency urllib3 to v2.7.0 [SECURITY] (#3329)

Version 0.67.2 (Released May 12, 2026)
--------------

- feat: display MicroMasters® label on MITxOnline program product pages (#3318)
- fix: add sitemap for video and podcast page (#3323)
- Show (and count) only published items in userlists/paths (#3321)

Version 0.67.1 (Released May 11, 2026)
--------------

- fix: 404 on product pages when live=false (#3295)
- feat: added welcome to learner email once he login for the first time (#3324)
- dashboard refactor phase 1 (#3320)

Version 0.67.0 (Released May 11, 2026)
--------------

- fix: add iframe for youtube videos playing (#3311)
- fix flaky test (#3319)
- video ui tweaks (#3322)
- fix: change the video detail page route & load more videos feature on video collection page (#3316)
- feat: added module section on course product page (#3242)
- translations UI design revisions (#3314)
- refactor ocw video etl (#3308)
- fix: update metadata for video pages (#3310)
- Both ETL and webhook should populate OVS resource_category when applicable. (#3313)
- feat: Welcome to learn email on new account setup (#3189)

Version 0.66.10 (Released May 07, 2026)
---------------

- fix: add fallback image for API-provided URLs that return 404 (#3277)
- OVS videos webhook endpoint (#3275)
- Add to profile button linkedin share button for certificates and verifiable credentials (#3278)

Version 0.66.9 (Released May 06, 2026)
--------------

- fix: change play icon for video collection detail page (#3306)

Version 0.66.8 (Released May 06, 2026)
--------------

- fix the breadcrum on video collection page (#3304)

Version 0.66.7 (Released May 06, 2026)
--------------

- fix: add video captions on the video detail page (#3284)

Version 0.66.6 (Released May 06, 2026)
--------------

- fix: improve the hover state of video and adjust the border of breadcrum (#3301)
- fix: remove the top border when there is only single item and removed the current episode from the more episode list (#3299)
- adds a "Receipt" menu item  (#3260)
- feat: add podcast episode page and few fixes in podcast page (#3283)
- use Intl to get native language names (#3297)

Version 0.66.3 (Released May 05, 2026)
--------------

- fix: remove h5 font weight override (#3272)

Version 0.66.2 (Released May 05, 2026)
--------------

- fix b2b dashboard empty language code (#3293)
- prefer existing B2B enrollment over next_run_id when picking same-language run (#3291)
- filter server-side, remove video count (#3287)
- fix fallback when no language is selected (#3286)
- set s-maxage via NEXT_CACHE_S_MAXAGE_SECONDS (#3280)
- fix: assert run.title in DashboardCard heading test (#3282)
- fix: adjust duration position and remove institution label from the video series page and change the title of video and playlist on drawer (#3270)
- qdrant: Automatically compute optimizer settings (#3273)

Version 0.65.6 (Released May 04, 2026)
--------------

- fix fallback when no language is selected (#3286)

Version 0.65.5 (Released May 04, 2026)
--------------

- use courseware_url from language_options, filter them by is_enrollable (#3276)
- fix: add heading tags to My Learning course titles for screen readers (#3253)
- dashboard translations UI (#3269)

Version 0.65.3 (Released May 01, 2026)
--------------

- show resource_category in channel pages (#3264)
- use youtube etl for playlists and ocw for videos (#3257)
- Vector search pagination fix for empty hybrid searches (#3251)

Version 0.65.2 (Released April 30, 2026)
--------------

- feat: implement the video series page design (#3258)
- fix: improvements in podcast player and removal of video player from drawer  (#3241)
- Add support for dynamically displaying the How You'll Learn cards (#3198)
- MITxOnline program published status should consider include_in_learn_catalog (#3250)
- do not promote ocw page contentfiles to resources (#3261)
- dashboard b2c series certificate display (#3256)
- flaky test test_learning_resources_serializer (#3252)
- [pre-commit.ci] pre-commit autoupdate (#2973)
- Update dependency sharp to v0.34.5 (#2707)

Version 0.65.0 (Released April 28, 2026)
--------------

- Update dependency lxml to v6.1.0 [SECURITY] (#3232)
- Update dependency litellm to v1.83.7 [SECURITY] (#3248)
- Add externalLinkProps utility; open external CTA links in new tab only (#3254)
- Add simple nextjs request logger plus fix OTEL resource attributes (#3247)

Version 0.64.5 (Released April 28, 2026)
--------------

- fix: remove the breadcrum sepator style (#3249)
- feat: implement the video series page design (#3235)
- cache "query embeddings" via litellm (#3240)
- bump sentry (#3243)

Version 0.64.4 (Released April 27, 2026)
--------------

- fix: Hide .00 on whole-dollar MITxOnline prices (#3239)
- feat: Adds Google Tag Manager (GTM) support (#3236)
- Fix program dashboard "completed x of y" counts (#3217)
- submit course / program as product_of_interest if the field is on the form (#3231)
- vector learning resources sortby/sorting support (#3228)

Version 0.64.2 (Released April 23, 2026)
--------------

- Add configurable cookie tombstone middleware (#3234)

Version 0.64.1 (Released April 22, 2026)
--------------

- feat: track Stay Updated button click with PostHog cta_clicked event (#3225)
- feat: implementing the podcast detail page (#3184)
- remove default slide transition from dialogs (#3229)
- Revert "Update dependency opensearch-py to v3 (#2764)" (#3230)
- Update nginx Docker tag to v1.29.7 (#2986)
- Update dependency onnxruntime to v1.24.4 (#2742)
- Update dependency opensearch-py to v3 (#2764)

Version 0.64.0 (Released April 21, 2026)
--------------

- fix: change links of video and playlist on search page (#3223)
- feat: TOS Copy Changes (#3222)
- Add k6 performance tests (#3193)
- Add management command for adding / updating HubSpot contact properties (#3216)
- use new data.json (#3202)
- Remove n+1 queries from learning_resources app (#3200)
- feat: implement PostHog event tracking for user interactions (#3218)
- Update dependency pytest to v9 [SECURITY] (#3215)
- Facet counts and aggregations for Vector search (#3210)
- Program Unenrollment (#3203)
- Update dependency Django to v4.2.30 [SECURITY] (#3212)
- Update dependency cryptography to v46.0.7 [SECURITY] (#3211)
- Update dependency requests to v2.33.0 [SECURITY] (#3214)
- Filtering for similarity endpoints (#3204)
- fix: minor improvements on video collection pages (#3205)
- Update dependency litellm to v1.83.0 [SECURITY] (#3213)

Version 0.63.5 (Released April 16, 2026)
--------------

- Revert "Facet counts and aggregations for Vector search (#3188)" (#3208)
- hide stay updated button on free products (#3201)
- Deindex unpublished test_mode resources, not contentfiles (#3192)
- feat: enable course access to staff user before the start date (#3182)

Version 0.63.3 (Released April 15, 2026)
--------------

- Facet counts and aggregations for Vector search (#3188)

Version 0.63.2 (Released April 14, 2026)
--------------

- Search response time indicator for admin users (#3186)
- stay updated dialog revisions (#3194)

Version 0.63.1 (Released April 14, 2026)
--------------

- feat: add video detail page design implementation (#3195)
- Avoid inadvertent contentfile deletion (#3174)
- Display alert after user enrolls in a course/program (#3185)
- allow no model for gensim_encoder (#3190)
- feat: video playlist page design implementation (#3135)
- Switch to lightweight static embeddings model for local development (#3178)
- clean up hardcoded labels (#3176)
- clean youtube descriptions (#3183)
- Add user verification step to all data mgmt commands if --delete option is specified (#3171)
- feat: use the same language as to transcript (#3177)
- fix(deps): update dependency django to v4.2.29 [security] (#3016)

Version 0.62.4 (Released April 09, 2026)
--------------

- add margin (#3180)
- Stay Informed Modal (#3170)

Version 0.62.2 (Released April 08, 2026)
--------------

- Async vector/qdrant search (#3167)
- 10735 add hubspot tracking code to the learn front end (#3152)
- Video short webhook deletion requests (#3159)
- Fix AskTim label for programs (#3134)

Version 0.62.1 (Released April 07, 2026)
--------------

- removing unused payload fields (#3154)
- Set CSRF cookie on GET /api/v0/users/me/ (#3162)
- HubSpot API form context (#3165)
- Update DRF pagination to only use limited fields (#3106)

Version 0.62.0 (Released April 06, 2026)
--------------

- Add index to ContentFile.edx_module_id (#3160)
- uai banner (#3161)
- fix: added seo sitemap for product pages (#3151)
- fix: render issue date and remove the others like start and end date (#3150)
- Skip PostHog capture when API key is not configured (#3158)
- fix: migrate client Sentry init to instrumentation-client.ts (#3147)
- Fix template variable syntax in TermsPage (#3149)
- chore: add drf-lint pre-commit hook with baseline (#3146)

Version 0.61.1 (Released April 02, 2026)
--------------

- Fix scrape results for mitxonline (#3143)

Version 0.61.0 (Released April 02, 2026)
--------------

- revert (#3155)
- Rename footer "Contact Us" link to "Help" (#3148)
- product page design updates (#3145)
- copy edits for how-youll-learn (#3138)
- hubspot api (#3096)
- resource type in carusel (#3140)
- promoted resources (#3144)
- feat: add OpenTelemetry tracing to Next.js server runtime (#3136)
- Add LearningResource.view_count (#3139)
- improve retry logging (#3137)
- Learning Resource Hybrid Search (#3130)
- fix dim() (embedding dimensions) method for qdrant cloud dense encoders (#3079)

Version 0.60.2 (Released April 01, 2026)
--------------

- bypass dashboard enrollment dialog when there is only one run (#3133)
- tos copy update (#3141)
- update uai announcement copy (#3132)

Version 0.60.1 (Released March 31, 2026)
--------------

- More vector data for programs, programs-as-courses (#3115)

Version 0.60.0 (Released March 30, 2026)
--------------

- Route drawer CTAs for MITxOnline programs-as-courses to correct product pages (#3063)
- fix: improve program page handling of elective sections with 0 requir… (#3126)
- do not distort howyoulllearn icon images (#3127)
- fix flaky test (#3128)
- feat: update tos,pp,honor code (#3120)

Version 0.59.12 (Released March 30, 2026)
---------------

- fix: spacing issue for mobile (#3124)
- Hide video transcript from api results (#3078)
- feat: removed OFAC Gray Box across Learn (#3119)
- fix: implement the new UAI card (#3118)
- feat: implement bundle upsell design (#3110)
- Use certificate_available for hasCertificate on courses and programs (#3116)
- swap order of what-youll-learn and requirements (#3117)
- fix: Handle missing financial_assistance_form_url on product summary and course enrollment button  (#3109)
- fix: Handle image stretch on product page (#3108)

Version 0.59.8 (Released March 26, 2026)
--------------

- hide duplicate course run enrollments in the learner dashboard (#3104)

Version 0.59.7 (Released March 26, 2026)
--------------

- Make learning material resources searchable by course (#3105)
- CREATE_OCW_LEARNING_MATERIALS flag (#3103)

Version 0.59.6 (Released March 26, 2026)
--------------

- fix: change the mobile design for UAI card (#3107)
- fix: Handle missing course page financial_assistance_form_url (#3086)

Version 0.59.5 (Released March 25, 2026)
--------------

- Fix verified enrollment for program-as-course hierarchy (#3100)
- fix(deps): update dependency cairosvg to v2.9.0 [security] (#3052)
- hide mitxonline logo and offered by (#3097)
- Upgrade Qdrant (#3087)
- feat: add ProgramBundleUpsell to ProgramAsCoursePage (#3092)
- update the client again! (#3094)

Version 0.59.4 (Released March 25, 2026)
--------------

- fix: address design updates (#3098)
- Revert "Fix performance issue for LR view count (#3091)" (#3095)

Version 0.59.3 (Released March 24, 2026)
--------------

- Fix performance issue for LR view count (#3091)

Version 0.59.2 (Released March 24, 2026)
--------------

- fix an import (#3089)
- fix: Update Walmart SPOC certificate to display the correct program name (#3065)
- feat: add universal announcement card (#3084)
- update mitxonline client (#3088)
- fix: hide header on cart redirection to mitxonline (#3081)
- fix(frontend): update footer Contact Us link to support portal (#3083)

Version 0.59.1 (Released March 24, 2026)
--------------

- "program as course" display on learner dashboard (#3073)
- Ingest mitxonline child courses and programs from "req_tree" attribute (#3070)
- OVS Video resources (#3042)
- ocw learning materials task (#3061)
- update openapi spec (#3074)
- feat: migrate to mitol-django-observability plugin (#3001)

Version 0.58.4 (Released March 23, 2026)
--------------

- feat: display child programs in program requirement sections (#3064)
- update api client (#3071)
- Swap out the API used for enrollments for program-related enrollments (#3066)

Version 0.58.3 (Released March 19, 2026)
--------------

- AskTim canvas ai contentfile ingestion issue (#3059)
- use v3 enrollments endpoint on the dashboard (#3049)

Version 0.58.1 (Released March 18, 2026)
--------------

- New Product Page route for "MITxOnline Program displayed as Course" (#3051)
- remove articles index (#3055)
- fix: preserve requirement tree ordering for program courses (#3053)

Version 0.58.0 (Released March 16, 2026)
--------------

- Modify mitxonline ETL to ingest designated programs as courses (#3013)

Version 0.57.4 (Released March 16, 2026)
--------------

- articles are documnets (#3040)
- fix ocw youtube video search (#3050)

Version 0.57.3 (Released March 16, 2026)
--------------

- Fix AI ratings csrf issue (#3047)
- fix: remove media max-width (#3045)
- fix: change articles mobile design (#3037)
- Fix webhook parameters (#3041)
- chore: update mitxonline api with null default image changes (#3044)
- Fix child assignment for mitxonline programs w/out courses (#3039)
- fix: change the banner design (#3032)
- Advertise parent programs on course product pages (#3029)
- Make sure x-csrf headers are sent for AI response feedback requests (#3035)
- handle null values coming back on feature_img_src from mitxonline (#3015)
- Increase page size to 30 for contract programs (#3036)

Version 0.57.0 (Released March 10, 2026)
--------------

- Make sure enrollment_modes are always removed from mitxonline run dicts (#3033)
- fix: change mit log link to home and termsof services (#3021)

Version 0.56.10 (Released March 10, 2026)
---------------

- Avoid unnecessary task calls for contentfiles if none exist (#3017)
- add ocw learning materials to search (#3018)

Version 0.56.9 (Released March 09, 2026)
--------------

- Complex filters for Vector endpoint (title and url fields) (#3012)
- Conditional audit/cert availability for mitxonline resources (#3007)
- update mitxonline client (#3020)
- Set the posthog UI host (#3011)
- fix: remove feature flag on detail and listing page (#3003)

Version 0.56.6 (Released March 05, 2026)
--------------

- remove temporary code setting resource_category to resource_type_group (#2981)

Version 0.56.5 (Released March 04, 2026)
--------------

- feat: video thumbnail for product page sidebar (#2992)
- remove dependency on Wagtail page_url from MITx Online (#3008)
- Product pages, Purchasable Programs + enrollment_modes (#2995)

Version 0.56.4 (Released March 04, 2026)
--------------

- Learning resource views ETL fix (#2993)
- fix: make direct call to cdn purge (#2983)
- backend for standardizing learning material resources - articles, videos, documents (#2965)

Version 0.56.1 (Released March 02, 2026)
--------------

- explicitly set is_self_paced to false on tests that need it (#2998)
- whitelist characters that don't need to be urlencoded (#2994)
- fix: handle only having expired enrollments / program enrollments (#2988)

Version 0.55.8 (Released February 27, 2026)
--------------

- hardcode allowing to embed videos from ovs (#2987)

Version 0.55.7 (Released February 26, 2026)
--------------

- fix: Add back langchain-litellm dependency
- chore: migrate from poetry/pip to uv for dependency management (#2975)
- Fix contextwindow exceeded error when summarizing large transcripts (#2960)

Version 0.55.6 (Released February 26, 2026)
--------------

- Make micromasters a searchable term (#2967)
- Support multiple elective sections on program page (#2972)

Version 0.55.5 (Released February 25, 2026)
--------------

- program dashboard course enrollment (#2961)

Version 0.55.4 (Released February 24, 2026)
--------------

- fix: fix the learning resource card space issue (#2979)

Version 0.55.3 (Released February 24, 2026)
--------------

- fix: change the new article route (#2977)
- fix: remove the articles route and its relevant code (#2974)

Version 0.55.1 (Released February 24, 2026)
--------------

- fix-duplicate-property-error (#2970)
- fix: improvements article listing page and home page (#2963)
- Product Page Instructor Section (#2964)
- fix(deps): update dependency litellm to v1.81.13 (#2741)
- fix(deps): update dependency openai to v2 (#2732)
- fix(deps): update dependency llama-index-llms-openai to ^0.6.0 (#2737)
- [pre-commit.ci] pre-commit autoupdate (#2895)
- fix(deps): update dependency llama-index to ^0.14.0 (#2736)
- Product page style updates (#2962)
- add CLAUDE.md pointing to AGENTS.md (#2966)
- fix(deps): update dependency cryptography to v46 [security] (#2946)
- fix(deps): update dependency django-imagekit to v6 (#2762)
- fix(deps): update dependency cffi to v2 (#2759)
- fix: improvements in editor exprience (#2954)
- Replace uwsgi with granian, remove heroku-specific files (#2956)

Version 0.54.1 (Released February 19, 2026)
--------------

- horizontal list cards for program page (#2950)
- Fix a flaky test (#2958)

Version 0.54.0 (Released February 17, 2026)
--------------

- Updates the backpopulate_video_shorts command to be compatible with the latest serializer changes (#2955)
- Factor in "include_in_learn_catalog" value for determining published status of mitxonline courses (#2953)
- Remove user_lists, learning_path_parents entirely from serializers (#2922)
- Populate title and url for openedx contentfiles (#2941)
- Updates the video shorts section to use latest API (#2715)
- Beef up playwright tests a bit (#2939)
- Certificate page 404s (#2940)

Version 0.53.9 (Released February 11, 2026)
--------------

- add route for editing article drafts (#2948)
- fix: change byline author name behaviour  (#2936)
- If a run for a contentfile webhook doesn't exist, run relevant ETL pipeline to create it (#2938)
- chore: Created an AGENTS.md file to help give context to agentic tools (#2944)
- adjust dashboard card links (#2935)
- Allow iframes in ContractPage welcome message (and elsewhere) (#2943)
- fix: Replace destructuring for build time substitution (#2945)
- Switch to v3 for program enrollments (#2931)
- update smoot-design for new alerts (#2933)

Version 0.53.7 (Released February 11, 2026)
--------------

- Add option to serve S3 media from a custom domain (#2928)
- Article Share Button and Social Media Preview (#2926)
- Catch inactive rpc error (#2929)
- Add playwright for tests (#2904)
- Return 404 status for missing resources (#2921)
- Product Page Improvements (course in programs, display multiple dates) (#2930)
- fix(deps): update dependency django to v4.2.28 [security] (#2917)
- fix: show placeholder for media and course control click (#2914)
- fix(deps): update dependency react-slick to ^0.31.0 (#2743)
- chore(deps): update node.js to v24 (#2755)
- chore(deps): update yarn to v4.12.0 (#2740)
- fix an easily broken test (#2927)

Version 0.53.4 (Released February 05, 2026)
--------------

- fix: disable DashboardCard CTA if course passed in has no enrollable runs (#2924)
- remove learning_resource call fro program page (#2919)
- Remove some dependencies, clean up others (#2920)
- Some api/opensearch optimizations (#2899)
- Upgrade to Next.js 16 (#2910)

Version 0.53.3 (Released February 04, 2026)
--------------

- fix: make course run selection more stringent (#2913)
- Remove youtube transcript scheduled task (#2916)
- implement dashboard certificate upgrade (#2905)
- Shanbady/flashcard prompt refinement (#2907)
- add learning material resources (#2901)
- Editor Schema Validation (#2900)
- fix: purge CDN cache when article is published (#2896)
- fix: improvements in editor exprience (#2892)

Version 0.53.1 (Released February 02, 2026)
--------------

- Fix canvas ingestion exception (#2897)
- use mitxonline requirements directly on program product page (#2902)
- Editor cursor selection for custom elements (#2891)
- feat: add dialog and button for learning resource input (#2870)

Version 0.53.0 (Released January 28, 2026)
--------------

- Make summarizer/flashcard filters consistent (#2893)
- update the domain (#2890)
- Log warning instear of raise value for runless webhooks (#2894)
- chore(deps): update dependency ruff to v0.14.14 (#2889)
- chore(deps): update actions/setup-node digest to 6044e13 (#2886)
- chore(deps): update actions/setup-python digest to a309ff8 (#2887)
- chore(deps): update codecov/codecov-action action to v5.5.2 (#2888)
- Fix large payload updates in qdrant (#2879)
- Revert "No more contentfile scheduled tasks (#2872)" (#2885)
- Add django system checks to CI (#2881)
- fix: sanitize the articles text which comes from medium source (#2880)
- Margin on opener bar (#2863)
- Default QDRANT_DENSE_MODEL to None (#2884)
- No more contentfile scheduled tasks (#2872)
- chore(deps): update dependency ruff to v0.14.13 (#2723)
- [pre-commit.ci] pre-commit autoupdate (#2727)
- fix(deps): update dependency dj-database-url to v3 (#2761)
- fix(deps): update dependency pypdfium2 to v5 (#2766)
- MITx Online courses with enrollment_end/end_date in the past should not offer certifications (#2876)
- Kick off contentfile ingestion for new best runs (#2883)
- chore(deps): update dependency type-fest to v5 (#2754)
- chore(deps): update peter-evans/create-or-update-comment action to v5 (#2756)
- chore(deps): update peter-evans/find-comment action to v4 (#2757)
- Increase cache stale time to match CDN TTL setting (#2874)

Version 0.52.1 (Released January 27, 2026)
--------------

- remove intermediate dashboard classes and use mitxonline api classes directly (#2868)
- fix(deps): update dependency tiktoken to ^0.12.0 (#2744)
- feat: add frontend for listing page (#2846)
- chore(deps): update dependency urllib3 to v2.6.3 [security] (#2788)
- fix(deps): update dependency django to v4.2.27 [security] (#2787)
- Show buttons only for certificate owner (#2877)
- Product Page Financial Aid Display (#2861)
- wrap the credential narrative in react-markdown (#2878)
- add a constant to store the digital credentials faq link and add the link to the dialog (#2873)
- Cursor visibility and selection feedback on custom elements (#2869)
- Article editor tests (#2850)

Version 0.52.0 (Released January 22, 2026)
--------------

- Resolve flashcard generation json decode error (#2867)
- Refactor bulk contentfile ingestion (#2859)
- Frontend Testing Instructions for LLMs (#2864)

Version 0.51.2 (Released January 20, 2026)
--------------

- fix: incorporating the feedback on editor (#2851)
- chore(deps): update dependency ubuntu to v24 (#2035)
- adding timeout value (#2857)
- fix program collection ordering (#2860)
- chore(deps): update actions/checkout action to v6 (#2745)
- chore(deps): update actions/setup-python digest to 83679a8 (#2739)
- chore(deps): update actions/setup-node action to v6 (#2746)
- Webhook for edx contentfile archives (#2849)
- org dashboard contract refactor (#2837)
- Remove duplicate download credential button (#2856)
- Revert "pre-filter neural query (#2828)" (#2854)
- fix server import issue (#2853)
- Prevent query devtools from erroring on image upload (#2827)
- update mitxonline-api-axios client (#2852)
- Render article editor content on the server #9760 (#2847)
- feat: add news/stories pipeline which create news from article (#2844)
- fix: change media url input behaviour (#2835)
- Refactor video_shorts (#2845)

Version 0.51.1 (Released January 13, 2026)
--------------

- Product Page Updates (#2839)
- feat: add course detail in resource card (#2834)
- memory optimizations for embedding process (#2841)
- fix: add delete button for image and media node (#2836)
- fix: editor component migration into main app (#2833)

Version 0.51.0 (Released January 08, 2026)
--------------

- Certificate page digital credential fixes (#2842)
- Download digital credential dialog (#2830)

Version 0.50.7 (Released January 06, 2026)
--------------

- pre-filter neural query (#2828)
- update opensearch (#2829)
- Canvas - Transcribe handwritten notes and pdf contentfiles  (#2812)
- fix: improvements in learning resource (#2832)
- Add the digital credential issuer image (#2831)
- fix: use semantic figure and caption tags (#2826)
- fix select label (#2822)
- fix: tooltip issue on controls (#2824)

Version 0.50.6 (Released December 18, 2025)
--------------

- fix: image issue related to it width (#2809)
- fix(deps): update dependency next to v15.5.9 [security] (#2814)
- remove default value for generate_embeddings in pluggy plugin  (#2821)
- fix: modify the style of blockquote node as per design (#2820)
- Update tiptap, configure TrailingNode (#2817)
- Article editor improvements (#2806)
- Article Editor: Fix tooltip zindex (#2813)
- generate_embeddings option when upserting resources (#2815)
- Move query embedding into opensearch (#2808)
- fix(deps): update dependency next to v15.5.8 [security] (#2802)
- course/program enrollment dialog (#2797)

Version 0.50.3 (Released December 16, 2025)
--------------

- Only display top level skeleton on org pages if program or collection data is still loading (#2810)
- feature: add slug for article feature (#2793)
- Enable Tanstack Query Devtools (#2807)
- More efficient key retrieval (#2804)
- fix dashboard card enrollment association and display (#2792)
- For published non-test_mode courses, only process contentfile archives of the best run (#2786)

Version 0.50.0 (Released December 11, 2025)
--------------

- fix hybrid search (#2799)
- hybrid search improvements (#2796)

Version 0.49.0 (Released December 09, 2025)
--------------

- Shanbady/revert pdf ocr changes (#2794)
- Article design layout and refactor (#2781)
- pass in debug mode (#2790)
- feature: add publish and save as draft functionality (#2780)
- Fix task failure in get_medium_mit_news when url is None (#2785)
- Canvas - Transcribe handwritten notes and pdf contentfiles  (#2777)

Version 0.48.2 (Released December 04, 2025)
--------------

- select best enrollment based on grades (#2782)
- Update NextJS/React to avoid React CVE (#2783)
- feaure: add more controls in tiptap editor, like divider and byline (#2774)
- order programs in the org dashboard based on the order in the contract (#2779)
- display not found on dashboard program page if not enrolled (#2778)
- feat: Add backend support for image upload in tiptap editor (#2729)

Version 0.48.1 (Released December 04, 2025)
--------------

- individual program display (#2721)
- Use best_run_id to determine start date on frontend; bring back next_run/date (#2702)
- climate topic updates (#2771)
- Isolate tiptap vendor code (#2773)
- feat: add image plugin (#2724)
- Display program requirements (#2728)
- feat: course card embedding plugin  (#2717)
- fix(deps): update dependency redis to v7 (#2767)
- chore(deps): update dependency jest-extended to v7 (#2750)
- Upgrade Smoot to ^6.19.0 (#2684)
- chore(deps): update dependency faker to v38 (#2749)
- fix(deps): update dependency drf-nested-routers to ^0.95.0 (#2733)
- update mitxonline client (#2726)
- chore(deps): update dependency pytest-cov to v7 (#2752)

Version 0.47.14 (Released December 01, 2025)
---------------

- use qdrant vectors for hybrid search (#2718)
- update posthog, add useFeatureFlagsLoaded (#2720)
- setting create_runs=False in factory init (#2719)
- feat: Add Custom Media Embed Plugin for Tiptap Editor (#2711)
- chore(deps): update yarn to v4.11.0 (#2709)
- chore(deps): update dependency ruff to v0.14.5 (#2705)
- [pre-commit.ci] pre-commit autoupdate (#2641)
- Add best_run_id to REST/search API results (#2696)
- Require a non-yanked version of configargparse (#2714)
- add task decorator back to command (#2712)
- Scale certificate name to fit within available space (#2687)

Version 0.47.13 (Released November 24, 2025)
---------------

- making sure ingestion succeeds even without xml (#2704)
- Ab/hybrid search (#2663)
- replacing underscore with dashes for bootstrap featureflags (#2703)
- add error message for enrollment code issues (#2685)
- Fix hydration error, remove prefetch helper (#2697)
- rename views cache (#2700)
- more dashboard CTA adjustments (#2701)
- Ensure re-indexing and re-embedding operations include all non-course learning resource types (#2695)
- Article editor refactor for reuse and layout updates (#2699)
- feat: incorporating the tiptap in articles CRUD operations (#2693)
- fix(deps): update dependency litellm to v1.79.3 (#2618)
- limit offered by facet to specific offerors (#2692)
- chore(deps): update dependency ruff to v0.14.4 (#2666)
- Avoid n+1 queries on video.playlists serializer field (#2662)
- chore(deps): update nginx docker tag to v1.29.3 (#2667)
- fix(deps): update dependency django to v4.2.26 [security] (#2678)

Version 0.47.12 (Released November 17, 2025)
---------------

- chore(deps): update dependency bpython to ^0.26 (#2668)
- Initial Tiptap Editor (#2691)
- fix search error with staleness and incompleteness (#2688)
- log error if a shard has a failure (#2690)
- feat: Implement the Article CRUD except listing (#2686)
- embeddings healthcheck (#2676)

Version 0.47.11 (Released November 10, 2025)
---------------

- set h5 on the welcome message (#2682)
- Avoid errors caused by None tags (#2680)
- org contract welcome message display (#2677)
- Add periodic topic collection sync task (#2673)
- Resource card headings for screen reader navigation (#2658)
- fix CTA text logic (#2675)
- Fix OpenAPI Client Generation for multivalue query params (#2669)

Version 0.47.9 (Released November 05, 2025)
--------------

- don't use next_start_date for "anytime" courses & programs (#2670)
- Shanbady/fix subscription groups (#2664)
- Server side query retry and caching with request scoped QueryClient (#2596)
- alter org page header based on new requirements (#2659)
- Get rid of debug code (#2661)
- Eliminate build-time API calls, default to dynamic rendering (#2660)

Version 0.47.8 (Released October 29, 2025)
--------------

- upgrade course-search-utils (#2656)
- Vector based topics tagging for videos (#2649)
- Update dependency ruff to v0.14.2 (#2632)
- Update Node.js to v22.21.0 (#2634)

Version 0.47.7 (Released October 28, 2025)
--------------

- remove org dashboard feature flag (#2654)
- Avoid double slashes in paths (#2652)
- use next_start_date when available in learning resource drawer (#2619)
- Fix a BannerPage background issue (#2651)
- Don't publish Professional Ed resources with blank run ids (#2637)

Version 0.47.5 (Released October 28, 2025)
--------------

- make contract card titles link to org page (#2648)
- Update search index after updating next_start_date (#2639)
- Video shorts webhook and api (#2631)

Version 0.47.4 (Released October 28, 2025)
--------------

- do not optimize in background images if optimize is off (#2644)
- upgrade sharp (#2642)
- dashboard home org cards (#2630)

Version 0.47.1 (Released October 27, 2025)
--------------

- Fixes top margin at <md breakpoint (#2636)
- Fix python unit test (#2629)
- Program Summary (#2590)
- add mitxonline networking directions (#2594)
- Fixes flaky test by fixing resource type (#2628)
- fix(deps): update django-health-check digest to 53f9bdc (#2606)
- adding more embedding related tasks to embedding queue (#2622)
- [pre-commit.ci] pre-commit autoupdate (#2613)
- Hardcoded versions for apisix, keycloak, postgres (#2626)
- Render signatory third titles (#2616)
- Logo and button link to dashboard (#2620)
- Layout fixes (#2623)
- Add zeal to pytest (#2605)
- fix program collections in org dashboards (#2625)
- Remove usage of 'next' url cookie (#2621)
- Disable all scheduled tasks with a setting (#2595)
- caching result of dense_encoder method (#2610)

Version 0.46.0 (Released October 22, 2025)
--------------

- bump course search utils (#2615)
- use v2 enrollments, hide org enrollments in my learning (#2604)
- Redirect to dashboard home after login, usually (#2600)
- left align dashboard tab titles (#2612)
- Padding to fix background position (#2603)
- adding ecosystems subtopic (#2602)
- chore(deps): update dependency ruff to v0.14.1 (#2607)
- chore(deps): update yarn to v4.10.3 (#2609)
- chore(deps): update node.js to v22.20.0 (#2608)
- fix(deps): update dependency @faker-js/faker to v10 (#2470)
- [pre-commit.ci] pre-commit autoupdate (#2315)
- Organization landing route (#2588)
- Video section text change (#2601)
- fix(deps): update dependency django to v4.2.25 [security] (#2561)
- MIT CLimate Portal ETL (#2589)
- fix(deps): update dependency django-oauth-toolkit to v3 (#1816)

Version 0.45.8 (Released October 16, 2025)
--------------

- fix for module attachments (#2598)
- remove the home item from the usermenu (#2597)
- Pre-commit ci update config (#2592)
- fix canvas problem file import (#2584)
- chore(deps): update actions/upload-pages-artifact action to v4 (#2578)
- update mitxonline-api-client (#2591)
- Change "next_run" to "best_run" and refactor how next_start_date is calculated (#2586)
- Heading elements for resource drawer (#2585)
- uniqueify instructors (#2587)

Version 0.45.7 (Released October 09, 2025)
--------------

- Do not overwrite existing canvas content (#2581)
- chore(deps): update codecov/codecov-action action to v5.5.1 (#2580)
- chore(deps): update nginx docker tag to v1.29.2 (#2579)
- chore(deps): update actions/setup-python action to v6 (#2577)
- chore(deps): update actions/setup-node action to v5 (#2576)
- chore(deps): update redis docker tag to v8.2.2 (#2566)
- Expose version of frontend (#2575)
- Sort runs by start_date (#2567)
- rename attach/[code] url to enrollmentcode/[code] (#2570)
- One-click enrollment via org dashboard card titles (#2569)
- truncate csv files in tutor problems api (#2568)
- csv problem files (#2560)
- add "just in time" dialog (#2530)
- Program Page basic layout (#2556)
- Fix qdrant payload schema type and add mechanism to keep types in sync (#2553)

Version 0.45.4 (Released October 02, 2025)
--------------

- Allow runs with multiple prices to still be considered identical (#2563)
- Only show published runs of courses in /items/ endpoint (#2562)
- Fix featured list channel sorting (#2559)
- remove old canvas problem fields (#2552)
- Canvas -  skip TutorProblemFile OCR if content is the same (#2557)
- Refactor price assignment for mitxonline (#2550)
- Update MITxOnline API Client (#2554)
- chore(deps): update nginx docker tag to v1.29.1 (#2549)
- chore(deps): update actions/checkout action to v5 (#2551)
- Certificate page design adjustments (#2547)
- Canvas - resolve visibility of orphaned files (#2548)
- Certificate social media / URL sharing (#2524)
- fix(deps): update django-health-check digest to 592f6a8 (#2527)

Version 0.45.1 (Released September 29, 2025)
--------------

- allow multiple problem files (#2512)
- Celery task tweaks (#2545)
- feat: installs granian as a replacement process manager for production / hosted envs. (#2544)
- security: disable yarn postinstall scripts (#2543)
- Separate Login and Signup URLs (again) (#2535)

Version 0.45.0 (Released September 24, 2025)
--------------

- Bump sha.js from 2.4.11 to 2.4.12 (#2537)
- Course Product Pages (#2522)

Version 0.44.2 (Released September 23, 2025)
--------------

- Revert "separate login and signup redirects (#2384)" (#2533)
- Fix scraper for sloan marketing pages (#2528)
- changing chunk size to fit under openai limits (#2531)
- Canvas: ingest syllabus if available and visible (#2525)
- separate login and signup redirects (#2384)

Version 0.44.0 (Released September 22, 2025)
--------------

- fix non-lexicographical ordering in org dashboard programs / program collections (#2523)
- canvas: citation urls for html content (#2521)
- chore(deps): update redis docker tag to v8 (#2397)
- Add browser header for podcast extraction (#2514)
- Fix flaky test (#2519)

Version 0.43.1 (Released September 18, 2025)
--------------

- Fix posthog import (#2518)
- fix mitxonline etl pagination (#2495)
- Revert "commit" - pushed to main by mistake (#2517)
- commit
- Use posthog bulk export (#2489)

Version 0.43.0 (Released September 16, 2025)
--------------

- Exception in remove_duplicate_resources task (#2499)
- fix course run certificate link in org dashboard (#2513)

Version 0.42.6 (Released September 16, 2025)
--------------

- canvas: ingest files referenced in content (#2509)
- Generate Certificate PDFs for print and download (#2503)
- remove priority ordering from org dashboard programs (#2510)

Version 0.42.5 (Released September 15, 2025)
--------------

- redirect attach to org dashboard (#2498)
- Update NextJS for better typed routes and route params (#2500)
- Add CDN instruction to serve stale content if origin error (#2505)
- Implement memory usage fixes for LearningResource admin pages (#2497)

Version 0.42.3 (Released September 10, 2025)
--------------

- ingest canvas html content (#2502)
- Fix userlist stale data (#2501)
- redirect org users to org dashboard (#2482)
- Set page size to 30 for the course query for programs in the org dash (#2494)
- Update dependency Django to v4.2.24 (#2496)
- adding fix for flaky test (#2491)
- Toggle NextJS image optimization with an env var (#2385)
- Stop running Sloan news/event tasks (#2493)
- Update actions/checkout digest to 08eba0b (#2454)

Version 0.42.2 (Released September 08, 2025)
--------------

- moving replacement of spaces to get_edx_module_id method (#2484)
- Qdrant collection and parameter updates (#2481)
- track first login on profile (#2488)
- Fix popularity (#2473)
- remove unpublished resources with duplicate readable_ids (#2478)
- refactor mutations to accept args on mutation function itself rather than on instantiation, then on success of the create enrollment hook redirect to the courseware url (#2480)
- Fix flaky test (#2477)
- Fix for absolute certificate signature URLs (#2479)

Version 0.42.0 (Released August 29, 2025)
--------------

- Populate urls for marketing site and course metadata contentfiles (#2475)
- UAI Landing Page (#2460)
- Get rid of n+1 queries in learning_resources API (#2466)

Version 0.41.8 (Released August 28, 2025)
--------------

- Ingest non-module canvas files (#2471)
- Update dependency ruff to v0.12.10 (#2468)
- Update dependency litellm to v1.76.0 (#2469)
- Update dependency @sentry/nextjs to v10 (#2462)
- Update smoot version (#2459)
- Update dependency lxml to v6 (#2465)
- Update dependency tiktoken to ^0.11.0 (#2464)
- Minor tweaks to initial setup instructions, add memory env var for web container, note minimum required domain config for things to "work out of box" (#2458)
- Add (citation) urls for canvas contentfiles (#2457)
- fix one-click enrollment for the same course across multiple orgs (#2453)

Version 0.41.5 (Released August 25, 2025)
--------------

- Ensure summaries and flashcards for specific courses (#2452)

Version 0.41.4 (Released August 25, 2025)
--------------

- Do not upsert unpublished resources (#2449)
- Fix renovate dependency conflicts: update llama-index to ^0.13.0 and llama-index-llms-openai to ^0.5.0 (#2448)

Version 0.41.3 (Released August 22, 2025)
--------------

- Certificate page UI (#2429)
- Fix bad urls for edx video contentfiles (#2444)
- add program enrollments api and view program certificate button (#2439)

Version 0.41.1 (Released August 18, 2025)
--------------

- removing check for api base (#2442)
- fix video etl (#2438)
- fix popular search (#2436)
- B2B Provisioning: Add interstitial page to process redemption code retrieval (#2422)

Version 0.40.1 (Released August 18, 2025)
--------------

- fix program collection org filter bug (#2435)
- Optimize memory footprint of pdf problem transcription task (#2433)
- Replace the social media image (#2434)
- Generate summaries for new video transcripts (#2428)

Version 0.40.0 (Released August 13, 2025)
--------------

- Append UTM query params (#2430)
- Ability to group ContentFile vector search results  (#2426)
- better bad data handling for the org dashboard (#2427)
- org dashboard design updates (#2425)
- Assign urls to edx contentfiles when possible (#2420)
- add mitxonline certificate api (#2410)

Version 0.39.3 (Released August 11, 2025)
--------------

- Regenerate course metadata when course information updates (#2419)
- properly mock posthog.capture (#2409)
- Populate more fields for canvas courses (#2404)
- change problem set list permissions (#2406)
- fix(deps): update dependency ruff to v0.12.7 (#2413)
- fix(deps): update dependency litellm to v1.74.14 (#2412)
- raise page size of userlists and learning paths (#2408)
- Add support for ProgramCollection (#2369)
- Backgrounds for video buttons (#2405)
- fix(deps): update django-health-check digest to b0500d1 (#2391)
- chore(deps): update peter-evans/create-or-update-comment action to v4 (#2396)
- Process pdf problem sets (#2402)
- call user_created plugin method for SCIM users (#2387)

Version 0.39.0 (Released August 04, 2025)
--------------

- Video Shorts / Media Section (#2388)
- unpublish contentfiles webhook endpoint (#2374)

Version 0.38.3 (Released July 29, 2025)
--------------

- update canvas etl (#2400)
- Canvas problem apis (#2399)
- fix(deps): update dependency ruff to v0.12.5 (#2394)
- fix(deps): update dependency litellm to v1.74.8 (#2393)
- chore(deps): update opensearchproject/opensearch docker tag to v2.19.3 (#2392)

Version 0.38.2 (Released July 28, 2025)
--------------

- remove unpublished canvas content (#2386)
- add tutorbot problems model and etl (#2373)
- Resolve renovate dependency updates: dotenv v17 and stylelint-config-standard-scss v15 (#2383)
- chore(deps): update dependency jest-extended to v6 (#2378)
- chore(deps): update dependency jest-watch-typeahead to v3 (#2379)
- prevent hero layout shift (#2370)
- update faker (#2371)
- update nextjs (#2372)
- Disallow robot crawlers outside of Prod (#2381)
- fix(deps): update dependency nh3 to ^0.3.0 (#2377)
- fix(deps): update dependency ruff to v0.12.4 (#2376)
- fix(deps): update dependency litellm to v1.74.6 (#2375)
- Improve Dashboard Layout / Fix card Overflows (#2365)
- Filter canvas etl to single course (#2368)
- check that page exists before using it (#2366)
- fix(deps): update django-health-check digest to 7fc1e3a (#2324)

Version 0.38.1 (Released July 22, 2025)
--------------

- Ensure default favorites list gets created for new scim users (#2364)
- Only ingest published canvas content (#2363)
- remove MITOL_NOINDEX from django settings (unused) (#2361)
- Add path prefixed MITx Online API config to local dev APISIX (#2360)
- Handle stale auth better (#2342)
- Fix Renovate PR #2334: Update @chromatic-com/storybook to compatible v3.2.7 (#2350)

Version 0.38.0 (Released July 16, 2025)
--------------

- Fix CI docker build and remove old NextJS Release actions (#2359)
- add a healthcheck route (#2357)
- fix price separator display (#2348)
- chore(deps): update dependency eslint-plugin-jest to v29 (#2356)
- canvas - separate courses per session (#2347)
- fix(deps): update dependency litellm to v1.74.2 (#2354)
- fix(deps): update dependency ruff to v0.12.3 (#2353)
- fix(deps): update dependency onnxruntime to v1.22.1 (#2352)
- chore(deps): update redis docker tag to v7.4.5 (#2351)
- Set language attribute on resource title and descriptions (#2346)
- Add Canvas platform for learning resources (#2345)
- Shanbady/summary flashcard sync (#2339)
- Testimonial spacing to allow 2 line attestation title (#2344)
- Remove the chat demo pages (#2341)
- Return to page after sign up (#2340)

Version 0.37.0 (Released July 14, 2025)
--------------

- Add a Sitemap  (#2338)
- chore(deps): update yarn to v4.9.2 (#2325)
- fix(deps): update dependency ruff to v0.12.2 (#2333)
- Updated Designs for 404 and Error pages (#2337)
- New honor code page and copy updates to privacy policy and terms.  (#2336)
- Display certificate type on list cards (#2335)
- add one click enroll functionality to dashboard cards (#2319)
- adding favorites list plugin (#2322)
- fix(deps): update dependency onnxruntime to v1.22.0 (#2332)
- fix(deps): update dependency llama-index-llms-openai to ^0.4.0 (#2331)
- fix(deps): update dependency litellm to v1.73.6 (#2330)
- fix(deps): update dependency cairosvg to v2.8.2 (#2329)
- chore(deps): update node.js to v22.17.0 (#2328)
- chore(deps): update nginx docker tag to v1.29.0 (#2327)
- fix(deps): update dependency django to v4.2.23 (#2326)

Version 0.36.5 (Released July 08, 2025)
--------------

- Fix flaky test by ensuring consistent ordering of children in serializers (#2321)
- Canvas course webhook and ingestion format changes (#2320)
- chore(deps): update actions/setup-python digest to a26af69 (#2254)
- chore(deps): update actions/setup-node digest to 49933ea (#2253)
- fix(deps): update dependency next-router-mock to v1 (#2267)
- dashboard email settings dialog functionality (#2312)
- Update django-health-check digest to 8c69e53 (#2294)
- Update dependency posthog to v5 (#2318)
- include canonical url in generatemetadata (#2316)
- align LearningResourceListCard with figma (#2314)
- Design QA (#2308)
- [pre-commit.ci] pre-commit autoupdate (#2298)

Version 0.36.3 (Released June 24, 2025)
--------------

- Ingest canvas courses (#2307)
- Update dependency urllib3 to v2.5.0 [SECURITY] (#2311)
- unpin dep (#2309)
- dashboard unenroll dialog functionality (#2303)
- update smoot to proper release (#2306)
- Use smoot components; fix radio button focus ring (#2304)
- update spinner usage (#2301)
- Feature Flag for MITxOnline API Call (#2305)
- Upgrade Smoot Design (#2302)
- Update dependency requests to v2.32.4 [SECURITY] (#2299)

Version 0.36.1 (Released June 10, 2025)
--------------

- Import files for all active runs (#2292)
- locking qdrant client to specific version (#2297)
- minor copy change (#2296)

Version 0.36.0 (Released June 10, 2025)
--------------

- Update dependency Django to v4.2.22 [SECURITY] (#2293)
- Ignore authentication based 403's when querying enrollments from the dashboard home enrollment display (#2290)
- more copy updates (#2291)
- Use the org slug in the URL instead of the ID (#2288)

Version 0.35.1 (Released June 05, 2025)
--------------

- Add permissions for content file content (#2249)
- About page copy changes (#2282)

Version 0.35.0 (Released June 04, 2025)
--------------

- integrate mitxonline api (#2256)

Version 0.34.3 (Released June 03, 2025)
--------------

- Feature flag syllabus chat for programs (#2284)
- Remove django-hijack (#2280)
- [pre-commit.ci] pre-commit autoupdate (#2255)
- Syllabus bot for programs (#2273)
- Update legal docs (#2274)

Version 0.34.1 (Released June 02, 2025)
--------------

- chore(deps): update yarn to v4.9.1 (#2278)

Version 0.34.0 (Released June 02, 2025)
--------------

- chore(deps): update redis docker tag to v7.4.4 (#2277)
- chore(deps): update opensearchproject/opensearch docker tag to v2.19.2 (#2276)
- chore(deps): update codecov/codecov-action action to v5.4.3 (#2275)
- adding endpoint fix (#2270)
- change hero text (#2271)
- Upgrades Smoot Design (#2261)

Version 0.33.1 (Released May 29, 2025)
--------------

- fix(deps): update dependency django-anymail to v13 (#2201)
- Prevent test courses from being overwritten (#2262)
- fix(deps): update dependency django-guardian to v3 (#2266)
- fix(deps): update dependency ulid-py to v1 (#2268)
- chore(deps): update dependency jest-extended to v5 (#2264)
- fix(deps): update dependency cryptography to v45 (#2265)
- fix(deps): update dependency moment-timezone to ^0.6.0 (#2263)
- fix(deps): update dependency tika to v3 (#2202)
- Tweaks to the nextjs dockerfile to give a build target for production. (#2260)

Version 0.33.0 (Released May 28, 2025)
--------------

- remove the backend heroku deploy step from the RC Github Actions build since that happens in Kubernetes now (#2258)
- config: Allow health endpoints to bypass SSL redirect
- config: Remove syslog handler (#2250)
- feat: Add health check (#2247)
- Ensure celery tasks execute once (#2242)
- Fix flaky test (#2246)
- [pre-commit.ci] pre-commit autoupdate (#2248)
- Set card link on org dashboard pages to courseware url (#2239)
- [pre-commit.ci] pre-commit autoupdate (#2215)
- chore(deps): pin dependencies (#2245)
- fix(deps): update dependency youtube-transcript-api to v1 (#2206)
- Tracking user account creation event in posthog  (#2237)
- Fix ordering of modules in UAI dashboard (#2232)

Version 0.31.3 (Released May 12, 2025)
--------------

- Less noisy openapi-diff action. (#2236)
- ingestion of test/sandbox courses (#2224)
- Remove ai_chat app (#2238)
- Adjust default env values for mit-learn (#2235)
- Remove param based onboarding navigation   (#2233)
- Retry requests on connection errors and additional behavior (#2230)
- fix(deps): update dependency django to v4.2.21 [security] (#2234)
- chore(deps): update dependency eslint-import-resolver-typescript to v4 (#2200)
- UAI dashboard - unenrolled module card changes (#2231)
- fix: Continue summarizer on error and add more logging (#2220)
- embedding content updates and removals (#2217)
- test (#2226)
- update coursenumber weight in search (#2219)
- Static header for accessible drawer content at page magnification (#2221)
- Force https for urls in scraper (#2222)
- add a loading state to DashboardCard (#2216)
- [pre-commit.ci] pre-commit autoupdate (#2203)
- Increase local dev container session lifespan to 2 weeks (#2212)
- Drawer/chat accessibility fixes (#2214)
- chore(deps): update yarn to v4.9.0 (#2198)
- redirect new users to onboarding (#2204)
- Reduce memory usage for nextjs in dev mode (#2211)
- add email settings and unenroll dialogs as default context menu items in dashboard cards (#2210)
- Rename the realm file to work under keycloak 26.2+ (#2209)
- fix(deps): update dependency litellm to v1.66.1 (#2205)
- fix some hardcoded dates (#2208)
- fix(deps): update dependency html2text to v2025 (#2207)
- multi page marketing site scraping (#2196)
- fix(deps): update dependency litellm to v1.65.7 (#2199)
- fix(deps): update dependency ruff to v0.11.5 (#2197)
- enrollments dashboard expand collapse (#2195)
- Add OpenTelemetry Config (#2194)
- backpopulate edx files by learning_resource_id (#2174)
- UAI Dashboard (#2189)

Version 0.31.1 (Released April 29, 2025)
--------------

- enrollment dashboard mobile layout (#2187)
- Add a default worker concurrency for local dev (#2190)
- Scrape marketing sites with dynamic content (#2180)
- remove initial messages (#2185)
- Changes to use posthog proxy (#2188)
- [pre-commit.ci] pre-commit autoupdate (#2138)
- chore(deps): update dependency @storybook/addon-webpack5-compiler-swc to v3 (#2131)
- fix(deps): update material-ui monorepo (#2164)
- chore(deps): update yarn to v4.8.1 (#2183)
- add a prop to DashboardCard to optionally disable the not complete icon (#2182)
- chore(deps): update actions/setup-python digest to 8d9ed9a (#2163)
- Migrated AiChat entry screen (#2124)
- Rename EnrollmentCard to DashboardCard  (#2179)
- Fade search results while fetching (#2177)
- chore(deps): update yarn to v4.8.0 (#2165)
- fix user profile type error (#2178)
- reorganize dashboard tabs (#2171)
- Update mitxonline api client (#2172)
- Switch to using mitol-django-scim (#2136)

Version 0.31.0 (Released April 08, 2025)
--------------

- adding selenium dependency (#2173)
- Make /users/me/ api endpoint accessible for anonymous users (#2156)
- first pass at docker image optimization (#2161)
- version: Increase poetry version to latest supported 1.8 release
- Decrease lookback window for embedding new resources and contentfiles (#2162)
- fix: Don't try to install mit-learn as a package
- version: Loosen the version of Python (#2167)
- config: Increase the Nginx buffer size for headers and cookies
- Remove SCIM fields from Profile (#2160)
- Fix for potential missing file attribute in contentfile json (#2158)
- chore(deps): update dependency faker to v37 (#2132)
- chore(deps): update actions/setup-node digest to cdca736 (#2146)
- Make gemini optional by request (#2159)
- Enrollment card updates & sorting (#2142)
- Enable redirects on logout (#2145)
- Fix broken test test_certificate_display (#2155)
- make black link typography match design system (#2154)

Version 0.30.10 (Released March 27, 2025)
---------------

- fix dedupe issue (#2153)
- fix(deps): update dependency ruff to v0.11.2 (#2148)
- typeerror nonetype error (#2152)
- qdrant performance tweaks (#2144)
- Fix JS test (#2151)
- feat: content summaries and flashcards generation (#2118)
- Log out user if no apisix (#2149)
- fix(deps): update dependency litellm to v1.63.14 (#2147)
- chore(deps): update dependency node to v22 (#2133)
- fix(deps): update dependency ipython to v9 (#2134)
- Consolidate learning resource display logic into the backend (#2139)
- global_id migrations based on scim id (#2141)
- Updated github workflows to use parameterized BASE_URL provided to gh by pulumi code. (#2140)
- Fix contentfile embeddings (#2135)
- fix(deps): update dependency ruff to v0.11.0 (#2130)
- fix(deps): update dependency litellm to v1.63.11 (#2128)
- fix(deps): update dependency onnxruntime to v1.21.0 (#2129)
- Remove comma from ci files (#2126)
- Remove social auth login/logout, apisix middleware should handle both (#2119)
- chore(deps): update thollander/actions-comment-pull-request action to v3 (#2102)
- fix(deps): update dependency @mui/lab to v6.0.0-beta.30 (#2095)
- [pre-commit.ci] pre-commit autoupdate (#2039)
- Show mitxonline enrollments in dashboard (#2122)
- Chatbot UI issues (#2110)
- Store (and embed) marketing page info as a contentfile (#2120)
- chore(deps): update react monorepo to v19 (major) (#2101)
- chore(deps): update yarn to v4.7.0 (#2099)

Version 0.30.9 (Released March 13, 2025)
--------------

- fix asset ids (#2121)
- Always show chat entry screen when navigating courses (#2114)
- fix(deps): update dependency django to v4.2.20 [security] (#2117)

Version 0.30.8 (Released March 06, 2025)
--------------

- removing school from departments display (#2115)
- edx_block_id -> edx_module_id (#2109)
- Fix stale rendering on Syllabus chat (#2111)
- Remove env control on session replay (#2081)
- embed course metadata as contentfile (#2050)

Version 0.30.7 (Released March 06, 2025)
--------------

- Increase nginx header size limit to 12k (#2107)
- Handle "next" query string param in CustomLogoutView (#2064)
- Fix SCIM startIndex parsing (#2105)
- Update README to point to separate keycloak readme (#2103)
- add a comment in release actions about spaces (#2093)
- chore(deps): update codecov/codecov-action action to v5.4.0 (#2098)
- fix(deps): update dependency ruff to v0.9.9 (#2097)
- chore(deps): update opensearchproject/opensearch docker tag to v2.19.1 (#2094)
- fix(deps): update dependency litellm to v1.61.20 (#2096)
- Fix the casing of the sort field for SCIM search (#2089)
- remove an erroneous space (#2090)
- remove next prefix from app origin (#2087)
- fix: env based _JAVA_OPTIONS for opensearch container (#2082)
- Add comma between build args (#2083)
- Fix the user search URL (#2084)
- Tie chatbots to URL parameters (#2076)
- Add all Contentfile metadata to chunk responses (#2075)
- Make embedding generation task use correct run (#2074)
- add MITOL_LOGOUT_SUFFIX to github actions (#2079)
- Fix user migrations for SCIM (#2078)
- Fix SCIM view tests (#2073)
- Accessibility improvements (#2071)
- APISIX integration (#2061)
- Added SCIM fields to User and populate (#2062)
- Fix SCIM search API sort and pagination (#2066)
- fix: Opensearch container on ARM64 based architecture (#2069)
- Update dependency @dnd-kit/sortable to v10 (#1974)
- Update akhileshns/heroku-deploy digest to e3eb99d (#2068)
- Update dependency @sentry/nextjs to v9 (#2034)
- Update dependency @mui/lab to v6.0.0-beta.28 (#2051)
- Update dependency tldextract to v5 (#2031)

Version 0.30.6 (Released February 26, 2025)
--------------

- Full width slide down syllabus chat for the resource drawer (#2063)
- Update dependency faker to v36 (#2057)

Version 0.30.5 (Released February 21, 2025)
--------------

- Fixed SCIM search for large queries (#2049)
- Latest smoot-design (#2059)
- Recommendation bot styling and text updates (#2058)
- Open Learning Library CSV update (#2014)
- Update dependency litellm to v1.61.5 (#2056)
- Update opensearchproject/opensearch Docker tag to v2.19.0 (#2055)
- Update dependency tiktoken to ^0.9.0 (#2054)
- Update dependency litellm to v1.61.4 (#2053)
- Update Node.js to v22.14.0 (#2052)
- Celery task to embed new contentfiles (#2044)
- Design update for the homepage AskTIM action (#2047)
- Point the chatbots to the Learn AI endpoints (#2045)
- Recommendation bot UI (#2019)
- Update React Query to v5 (#2043)

Version 0.30.4 (Released February 12, 2025)
--------------

- Rename auth_user table to users_user (#2016)
- fix for staying under openai limits (#2041)
- Update dependency cryptography to v44.0.1 [SECURITY] (#2042)
- Remove `@lukemorales/query-key-factory`, unblock react-query v5 upgrade (#2040)

Version 0.30.3 (Released February 12, 2025)
--------------

- Add custom user model (#2015)
- Update dependency ruff to v0.9.6 (#2033)
- Update dependency @mui/lab to v6.0.0-beta.26 (#2023)
- Remove django-debug-toolbar (#2021)
- Update actions/setup-python to use pyproject.toml (#2020)
- Update actions/setup-python digest to 4237552 (#2022)
- Update dependency stylelint-config-standard-scss to v14 (#2029)
- Update dependency syncpack to v13 (#2030)

Version 0.30.2 (Released February 10, 2025)
--------------

- Update dependency litellm to v1.60.8 (#2028)
- Update dependency drf-spectacular to ^0.28.0 (#2027)
- Update nginx Docker tag to v1.27.4 (#2026)
- Skip existing embeddings (#2017)
- Update dependency ruff to v0.9.5 (#2025)
- Update dependency Django to v4.2.19 (#2024)
- Update akhileshns/heroku-deploy digest to c3187cb (#1829)
- [pre-commit.ci] pre-commit autoupdate (#1976)
- Update dependency eslint-config-prettier to v10 (#1995)
- Update actions/setup-node digest to 1d0ff46 (#2009)
- Added SCIM /Bulk API endpoint (#1985)
- Add initial migration for users app (#2013)

Version 0.30.1 (Released February 10, 2025)
--------------

- Remove imports for builtin django User model (#2012)
- track additional browse events in posthog (#2011)
- Update dependency faker to v35 (#1996)
- Fix support for hardware accelerated embedding generation via ollama (#2008)

Version 0.30.0 (Released February 06, 2025)
--------------

- Syllabus chatbot UI (#1999)
- Update dependency attrs to v25 (#1994)

Version 0.29.0 (Released February 04, 2025)
--------------

- Semantic Chunking of Content Files (#2005)
- add edx block ids to content files (#2000)
- Better React Testing Library Errors (#2006)
- disable daily embed task in development (#2001)
- reverse nav drawer posthog events (#2003)
- track browse actions in posthog (#1997)
- remove react router (#1988)
- Env var to enable Posthog session replay (disable by default) (#1998)
- Shanbady/chunk size dropdown (#1989)
- Update codecov/codecov-action action to v5.3.1 (#1992)
- Update dependency ruff to v0.9.3 (#1991)
- Update dependency litellm to v1.59.7 (#1990)
- move LearningResourceExpanded to main (#1987)

Version 0.28.1 (Released January 29, 2025)
--------------

- drawer topic carousels should not be filtered on just courses (#1984)
- Use Smoot Design lib in MIT Learn (#1979)
- variable contentfile chunk sizes (#1980)
- remove the v1 drawer and rename v2 drawer (#1982)
- drawer v2 podcast carousels (#1981)
- drawer v2 other videos in series / videos in playlist (#1968)
- Remove prolearn from ETLSource enum (#1966)

Version 0.28.0 (Released January 23, 2025)
--------------

- remove two unused entries (#1977)
- Update dependency litellm to v1.59.0 (#1972)
- Update dependency ruff to v0.9.2 (#1973)
- Update dependency bpython to ^0.25 (#1971)
- Update Node.js to v22.13.0 (#1970)
- Update redis Docker tag to v7.4.2 (#1969)
- [pre-commit.ci] pre-commit autoupdate (#1820)
- fix line clamping of HTML description (#1967)
- Onboarding Accessibility Improvements (#1960)
- add proper mocking in drawer v2 tests handling items queries if resource is a program (#1965)
- add "courses in program" carousel (#1964)
- Update dependency @storybook/addon-webpack5-compiler-swc to v2 (#1942)
- Update dependency Django to v4.2.18 [SECURITY] (#1963)

Version 0.27.0 (Released January 16, 2025)
--------------

- Basic Syllabus Bot for demo (#1961)
- drawer v2 design review fixes (#1959)
- fix text box text (#1951)
- Fix Posthog multiple inits (#1953)
- make useSearchParams mock return stable reference (#1958)
- Shanbady/rename vector search endpoints (#1955)
- Dashboard Tab Keyboard Navigation (#1949)
- fix podcast cta (#1920)
- constraining resources for celery service (#1950)

Version 0.26.6 (Released January 14, 2025)
--------------

- Fix SCIM API error on patch with nested attributes (#1952)
- consistent image sizes in subscription emails (#1946)
- Do not store multiple copies of duplicate edx files (#1945)
- Disable About page prefetching (#1938)

Version 0.26.5 (Released January 07, 2025)
--------------

- pin ubuntu due to 24 dropping heroku cli (#1943)
- fix(deps): update dependency litellm to v1.56.9 (#1941)
- fix(deps): update dependency ruff to v0.8.5 (#1939)

Version 0.26.4 (Released January 07, 2025)
--------------

- Import AI agent within view post code (#1936)
- Duration and/or commitment for Sloan and Professional Education (#1906)
- Remove latest change to uwsgi.ini (#1934)
- Duration and time commitment (#1650)
- Shanbady/qdrant docs (#1932)
- chore(deps): update yarn to v4.6.0 (#1933)
- chore(deps): update dependency stylelint to v16 (#1931)
- remove unncessary wrapper (#1916)
- fix(deps): update dependency onnxruntime to v1.20.1 (#1928)
- fix(deps): update dependency litellm to v1.55.9 (#1929)
- fix(deps): update dependency ruff to v0.8.4 (#1927)
- fix(deps): update dependency litellm to v1.55.8 (#1926)
- chore(deps): update codecov/codecov-action action to v5.1.2 (#1925)
- Track chatbot activity in posthog (#1923)
- Content File Vector Search Endpoint (#1907)
- Gives LR Drawer role "dialog" and a name. (#1914)
- Fix certification parameter, update prompts, catch json parsing error… (#1921)
- Demo Course Recommendation Chatbot (not production-ready, for RC only) (#1918)
- adding extra settings to allow us to use ollama locally (#1915)
- adding new management command for creating collections and fixing init script (#1911)
- config: Ignore env, venv, and kompose directories in Docker images
- feat(generate_env.py): add script to generate .env file using hvac and OIDC authentication
- Update dependency @testing-library/react to v16.1.0 (#1884)
- Update version of react used in tests to same as production (#1917)
- add topics carousels to v2 drawer (#1912)
- fix v2 drawer scrolling issues (#1908)
- restore main tag in root layout (#1909)
- Reduce the initial JS size (#1901)
- Contentfile chunk embeddings (#1905)
- remove the opensearch based carousel from the drawer and rename the vector based one as the default (#1902)
- Update dependency ruff to v0.8.3 (#1903)
- drawer v2 - share resource (#1893)
- Fix shellcheck issue
- App env vars for use with local vault agent (#1868)
- add bordered button variant (#1900)
- fix storybook (#1899)
- Filter params for vector search (#1889)
- add nprogress loading bar (#1897)
- populate file extensions for ocw (#1891)

Version 0.26.3 (Released December 18, 2024)
--------------

- simplify font loading (#1895)
- Update dependency onnxruntime to v1.20.1 (#1886)
- subscription email language update (#1892)
- Bump cross-spawn from 7.0.3 to 7.0.6 (#1834)
- Update dependency cryptography to v44 (#1887)

Version 0.26.2 (Released December 10, 2024)
--------------

- add a trailing slash to non contentfile OCW resources (#1877)
- Update codecov/codecov-action action to v5.1.1 (#1883)
- Update Node.js to v22.12.0 (#1882)
- Update nginx Docker tag to v1.27.3 (#1881)
- Update dependency ruff to v0.8.2 (#1880)
- Update dependency Django to v4.2.17 [SECURITY] (#1879)
- specify non-free course for differing prices test (#1878)
- Server render search results (search and channel pages) (#1836)
- Server render homepage and listing pages. Client-only drawer navigation. (#1872)
- fix price comparison in differing runs table (#1876)
- OpenAI embeddings for vector search (#1869)
- Simplify Theme (#1870)
- Add parent id to podcast api (#1857)
- Fix edx file import (#1867)
- Update codecov/codecov-action action to v5 (#1855)

Version 0.26.1 (Released December 09, 2024)
--------------

- Update Yarn to v4.5.3 (#1865)
- fix certification type none display (#1873)
- fix card line clamping (#1871)
- Update dependency eslint-plugin-react-hooks to v5 (#1817)
- Update dependency eslint-plugin-testing-library to v7 (#1856)
- v2 drawer qa adjustments (#1850)
- Fixes issue with learning path membership being called for non-admins (#1864)
- Consolidate qdrant functionality into its own app (#1860)
- Revert "Server rendering for homepage, units and topics listing pages (#1847)" (#1866)
- Filter out content type on similar resources endpoint (#1863)
- Select random hero image index on server (#1859)
- returnning all resource types for similar (#1849)

Version 0.26.0 (Released November 26, 2024)
--------------

- Refactor date/time parsing for mitpe events (#1840)
- Server rendering for homepage, units and topics listing pages (#1847)
- Query membership endpoints for resources belonging to user lists and learning paths (#1846)
- Remove some unused exports from ol-components (#1844)
- Update Yarn to v4.5.2 (#1851)
- Update postgres Docker tag to v12.22 (#1854)
- Update dependency ruff to v0.8.0 (#1853)
- Consistent qdrant point ids (#1839)
- set min cpu and memory. also add qdrant container (#1845)
- similar resources carousel (#1835)
- Refactor user lists and learning paths hooks out of learning resources (#1842)
- Revert "Server rendering for homepage, units and topics listing pages (#1822)" (#1838)
- Server rendering for homepage, units and topics listing pages (#1822)
- Update dependency @mui/lab to v6.0.0-beta.15 (#1830)
- vector search endpoint (#1827)
- Update dependency django-anymail to v12 (#1815)
- Update dependency safety to v3 (#1819)
- Update dependency pytest-cov to v6 (#1818)
- separate starts and as taught in, show anytime availability (#1828)

Version 0.25.0 (Released November 25, 2024)
--------------

- LocalDate and NoSSR components to render localized dates only on client (#1831)
- Revert "LocalDate and NoSSR components to render localized dates only on client"
- LocalDate and NoSSR components to render localized dates only on client
- v2 learning resource drawer formats and location (#1826)
- v2 drawer certification updates (#1823)
- Mechanism to sync server prefetch with client API calls (#1798)
- show more button for v2 drawer dates (#1809)
- Add data-ph- elements to CTA buttons (#1821)
- Endpoints for userlist/learningpath memberships (#1808)
- Clear resource_type filter when leaving Learning Materials search tab (#1780)
- Update opensearchproject/opensearch Docker tag to v2.18.0 (#1812)
- Update dependency postcss-styled-syntax to ^0.7.0 (#1811)
- Update dependency ruff to v0.7.3 (#1810)
- Update dependency @chromatic-com/storybook to v3 (#1764)
- learning resource drawer v2 run comparison table (#1782)

Version 0.24.3 (Released November 14, 2024)
--------------

- remove sentence transformers dependency (#1806)
- Add playlist id to video results (#1802)
- Remove unnecessary percolate calls (#1801)
- Update actions/checkout digest to 11bd719 (#1755)
- Update actions/setup-node digest to 39370e3 (#1756)
- [pre-commit.ci] pre-commit autoupdate (#1790)
- Update akhileshns/heroku-deploy digest to e86b991 (#1715)
- Empty commit to try and fix heroku
- identify users in posthog via user id (#1799)
- qdrant integration for vector based similar resources endpoint (#1784)
- calculate min_score before score adjustments (#1797)
- Update actions/setup-python digest to 0b93645 (#1757)

Version 0.24.2 (Released November 07, 2024)
--------------

- HTTPS youtube URLs (#1795)
- Card bug fixes (#1793)
- upgrade stories & events grid to grid2 (#1792)
- Fixes to address scim-form-keycloak weirdness (#1789)
- Maintain API instructor order (#1783)
- Fix DST issue (#1788)
- Update Node.js to v22 (#1786)
- Update dependency ruff to v0.7.2 (#1785)
- Image and video optimizations (#1769)
- Upgrade to Next.js v15 (#1776)
- Fix issue with hero image causing horizontal scroll (#1777)
- add new learning resource drawer layout (#1711)
- Change frontend to use resource_prices field instead of prices field (#1737)
- move facets first in tab order (#1751)
- Card Accessibility Improvements (#1778)

Version 0.24.1 (Released October 30, 2024)
--------------

- Fix prolearn bug for existing resources whose urls have changed (#1775)
- [pre-commit.ci] pre-commit autoupdate (#1629)
- Update typescript-eslint monorepo to v8 (#1534)
- fixing intermittent test failure (#1773)
- Professional Education ETL Pipeline (#1210)

Version 0.24.0 (Released October 29, 2024)
--------------

- adding fix for pruning percolate queries (#1770)
- Handle dupe prices during import (#1767)
- Add the ol-profile openid scope to auth (#1765)
- remove learning_path from search (#1753)
- Update dependency @mui/base to v5.0.0-beta.60 (#1758)
- New LearningResourcePrice model (#1736)
- Update codecov/codecov-action action to v4.6.0 (#1763)
- Update Node.js to v20.18.0 (#1762)
- Update redis Docker tag to v7.4.1 (#1761)
- Update nginx Docker tag to v1.27.2 (#1760)
- Update dependency eslint to v8.57.1 (#1759)
- move nextjs hash.txt generation after heroku deploy (#1752)
- Replace plain <a> tags with Next.js <Link> components (#1739)
- Shanbady/similar resources endpoint (#1743)
- restore images in subscription emails (#1747)
- fix list duplication when editing lists (#1749)
- remove elasticsearch (#1734)
- Update dependency pygithub to v2 (#1748)
- Update dependency ruff to v0.7.1 (#1745)
- Update opensearchproject/opensearch Docker tag to v2.17.1 (#1746)
- Update dependency moto to v5 (#1740)
- Update dependency urllib3 to v2 (#1741)
- ol-template is not used (#1738)
- Update dependency @faker-js/faker to v9 (#1735)
- Update dependency faker to v30 (#1732)
- Update dependency toolz to v1 (#1733)
- Fixes to make learn work with scim-for-keycloak (#1727)
- Navigation Accessibility (#1726)
- Middleware for SSL redirect (#1729)
- Clean out the static frontend (#1731)
- Update Yarn to v4.5.1 (#1716)
- Search count inside label (#1730)
- Announce search count for screen readers (#1713)
- Update actions/checkout digest to eef6144 (#1686)

Version 0.23.0 (Released October 22, 2024)
--------------

- Revert "Fixed issue with full name not being pulled in (#1682)" (#1723)
- Fix path to Storybook build (#1722)
- Update for Storybook's new home in ol-components (#1721)
- bundle analyzer, fix search page + channel page JS sizes (#1707)
- Update ckeditor monorepo to v43 (major) (#1204)
- Update actions/setup-node digest to 0a44ba7 (#1623)
- Read Sentry rates from the Actions secrets
- Fixed issue with full name not being pulled in (#1682)
- Remove unnecessary Heroku vars
- fix textarea placeholder color (#1712)
- Reinstate backend release steps
- Capture the search_update event after making the adjustments to search terms (#1709)
- Move deploy jobs to respective workflow. Docker build for dry run
- Appzi env vars and Sentry config
- NextJS Sentry Integration (#1701)
- Increase cache duration (#1705)
- remove unnecessary webpack customizations (#1704)
- NextJS - re-enable program letter tests (#1696)
- Copy yarn releases to the Docker container (fixes build) (#1703)
- Config to set cache control headers (#1700)
- restoring up and down chevrons (#1690)
- synonyms in analyzer (#1697)
- NextJS Sentry Integration (#1701)
- Prod deployment. Add Posthog vars
- Increase cache duration (#1705)
- Update dependency @ckeditor/ckeditor5-react to v9 (#1532)
- remove unnecessary webpack customizations (#1704)
- NextJS - re-enable program letter tests (#1696)
- Update dependency @ckeditor/ckeditor5-dev-utils to v43 (#1552)
- Copy yarn releases to the Docker container (fixes build) (#1703)
- Update dependency @ckeditor/ckeditor5-dev-translations to v43 (#1551)
- Config to set cache control headers (#1700)
- Shanbady/improve bookmark button label (#1699)
- Shanbady/xpro logo for all xpro offerings (#1695)
- search facet accessibility fixes (#1698)
- exclude topics with no associated channel from Topic querySets (#1693)
- restoring up and down chevrons (#1690)
- Merge `main` into `nextjs` (#1687)
- Reinstate background steps image
- Handle 404 errors from API during server render (#1678)
- Fix search page history stack (#1680)
- fix spacing issues on nextjs branch (#1685)
- Make metadataBase apply to all pages, not just homepage (#1677)
- Positioning for search utils input close button (#1617)
- fix tests
- bump course search utils
- fix metadata baseurl
- switch search page to dynamic render
- Next.js Migration Bug Fixes  (#1626)
- adding new og-image
- Various post-merge bug fixes:
- Adds PostHog back into the NextJS build (#1644)
- Restore nextjs main workspace tests (#1639)
- Migrate remaining images to Next.js (#1614)
- Add error handling (#1613)
- adding env vars (#1609)
- Merge latest from main (#1602)
- Fix homepage image hydration errors (#1605)
- Migrate useMediaQuery hooks (#1563)
- [NextJS] configure query client like on `main` (#1591)
- [NextJS] Make noindex tag opt-out (like main) rather than opt-in (#1592)
- CI to push to Heroku (#1569)
- [NextJS] Load correct font and a few other global things (#1583)
- Reinstate head metadata (#1572)
- set single react types resolution (#1586)
- Dockerfile for the Next.js frontend and Action to build and publish (#1542)
- [NextJS] Fix tests, re-enable on CI (#1560)
- fix carousel initial positioning (#1546)
- [NextJS] Local docker setup (#1538)
- [NextJS] fix frontend tests outside of `main` workspace (#1527)
- Migrate Storybook for Next.js (#1525)
- Fixes for successful build (#1516)
- Fix linting on nextjs branch (#1509)
- Next.js Initial Migration (#1505)

Version 0.22.1 (Released October 15, 2024)
--------------

- increase learning path listing limit to 100 (#1692)
- Shanbady/consolidate static fixtures (#1684)

Version 0.22.0 (Released October 15, 2024)
--------------

- Make add to list dialog scrollable (#1689)
- make search defaults settable (#1681)
- Shuffling around where the search_update event is fired so it happens in more places (#1679)
- prevent featured course carousel from re-randomizing (#1673)

Version 0.21.3 (Released October 15, 2024)
--------------

- removing invalid flag from clear cache command (#1675)
- Clear Cache on Deploy (#1668)
- Update Yarn to v4.5.0 (#1624)
- topic detail banner / subtopic logic revisions (#1646)
- Restore program letter intercept view (#1643)

Version 0.21.2 (Released October 10, 2024)
--------------

- Content File Score Adjustment (#1667)
- remove unnecessary padding adjustment on Input base styles (#1666)

Version 0.21.1 (Released October 09, 2024)
--------------

- Always delete past events during ETL, and filter them out from api results too just in case (#1660)
- Add location field to LearningResource and LearningResourceRun models (#1604)
- Cached department and topic page counts (#1661)
- Shanbady/randomize featured resources (#1653)
- Ignore NotFoundErrors in switch_indices function (#1654)

Version 0.21.0 (Released October 07, 2024)
--------------

- update og:image to use new logo (#1658)
- Use a partial match mode as the search mode for instructor fields(#1652)

Version 0.20.4 (Released October 07, 2024)
--------------

- add is_incomplete_or_stale to default sort (#1641)
- set default minimum score cutoff (#1642)
- Adds base infra for the Unified Ecommerce frontend (#1634)
- reset search page in SearchField (#1647)
- updating email template with new logo (#1638)

Version 0.20.3 (Released October 03, 2024)
--------------

- add is_incomplete_or_stale (#1627)
- "unfollow" confirmation modal and "Unfollow All" button  (#1628)
- raise SystemExit as a RetryError (#1635)

Version 0.20.2 (Released October 01, 2024)
--------------

- remove border and shadow (#1636)
- set card root to auto height (#1633)

Version 0.20.1 (Released October 01, 2024)
--------------

- fix Safari MIT logo bug (#1631)
- Retry recreate_index subtasks on worker exit (#1615)
- Email for saved searches (#1619)

Version 0.20.0 (Released October 01, 2024)
--------------

- updated header (#1622)
- Switch to using full name (#1621)
- Update dependency lxml to v5 (#1554)
- Remove health checks against opensearch (#1620)
- Add additional event capturing for some interactions (#1596)
- Revert "changes for formatting search subscription emails"
- changes for formatting search subscription emails
- Add custom label for percolate query subscriptions (#1610)
- Update Python to v3.12.6 (#1593)
- [pre-commit.ci] pre-commit autoupdate (#1601)

Version 0.19.6 (Released September 27, 2024)
--------------

- Add task_reject_on_worker_lost=True to finish_recreate_index, use return instead of raise for replaced tasks (#1608)

Version 0.19.5 (Released September 26, 2024)
--------------

- Add separate field for ocw topics, use best field to assign related topics (#1600)

Version 0.19.4 (Released September 25, 2024)
--------------

- new -> recently added (#1594)
- Pace and format fields for learning resources (#1588)

Version 0.19.3 (Released September 23, 2024)
--------------

- Make search mode defaults settable env variables (#1590)
- follow/unfollow popover (#1589)
- Fix extract_openedx_data and backpopulate_mit_edx_data commands to work with course/program datafiles (#1587)

Version 0.19.2 (Released September 23, 2024)
--------------

- Codespace opensearch service fix (#1582)
- Remove learning_format, use delivery for search filter/facet (#1567)
- Signup popover owns url (#1576)
- [pre-commit.ci] pre-commit autoupdate (#1541)
- Remove an unused dependency (#1571)

Version 0.19.1 (Released September 18, 2024)
--------------

- fix testimonial color title attribute (#1580)
- fix adornment color (#1578)
- fix homepage testimonials font (#1568)
- properly add Mit-AdornmentButton class (#1574)
- fixing cache clear method (#1573)
- add SignupPopover to learning resource drawer bookmark button (#1565)
- Delivery and availability fields for runs (#1470)
- add caching to remaining views (#1555)
- Fix refreshes and deterministic sort order (#1564)
- align items center (#1566)
- add noindex setting (#1559)
- always use dfs_query_then_fetch (#1558)
- updated OLL csv file (#1557)
- input / search input styling updates (#1545)
- Update dependency pytest to v8 (#1548)

Version 0.19.0 (Released September 16, 2024)
--------------

- Update docker-compose config to support OS cluster (#1540)
- Update dependency faker to v28 (#1550)
- Update actions/upload-artifact digest to 5076954 (#1528)
- Update dependency attrs to v24 (#1535)
- Update dependency @faker-js/faker to v9 (#1533)
- Update dependency pytest-cov to v5 (#1549)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v8 (#1260)
- ETL pipeline for MIT edX programs (#1536)
- license_cc and continuing_ed_credits fields (#1544)
- Fix data migration erroring if a record exists (#1543)
- learning resource drawer list buttons (#1537)
- Add LearningResource.delivery field (eventually to replace learning_format) (#1510)
- Update mcr.microsoft.com/playwright Docker tag to v1.47.0 (#1531)
- Update dependency ruff to v0.6.4 (#1530)
- Update dependency Django to v4.2.16 (#1529)
- display sub topics on topic channels (#1511)
- Sort news items by publish_date (#1522)

Version 0.18.2 (Released September 12, 2024)
--------------

- Use new OLL column for secondary topic; fix semester capitalization mismatch (#1519)
- Shanbady/fix course panel start date (#1521)
- Update dependency cryptography to v43 [SECURITY] (#1513)
- [pre-commit.ci] pre-commit autoupdate (#1504)
- Update dependency @ckeditor/ckeditor5-dev-utils to v42 (#1503)
- Update dependency @testing-library/react to v16.0.1 (#1496)
- Update dependency @ckeditor/ckeditor5-dev-translations to v42 (#1502)
- Update actions/setup-python digest to f677139 (#1493)
- Cache unit page counts (#1507)
- dfs_query_then_fetch (#1518)
- Add completeness discount to search (#1512)

Version 0.18.1 (Released September 05, 2024)
--------------

- Remove unnecessary searchparms check (#1514)
- Ingest OLL courses from a spreadsheet/csv (#1508)

Version 0.18.0 (Released September 04, 2024)
--------------

- Setup sentry tracing and profiling (#1492)
- Update Yarn to v4.4.1 (#1494)
- Update postgres Docker tag to v12.20 (#1501)
- Update opensearchproject/opensearch Docker tag to v2.16.0 (#1500)
- Update mcr.microsoft.com/playwright Docker tag to v1.46.1 (#1499)
- Update Node.js to v20.17.0 (#1498)
- Update dependency ruff to v0.6.3 (#1497)
- Update dependency @testing-library/react to v16.0.1 (#1495)

Version 0.17.14 (Released August 30, 2024)
---------------

- put hero image into its own component and set the random image in a state variable so it doesn't change on re-render (#1490)
- fix codespace backend (#1488)
- score cutoff (#1466)

Version 0.17.13 (Released August 30, 2024)
---------------

- Fix a flaky test (#1487)
- homepage search revisions (#1485)
- Better Headings Structure (#1473)
- Fix dialog spacing + reset AddToListDialog (#1484)

Version 0.17.12 (Released August 29, 2024)
---------------

- Remove Pathways (Coming Soon) (#1482)
- add to list dialog updates (#1463)
- Fix syntax that a pre-commit check was failing (#1480)

Version 0.17.11 (Released August 29, 2024)
---------------

- Switched imagekit caching from in-memory to redis (#1475)
- [pre-commit.ci] pre-commit autoupdate (#1468)
- OCW course completeness score (#1461)
- Shanbady/fix multiple instances of subscriptions (#1469)

Version 0.17.10 (Released August 28, 2024)
---------------

- Remove the in-memory cache for now (#1477)
- change drawer CTA label (#1471)
- update the footer logo (#1467)
- Add caching for imagekit (#1472)
- [pre-commit.ci] pre-commit autoupdate (#1215)
- Update redis Docker tag to v7 (#1261)

Version 0.17.9 (Released August 28, 2024)
--------------

- Update newrelic agent (#1464)
- Update actions/upload-artifact digest to 834a144 (#1396)
- Update snok/install-poetry digest to 76e04a9 (#1397)
- Update dependency ruff to v0.6.2 (#1426)
- Carousel accessibility improvements (#1462)
- Add search mode selector to admin (#1456)
- Update Python to v3.12.5 (#1398)
- Sloan ETL pipeline (#1394)
- Setup codespaces (#1444)
- fix certification search url (#1460)
- randomize the hero image (#1459)

Version 0.17.8 (Released August 26, 2024)
--------------

- search box adornment buttons should be 56px wide on mobile (#1457)
- homepage hero search updates (#1454)
- Fix departments and schools fixtures (#1453)
- Renaming the s3 buckets used for storing the app. (#1455)

Version 0.17.7 (Released August 21, 2024)
--------------

- Add SP as a department  (#1451)
- adding test for redirect view (#1448)
- News and events for MIT Professional Education (#1365)

Version 0.17.6 (Released August 21, 2024)
--------------

- change default og:image (#1449)

Version 0.17.5 (Released August 21, 2024)
--------------

- restorin g redirect route (#1446)

Version 0.17.4 (Released August 21, 2024)
--------------

- update departments fixture (#1439)
- department is optional (#1437)
- restrict learning path pages to learning path editors (#1442)
- remove privacy chip from add to user list dialog (#1440)

Version 0.17.3 (Released August 21, 2024)
--------------

- allow empty APPZI_URL (#1441)
- Get availability value from xpro api (#1432)
- add appzi for feedback (#1435)
- Fix frontend sentry_env and release version (#1386)
- Remove remaining frontend routes (#1424)
- Only process best/next run contentfiles, and make sure other run contentfiles are deindexed (#1383)

Version 0.17.2 (Released August 20, 2024)
--------------

- Add locust load testing (#1422)

Version 0.17.1 (Released August 19, 2024)
--------------

- Replace topic chips with info section text (#1379)
- Handle topics with colons from xpro in ETL pipeline (#1429)
- Set default sort to featured (#1414) (#1423)

Version 0.17.0 (Released August 19, 2024)
--------------

- Add migration to adjust mappings, make some minor changes to the dump to yaml util function (#1408)
- uncapitalize with (#1428)
- Update nginx Docker tag to v1.27.1 (#1425)
- search query clean up (#1393)
- remove elementary / primary school as an education option (#1415)
- Per Page metadata tags  (#1411)

Version 0.16.1 (Released August 15, 2024)
--------------

- set csrf cookie name from env var (#1420)
- Expose the SESSION_COOKIE_NAME setting (#1418)
- Update the ETL pipelines times (#1416)
- Add accessibility linting (#1395)
- Undo Change to default sort (#1414)
- Make MITOL_ settings optional in app.json (#1412)
- Rename the variables on release workflows (#1409)
- Fix typo in env variable prefix (#1406)
- cache learning resources search api view (#1392)
- rename MIT Open to MIT Learn (#1389)
- Rename env var prefix MITOPEN_ to MITOL_ (#1388)
- adding fix for logo in email (#1404)
- Change Default sort to featured (#1377)
- Empty user list items view (#1376)

Version 0.16.0 (Released August 13, 2024)
--------------

- Update values of hostnames to use learn.mit.edu (#1401)
- Add featured ranks to the opensearch index (#1381)
- Fix homepage contrast issues (#1371)
- copy update for mitx channel page (#1400)
- Update Yarn to v4.4.0 (#1399)
- Update search term event handler to clear page if the term changes and is submitted, updating tests for this (#1387)
- fix prettier and eslint in pre-commit (#1391)
- Rename MIT Open to MIT Learn for subscription emails (#1390)
- enable mailgun and analytics (#1370)
- update suppport email (#1385)
- Update topic boxes to support multiple lines (#1380)
- Update dependency Django to v4.2.15 [SECURITY] (#1384)
- adding version specifier for renovate (#1378)
- Create, Edit and Delete User List modal UI (#1356)

Version 0.15.1 (Released August 07, 2024)
--------------

- Update dependency redis to v5 (#1244)
- sort before comparing (#1372)
- Rename my 0008 to 0009 to prevent conflict (#1374)
- Add Manufacturing topic; update upserter to make adding child topics easier (#1364)
- Publish topic channels based on resource count (#1349)
- Update dependency opensearch-dsl to v2 (#1242)
- Update dependency opensearch-py to v2 (#1243)
- Fix issue with User List cards not updating on edit (#1361)
- Update dependency django-anymail to v11 (#1207)
- Update CI to check data migrations for conflicts (#1368)
- Fix frontend sentry configuration (#1362)
- Migrate config renovate.json (#1367)
- Update dependency sentry-sdk to v2 [SECURITY] (#1366)
- add a bullet about collecting demographics to PrivacyPage.tsx (#1355)
- user list UI updates (#1348)
- Subscription email template updates (#1311)

Version 0.15.0 (Released August 05, 2024)
--------------

- Performance fixes on LR queries (#1303)
- Subscription management page (#1331)
- Add certificate badge to drawer (#1307)
- Lock file maintenance (#1360)
- Update mcr.microsoft.com/playwright Docker tag to v1.45.3 (#1358)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.23 (#1357)

Version 0.14.7 (Released August 01, 2024)
--------------

- Renaming my topic update migration from 0006 to 0007 (#1353)
- Update the mappings for PWT topic "Programming & Coding"  (#1344)

Version 0.14.6 (Released August 01, 2024)
--------------

- Use resource_delete_actions instead of resource.delete directly (#1347)
- Show "Start Anytime" based on resource "availability" property (#1336)
- Handle alternate unique id fields better in load_course (#1342)
- topic / privacy / onboarding / profile copy updates (#1334)

Version 0.14.5 (Released July 31, 2024)
--------------

- Flatten OCW topics so all of them get mapped to PWT topics when running the ETL pipeline (#1343)

Version 0.14.4 (Released July 31, 2024)
--------------

- fix bug (#1340)
- dev mode (#1333)
- Updated designs for the unit page (#1325)
- Avoid course overwrites in program ETL pipelines (#1332)
- Assign mitxonline certificate type from api values (#1335)
- add default yearly_decay_percent (#1330)
- Modal dialog component and styles
- tab widths (#1309)
- Resource availability: backend changes (#1301)
- styling and icon updates (#1316)

Version 0.14.3 (Released July 29, 2024)
--------------

- Remove some styling for topic box names so they wrap, adjusting icons (#1328)
- Lock file maintenance (#1262)
- fix flaky tests (#1324)
- urlencode search_filter (#1326)
- Moves all env vars to global APP_SETTINGS (#1310)
- Remap topic icons according to what's in the topics listing (#1322)
- Fix podcast duration frontend display (#1321)
- Update topics code for PWT topic mappings (#1275)
- Convert durations to ISO8601 format (podcast episodes) (#1317)
- No prices for archived runs or resources w/out certificates (#1305)

Version 0.14.2 (Released July 25, 2024)
--------------

- Reorder where the testimonial displays in the unit/offeror page to fix spacing and background (#1314)
- fix banner background width (#1315)
- fix price display and update vertical cards (#1296)
- Fix channel views test (#1318)
- free section css (#1312)
- Extract department info for mitxonline from correct external API fields (#1308)
- Determine can edit and can sort permission upstream (#1299)

Version 0.14.1 (Released July 24, 2024)
--------------

- Add a database index on FeedEventDetail.event_datetime (#1304)
- Update platform logos (#1302)

Version 0.14.0 (Released July 23, 2024)
--------------

- Save resource prices in a new database model and calculate during ETL/nightly task (#1290)
- set search page size to 20 (#1298)
- Add a slider to prioritize newer resources (#1283)
- Fix bug with background image obscuring search controls (#1293)
- allow hitting local edx datafile in dev mode (#1297)
- fix restricted redirect (#1287)

Version 0.13.23 (Released July 18, 2024)
---------------

- Revert "Fix bug with background image obscuring search controls (#1286)" (#1289)
- Improve channels api performance (#1278)

Version 0.13.22 (Released July 18, 2024)
---------------

- Optimize queries for learning resource APIs
- Fix bug with background image obscuring search controls (#1286)
- Draggable list card styles (#1282)
- Update actions/setup-node digest to 1e60f62 (#1267)
- Update actions/upload-artifact digest to 0b2256b (#1269)
- Update actions/setup-python digest to 39cd149 (#1268)

Version 0.13.21 (Released July 17, 2024)
---------------

- Unit Detail Banner Updates (#1272)
- Shanbady/clicking item routes away from list fix (#1280)
- adding migrations for copy update (#1276)
- Shanbady/ingest sloan events (#1270)
- fix keyboard drag and drop (#1279)
- Use newer Learning Resource list cards in Learning Paths lists (#1256)
- Improve offeror api performance (#1274)
- Shanbady/clicking item routes away from list (#1273)
- refactor profile and onboarding (#1266)
- add a story showing platform logos (#1277)
- Add profile option for silky to settings (#1271)
- Take is_enrollable attribute into account for publish status of edx resources (#1264)
- Update react monorepo to v18.3.1 (#874)

Version 0.13.20 (Released July 17, 2024)
---------------

- Make static/hash.txt served again (#1259)
- Update actions/checkout digest to 692973e (#1263)
- adjust department names (#1253)
- Update eslint-config and friends (#1246)

Version 0.13.19 (Released July 12, 2024)
---------------

- remove erronous export string (#1257)
- Install django-silk nad fix topics api perf (#1250)
- change xpro ETL dict key back (#1252)
- reindexing fixes (#1247)
- Pin dependencies (#1225)
- Plain text news/events titles/authors; standardize html cleanup (#1248)
- Condensed list card components for user lists (#1251)
- Change readable_id values for podcasts and episodes (#1232)
- adjust / refactor channel detail header (#1234)
- use main not "$default-branch" (#1249)
- Update dependency ruff to v0.5.1 (#1241)
- Update dependency Django to v4.2.14 (#1240)

Version 0.13.18 (Released July 10, 2024)
---------------

- Fix logout view (#1236)
- remove manage widgets (#1239)
- Unit and detail page copy updates (#1235)
- Align departments listing colors to designs (#1238)
- resource drawer UI fixes (#1237)
- Remove "Top picks" carousel if no results (#1195)
- fix learning path count, increase item page size (#1230)
- Use ovewrite=True when calling pluggy function from upsert_offered_by (#1227)
- open resources in new tab (#1220)
- extra weight for instructors (#1231)
- Homepage and nav drawer copy edits (#1233)
- Update dependency eslint-plugin-jest to v28 (#1038)
- Only publish enrollable mitxonline courses (#1229)
- Navigation UI fixes (#1228)
- better spacing around pagination component (#1219)
- Update resource drawer text and URL for podcast episodes (#1191)
- resource type (#1222)
- Data fixtures app for loading static fixtures (#1218)
- Webpack build config loads .env files for running outside of Docker (#1221)
- Updates icons to use Remixicons where they don't already (#1157)
- make primary buttons shadowy, remove edge=none (#1213)
- resource category tabs (#1211)
- Fix storybook github pages publishing (#1200)
- Fix and reenable onboarding page tests (#1216)
- Removed nginx serving of frontend locally (#1179)
- Update actions/checkout digest to 692973e (#961)
- Privacy policy updates (#1208)

Version 0.13.17 (Released July 02, 2024)
---------------

- Fix default image height in resource cards (#1212)
- update unit names (#1198)
- Update opensearchproject/opensearch Docker tag to v2.15.0 (#1205)
- Update mcr.microsoft.com/playwright Docker tag to v1.45.0 (#1203)
- Update dependency ruff to v0.5.0 (#1202)
- Update Node.js to v20.15.0 (#1201)
- Shanbady/log out flow (#1199)
- update mitpe unit data (#1194)
- update sloan executive education offerings (#1193)
- adding post logout redirect to keycloak (#1192)
- stop publishing github pages every pr (#1197)
- setting 100px as default width for buttons (#1185)
- Don't display carousel tabs if there's no data to display (#1169)
- Filled vs Unfilled Bookmarks (#1180)
- Square aspect ratio for media resource images (#1183)
- Add resource category to apis (#1188)
- Scroll results into view when paginating (#1189)
- Drawer CSS fixes (#1190)
- Updates to ChoiceBox; Checkbox, Radio components (#1174)

Version 0.13.16 (Released June 28, 2024)
---------------

- adding command to remove old tables (#1186)
- New default image for learning resources (#1136)
- Swap search and login button (#1181)
- Adding the PostHog settings to the "Build frontend" step (#1182)
- facet order (#1171)
- rename field to channel (#1170)
- fixing width of unit page logo for small devices (#1151)

Version 0.13.15 (Released June 27, 2024)
---------------

- fix content file search (#1167)
- Set default ordering by position for userlist and learningresource relationships (#1165)
- fix flaky test (#1168)
- Update favicons (#1153)
- de-flake a test (#1166)
- Shanbady/search page card mobile updates (#1156)
- remove course filter from featured carousel (#1164)
- Update Select and Dropdown components (#1160)
- Adds a separate pane for the filter CTAs, adds an apply button on mobile (#1144)
- Search facet styles and animation (#1143)
- Modifications to api/search filtering with comma values (#1122)
- [pre-commit.ci] pre-commit autoupdate (#1110)
- Update Yarn to v4.3.1 (#1145)

Version 0.13.14 (Released June 26, 2024)
---------------

- better chunk sizes (#1159)
- Use course_description_html field for OCW courses (#1154)
- Update dependency eslint-plugin-mdx to v3 (#1149)
- sort by -views instead (#1158)
- exposing hijack routes via nginx conf (#1152)
- sort the media carousel tabs by "new" (#1155)
- Update dependency faker to v25 (#1150)
- Update codecov/codecov-action action to v4.5.0 (#1148)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.22 (#1147)
- Update dependency ruff to v0.4.10 (#1146)

Version 0.13.13 (Released June 21, 2024)
---------------

- Some copy edits and minor about page styling updates (#1141)
- creating profile automatically for logged in user (#1140)

Version 0.13.12 (Released June 21, 2024)
---------------

- Search facet checkbox and label styles (#1137)
- Applies new fixes for the homepage and unit page testimonial sliders (#1131)
- fixing sort method for panel detail display (#1130)
- add learning materials tab (#1132)

Version 0.13.11 (Released June 21, 2024)
---------------

- about page updates (#1134)

Version 0.13.10 (Released June 20, 2024)
---------------

- Channel page updates (#1126)

Version 0.13.9 (Released June 20, 2024)
--------------

- removing check for live attribute (#1128)
- Shanbady/copy edits for milestone demo (#1125)
- Signup Popover (#1109)
- show podcast_episode in media carousel all (#1123)
- Updates to page titles (#1121)
- Shanbady/minor UI updates (#1118)
- Shanbady/navigation UI fixes (#1119)
- mitx - only ingest published courses (#1102)
- Make resource.prices = most recent published run prices if there is no next run (#1116)
- switch default sort to use popular instead of created on (#1120)
- Fix populate_featured_lists mgmt command (#1097)

Version 0.13.8 (Released June 20, 2024)
--------------

- add is_learning_material filter show courses and programs first in default sort (#1104)
- dashboard my lists style fixes (#1107)
- Updates to learning resource price display (#1108)
- Add profile edit page (#1029)
- Append `/static` to the front of the testimonial marketing card image (#1115)
- two separate search inputs (#1111)

Version 0.13.7 (Released June 18, 2024)
--------------

- Redoing the marketing image selector (#1113)
- Update Python to v3.12.4 (#1035)
- Update the conditional for the marketing image test to drop out if we haven't seen a marketing image at all yet (#1112)
- Update Yarn to v4.3.0 (#1095)
- Homepage Stories & Events layout fixes (#1103)
- Add marketing images to homepage testimonial, fix some styling issues (#1077)
- Contentfile archive comparison fix (#1078)
- Sort run prices on save; make learning resource prices equal "next run" prices (#1085)
- units page fixes (#1083)
- Rename test appropriately and increase the timeout (#1105)
- Fixed typo in the fastly api key secret name. (#1106)
- breadcrumbs component (#1089)
- Update dependency eslint-config-mitodl to v2 (#1037)

Version 0.13.6 (Released June 17, 2024)
--------------

- update course-search-utils (#1100)
- fix safari image stretching, cap image width (#1096)
- excluding users from serializer (#1090)
- All MITx runs should include a price of $0 (#1094)
- Search page styling (#1051)
- fix dashboard home certificate course carousel (#1082)
- Shanbady/browse by topics UI fix (#1081)
- Update OCW unit name in offerors.json (#1084)
- Add -E flag to worker subcommand for sending task events

Version 0.13.5 (Released June 14, 2024)
--------------

- Shanbady/topic channel page header fixes (#1063)
- Learning Resource cards, list view (#1054)

Version 0.13.4 (Released June 14, 2024)
--------------

- Expose thenew user login url as an environment var (#1086)
- Homepage "Personalize" (#1068)
- Revert "Add flag for Celery to send task state change events"
- Adds learner testimonials component for interior pages (#1001)
- Fixing image width and position on the homepage carousel; prefer cover image over avatar if it exists (#1073)
- Add pytest-xdist and use it for CI builds (#1074)
- Update names in offerors.json (#1079)
- Add flag for Celery to send task state change events

Version 0.13.3 (Released June 14, 2024)
--------------

- Adds ScrollRestoration to the spot in the routes; sets it up so it works only if the path change; adds a mit-learn mock for window.scrollTo (#1071)
- Change LOGIN_REDIRECT_URL and LOGOUT_REDIRECT_URL to use the base URL (#1075)
- dashboard home (#1062)

Version 0.13.2 (Released June 13, 2024)
--------------

- Update education options and add to schema (#1069)
- local dev: Read `MITOL_AXIOS_BASE_PATH` from env (#1065)
- Add featured courses carousel to unit channel page (#1059)
- Add ordering to testimonials, adjust view on homepage testimonial carousel (#1067)
- Change channel type and url from "offeror" to "unit" (#1031)
- Update dependency ruff to v0.4.8 (#1036)

Version 0.13.1 (Released June 11, 2024)
--------------

- [pre-commit.ci] pre-commit autoupdate (#1055)
- make slick fail more gracefully when parent width unconstrained (#1060)
- Copies static assets to root build directory (#1053)
- Absolute login return URL (#1052)
- resource card fallback image and alt text fix (#1050)
- pass cardProps to loading state (#1048)
- search prefs learning format as list (#1056)
- Use login redirect URL setting for social auth as well
- Expose the login/logout redirects as an environment variable (#1046)
- homepage hero bug fixes (#1034)

Version 0.13.0 (Released June 10, 2024)
--------------

- adding configurable csrf settings and including withXSRFToken in axio… (#1042)
- Fixing authentication issue, and fixing some filtering and test issues (#1039)
- dashboard menu (#1009)
- Add a setting for CSRF_COOKIE_DOMAIN (#1032)
- Add backpopulate command for user profiles (#1030)
- mitxonline etl v2 api (#1026)
- Carousel Makeover: New tabs and Fixed Width Cards (#1020)
- Update dependency @testing-library/react to v16 (#799)
- Offerer banner UI (#1010)
- Add learner testimonials homepage UI (#916)
- Update dependency @ckeditor/ckeditor5-react to v7 (#997)
- Update dependency django-json-widget to v2 (#998)
- OLL contentfiles (#1008)
- Profile-based search filter preferences (#1017)
- Move Heroku deploy step prior to S3 publish
- Fix bug with onboarding steps not saving (#1024)
- Purge the fastly cache on deploy (#1021)
- Write the commit hash to the frontend build for doof (#1023)
- Point the webpack dev server proxy to the new API subdomain (#1022)
- Learning Resource Card (#1015)
- certification_type (#1018)
- Insert learning_path_parents/user_list_parents values into search results (#992)
- Add channel links to unit cards (#1016)
- [pre-commit.ci] pre-commit autoupdate (#1004)
- Add onboarding ux (#964)
- Style tab components to match figma (#1012)
- Toggle Professional (#1005)
- Absolute URL to backend for login routes (#1011)
- Add nullalbe offerors and channels to the testimonials model/API (#1006)

Version 0.12.1 (Released June 05, 2024)
--------------

- Update profile fields to align to LR data (#1003)
- Shanbady/additional details on offeror channel pages (#975)
- Configure JS bundles to use a separate API domain for backend (#1002)
- units page (#974)
- Add "tertiary" button and align button terminology with Figma (#991)

Version 0.12.0 (Released June 04, 2024)
--------------

- Sortby parameter for news_events (#989)
- Reduce functions occurring under atomic transactions; fix dedupe comparison in load_course function (#984)
- Update nginx Docker tag to v1.27.0 (#996)
- Update Node.js to v20.14.0 (#995)
- Update dependency ruff to v0.4.7 (#993)
- Update mcr.microsoft.com/playwright Docker tag to v1.44.1 (#994)
- More code sharing between search and field pages (#980)
- Certification types for learning resources (#977)
- Revert "Error if using npm to install (#986)" (#990)
- Learning resource drawer design updates (#958)
- Adding the EMBEDLY_KEY to the populated envvars for building the release static assets. (#987)
- Error if using npm to install (#986)
- Fix celerybeat schedule (#985)
- Lock file maintenance (#982)
- extract images for news articles (#973)

Version 0.11.0 (Released May 30, 2024)
--------------

- remove package-lock.json (#978)
- Randomize featured api order by offeror, keep sorting by position (#971)
- Updated hero page (#969)
- Fix flaky test by specifying a sort of program courses in serializer (#972)
- Clean up resource descriptions (#957)
- Fix Featured API requests (#970)
- add the footer & privacy, terms and about us pages (#956)
- Adding call to update program topics during ETL loads (#952)
- Upgrade NukaCarousel to v8 (#960)
- Fix detect-secrets baseline file (#967)
- Update dependency @faker-js/faker to v8 (#797)

Version 0.10.2 (Released May 30, 2024)
--------------

- Update dependency @ckeditor/ckeditor5-dev-utils to v40 (#933)
- Topics Listing Page (#946)
- Do not ingest prolearn courses/programs from the past (#955)
- Update dependency @ckeditor/ckeditor5-dev-translations to v40 (#932)
- add All tab (#966)
- fix flaky test (#965)
- [pre-commit.ci] pre-commit autoupdate (#963)
- Update codecov/codecov-action action to v4.4.1 (#962)
- Featured Courses Carousel (#959)
- horizontal facets (#949)
- workflow changes to publish static assets to s3 (#922)
- daily subscription email to subscribers (#937)
- Filtering by free=true should exclude all professional courses (#948)
- Fix flaky test (#954)

Version 0.10.1 (Released May 24, 2024)
--------------

- Homepage News and Events section (#945)
- side nav updates (#951)
- Remove 3 offerors and provide featured resources from all remaining ones (#943)
- Additional offeror details (#923)

Version 0.10.0 (Released May 23, 2024)
--------------

- Update dependency django-ipware to v7 (#935)
- fix install and storybook (#942)
- Fixes button styles to match design (#941)
- header updates (#910)
- Update dependency django-imagekit to v5 (#934)
- [pre-commit.ci] pre-commit autoupdate (#938)
- Work on onboarding updates to profile API (#907)
- Fix several ETL bugs (#939)
- Add Free, Certification, and Professional Facets to Search UI (#917)
- use docker profiles, mount root to watch (#936)
- serve static react app for django 40x (#911)
- Update postgres Docker tag to v12.19 (#931)
- Update opensearchproject/opensearch Docker tag to v2.14.0 (#930)
- Update mcr.microsoft.com/playwright Docker tag to v1.44.0 (#929)
- Update dependency drf-nested-routers to ^0.94.0 (#928)
- Update Node.js to v20.13.1 (#926)
- Update codecov/codecov-action action to v4.4.0 (#927)
- Update dependency ruff to v0.4.4 (#925)
- Update dependency Django to v4.2.13 (#924)
- Browse by Topics section for the home page (#901)
- Fix schema for news_events feed items (#919)

Version 0.9.14 (Released May 20, 2024)
--------------

- Fix schema issue that was breaking redoc (#920)
- Fix flaky python test (#912)
- adding fix for program letter route in nginx (#914)
- Give video/podcast/learning_path resources a default learning format of ["online"] (#892)
- Fix schema generation errors (#895)
- Button Updates (#915)
- Pin actions/upload-artifact action to 6546280 (#868)
- Use our ActionButton, no more MUI IconButton (#909)
- Update Python to v3.12.3 (#349)
- Update Yarn to v4.2.2 (#897)
- Update dependency django-cors-headers to v4 (#840)
- Handle nulls in attestation cover field (#906)
- navigation menu (#890)

Version 0.9.13 (Released May 16, 2024)
--------------

- Adds learner testimonials support (#891)
- Null start dates for OCW course runs (#899)
- Featured API endpoint (#887)

Version 0.9.12 (Released May 14, 2024)
--------------

- use neue-haas-grotesk font (#889)
- Shanbady/add subscribe button to pages (#878)
- bump course-search-utils (#900)
- Replace react-dotdotdot with CSS (#896)
- Switch django migrations to release phase (#898)
- Do not show unpublished runs in learning resource serializer data (#894)
- Fix some n+1 query warnings (#884)

Version 0.9.11 (Released May 13, 2024)
--------------

- add format facet (#888)
- Free everything (#885)
- Add nesting learning resource topics (#844)

Version 0.9.10 (Released May 09, 2024)
--------------

- search dropdown (#875)
- Add certificate as a real database field to LearningResource (#862)
- allow Button to hold a ref (#883)
- Display loading view for search page (#881)

Version 0.9.9 (Released May 09, 2024)
-------------

- fix spacing between department groups (#880)
- #4053 Alert UI component (#861)

Version 0.9.8 (Released May 08, 2024)
-------------

- Departments Listing Page (#865)
- only show clear all if it would do something (#877)
- create exported components bundle (#867)
- Update Yarn to v4.2.1 (#872)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.21 (#871)
- Update dependency ruff to v0.4.3 (#870)
- Update codecov/codecov-action action to v4.3.1 (#869)

Version 0.9.7 (Released May 06, 2024)
-------------

- Api sort fixes (#846)
- configure api BASE_PATH (#863)

Version 0.9.6 (Released May 03, 2024)
-------------

- Additional routes to the Django app (#858)
- allow configuring Axios defaults.withCredentials (#854)
- Alert handler for percolate matches (#842)
- Adds the missing OIDC auth route (#855)
- Learning format filter for search/db api's (#845)
- Corrects the path to write hash.txt (#850)
- Lock file maintenance (#578)
- Self contained front end and fixes for building on Heroku (#829)
- remove pytz (#830)
- Update dependency dj-database-url to v2 (#839)
- Update dependency cryptography to v42 (#838)
- Add format field to LearningResource model and ETL pipelines (#828)

Version 0.9.5 (Released April 30, 2024)
-------------

- Minor updates for PostHog settings (#833)
- Update nginx Docker tag to v1.26.0 (#836)
- Update dependency @types/react to v18.3.1 (#835)
- Update dependency ruff to v0.4.2 (#834)
- Don't initialize PostHog if it's disabled (#831)

Version 0.9.4 (Released April 30, 2024)
-------------

- Text Input + Select components (#827)
- Update ckeditor monorepo to v41 (major) (#795)
- Do not analyze webpack by default (#785)
- Populate prices for mitxonline programs (#817)
- Filter for free resources (#810)
- Add drop down for certification in channel search (#802)
- Pin dependencies (#735)
- Update dependency @dnd-kit/sortable to v8 (#796)
- Design system buttons (#800)
- Reverts decoupled front end and subsequent commits to fix Heroku build errors (#825)
- Remove package manager config (#823)
- Set engines to instruct Heroku to install yarn (#821)
- Deployment fixes for static frontend on Heroku (#819)
- fixing compose mount (#818)
- Move hash.txt location to frontend build directory (#815)
- Build front end to make available on Heroku (#813)
- Updating the LearningResourceViewEvent to cascade delete, rather than do nothing, so things can be deleted (#812)
- Self contained front end using Webpack to build HTML and Webpack Dev Server to serve (#678)
- create api routes for user subscribe/unsubscribe to search (#782)
- Retrieve OL events via API instead of HTML scraping (#786)

Version 0.9.3 (Released April 23, 2024)
-------------

- Fix index schema (#807)
- Merge the lrd_view migration and the schools migration (#804)
- School model and api (#788)
- Adds ETL to pull PostHog view events into the database; adds popular resource APIs (#789)
- Update dependency @typescript-eslint/eslint-plugin to v7 (#801)
- Update opensearchproject/opensearch Docker tag to v2.13.0 (#794)
- Update mcr.microsoft.com/playwright Docker tag to v1.43.1 (#793)
- Update dependency ruff to v0.4.1 (#792)
- Update nginx Docker tag to v1.25.5 (#791)
- Update dependency @types/react to v18.2.79 (#790)
- Capture page views with more information (#746)

Version 0.9.2 (Released April 22, 2024)
-------------

- adding manual migration to fix foreign key type (#752)
- Add channel url to topic, department, and offeror serializers (#778)
- Filter channels api by channel_type (#779)

Version 0.9.1 (Released April 18, 2024)
-------------

- Homepage hero section (#754)
- Add necessary celery client configurables for celery monitoring (#780)

Version 0.9.0 (Released April 16, 2024)
-------------

- Customize channel page facets by channel type (#756)
- Update dependency sentry-sdk to v1.45.0 (#775)
- Update dependency posthog-js to v1.121.2 (#774)
- Update dependency ipython to v8.23.0 (#773)
- Update dependency google-api-python-client to v2.125.0 (#772)
- Update all non-major dev-dependencies (#768)
- Update dependency @testing-library/react to v14.3.1 (#771)
- Update dependency @sentry/react to v7.110.0 (#770)
- Update codecov/codecov-action action to v4.3.0 (#769)
- Update material-ui monorepo (#767)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.20 (#765)
- Update dependency uwsgi to v2.0.25 (#766)
- Update dependency ruff to v0.3.7 (#763)
- Update dependency qs to v6.12.1 (#762)
- Update dependency drf-spectacular to v0.27.2 (#761)
- Update dependency boto3 to v1.34.84 (#760)
- Update Node.js to v20.12.2 (#759)
- Pin dependency @types/react to 18.2.73 (#758)
- Add a channel for every topic, department, offeror (#749)
- Update dependency djangorestframework to v3.15.1 (#628)
- Shanbady/define percolate index schema (#737)

Version 0.8.0 (Released April 11, 2024)
-------------

- Channel Search (#740)
- fixing readonly exception in migration (#741)
- fix channel configuration (#743)
- Configurable, Tabbed Carousels (#731)
- add userlist bookmark button and add to user list modal (#732)
- Adds Posthog support to the frontend. (#693)
- Channel types (#725)
- Remove dupe line from urls.py file (#730)
- adding initial models for user subscription (#723)
- Shanbady/add record hash field for hightouch sync (#717)
- fix flaky test (#720)
- Revert "bump to 2024.3.22" (#719)
- add UserList modals and wire up buttons (#718)
- bump to 2024.3.22
- Migrate config renovate.json (#713)
- try ckeditor grouping again (#711)

Version 0.7.0 (Released April 01, 2024)
-------------

- Basic learning resources drawer (#686)
- Update actions/configure-pages action to v5 (#706)
- display image and description in userlists (#695)
- Update dependency sentry-sdk to v1.44.0 (#705)
- Update dependency google-api-python-client to v2.124.0 (#704)
- Update dependency @sentry/react to v7.109.0 (#703)
- Update Node.js to v20.12.0 (#702)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.19 (#701)
- Update dependency safety to v2.3.5 (#700)
- Update dependency nh3 to v0.2.17 (#699)
- Update dependency boto3 to v1.34.74 (#698)
- Update all non-major dev-dependencies (#696)
- Update dependency @emotion/styled to v11.11.5 (#697)
- Add botocore to ignored deprecation warnings, remove old python 3.7 ignore line (#692)
- Add UserListDetails page (#691)
- Add Posthog integration to backend (#682)
- Update postgres Docker tag to v12.18 (#670)
- remove depricated ACL setting (#690)
- fix new upcoming (#684)
- Remove Cloudfront references (#689)
- updating spec (#688)
- Shanbady/endpoint to retrieve session data (#647)
- Sloan Executive Education blog ETL (#679)

Version 0.6.1 (Released April 01, 2024)
-------------

- Search page cleanup (#675)
- Shanbady/retrieve environment config (#653)
- Update codecov/codecov-action action to v4 (#671)
- Add userlists page and refactor LearningResourceCardTemplate (#650)
- fields pages (#633)
- [pre-commit.ci] pre-commit autoupdate (#677)
- fix learningpath invalidation (#635)

Version 0.6.0 (Released March 26, 2024)
-------------

- News & Events API (#638)
- Update opensearchproject/opensearch Docker tag to v2.12.0 (#669)
- Update mcr.microsoft.com/playwright Docker tag to v1.42.1 (#667)
- Update dependency yup to v1.4.0 (#666)
- Update dependency type-fest to v4.14.0 (#668)
- Update dependency sentry-sdk to v1.43.0 (#665)
- Update dependency rc-tooltip to v6.2.0 (#664)
- Update dependency qs to v6.12.0 (#663)
- Update dependency pytest-mock to v3.14.0 (#662)
- Update dependency google-api-python-client to v2.123.0 (#661)
- Update dependency @sentry/react to v7.108.0 (#660)
- Update material-ui monorepo (#659)
- Update dependency ruff to v0.3.4 (#657)
- Update dependency boto3 to v1.34.69 (#656)
- Update all non-major dev-dependencies (#654)
- generate v0 apis (#651)
- MIT news/events ETL  (#612)
- Remove all usages of pytz (#646)
- allow filtering by readable id in the api (#639)
- Update jest-dom, make TS aware (#637)
- fixing ordering of response data in test (#634)
- [pre-commit.ci] pre-commit autoupdate (#610)
- Update dependency eslint-plugin-testing-library to v6 (#354)
- Update Yarn to v3.8.1 (#455)

Version 0.5.1 (Released March 19, 2024)
-------------

- Add a Search Page (#618)
- pushing fix for test failure (#631)
- shanbady/separate database router and schema for program certificates (#617)
- Update dependency django-anymail to v10.3 (#627)
- Update dependency @sentry/react to v7.107.0 (#626)
- Update react-router monorepo to v6.22.3 (#625)
- Update material-ui monorepo (#624)
- Update dependency boto3 to v1.34.64 (#623)
- Update dependency axios to v1.6.8 (#622)
- Update dependency @ckeditor/ckeditor5-dev-utils to v39.6.3 (#621)
- Update dependency @ckeditor/ckeditor5-dev-translations to v39.6.3 (#620)
- Update all non-major dev-dependencies (#619)
- Endpoint for user program certificate info and program letter links (#608)
- Update Node.js to v20 (#507)
- Program Letter View (#605)

Version 0.5.0 (Released March 13, 2024)
-------------

- Avoid duplicate courses (#603)
- Type-specific api endpoints for videos and video playlists (#595)
- Update dependency ipython to v8.22.2 (#600)
- Update dependency html-entities to v2.5.2 (#599)
- Update dependency boto3 to v1.34.59 (#598)
- Update dependency Django to v4.2.11 (#597)
- Update all non-major dev-dependencies (#596)
- Assign topics to videos and playlists (#584)
- Add daily micromasters ETL task to celerybeat schedule (#585)

Version 0.4.1 (Released March 08, 2024)
-------------

- resource_type changes (#583)
- Update nginx Docker tag to v1.25.4 (#544)
- Youtube video ETL and search (#558)

Version 0.4.0 (Released March 06, 2024)
-------------

- Update dependency ruff to ^0.3.0 (#577)
- Update dependency html-entities to v2.5.0 (#576)
- Update dependency python-rapidjson to v1.16 (#575)
- Update dependency python-dateutil to v2.9.0 (#574)
- Update dependency google-api-python-client to v2.120.0 (#573)
- Update dependency @sentry/react to v7.104.0 (#572)
- Update react-router monorepo to v6.22.2 (#571)
- Update dependency storybook-addon-react-router-v6 to v2.0.11 (#570)
- Update dependency sentry-sdk to v1.40.6 (#569)
- Update dependency markdown2 to v2.4.13 (#568)
- Update dependency ddt to v1.7.2 (#567)
- Update dependency boto3 to v1.34.54 (#566)
- Update dependency @ckeditor/ckeditor5-dev-utils to v39.6.2 (#565)
- Update dependency @ckeditor/ckeditor5-dev-translations to v39.6.2 (#564)
- Update all non-major dev-dependencies (#563)
- Create program certificate django model (#561)
- fix OpenAPI response for content_file_search (#559)
- Update material-ui monorepo (#233)
- next/previous links for search api (#550)
- Remove livestream app (#549)
- Assign best date available to LearningResourceRun.start_date field (#514)
- Update dependency ipython to v8.22.1 (#547)
- Update dependency google-api-python-client to v2.119.0 (#546)
- Update dependency @sentry/react to v7.102.1 (#545)
- Update mcr.microsoft.com/playwright Docker tag to v1.41.2 (#543)
- Update dependency sentry-sdk to v1.40.5 (#542)
- Update dependency iso-639-1 to v3.1.2 (#540)
- Update dependency boto3 to v1.34.49 (#541)
- Update all non-major dev-dependencies (#539)

Version 0.3.3 (Released March 04, 2024)
-------------

- Save user with is_active from SCIM request (#535)
- Add SCIM client (#513)
- CI and test fixtures for E2E testing (#481)
- Update postgres Docker tag to v12.18 (#530)
- Update dependency responses to ^0.25.0 (#529)
- Update dependency google-api-python-client to v2.118.0 (#528)
- Update dependency @sentry/react to v7.101.1 (#527)
- Update react-router monorepo to v6.22.1 (#526)
- Update nginx Docker tag to v1.25.4 (#524)
- Update dependency ruff to v0.2.2 (#525)
- Update dependency social-auth-core to v4.5.3 (#523)
- Update dependency sentry-sdk to v1.40.4 (#522)
- Update dependency iso-639-1 to v3.1.1 (#521)
- Update dependency boto3 to v1.34.44 (#520)
- Update all non-major dev-dependencies (#519)
- Update Node.js to v18.19.1 (#518)

Version 0.3.2 (Released February 20, 2024)
-------------

- Update ruff and adjust code to new criteria (#511)
- Avoid using get_or_create for LearningResourceImage object that has no unique constraint (#510)
- Update SimenB/github-actions-cpu-cores action to v2 (#508)
- Update dependency sentry-sdk to v1.40.3 (#506)
- Update dependency react-share to v5.1.0 (#504)
- Update dependency pytest-django to v4.8.0 (#503)
- Update dependency google-api-python-client to v2.117.0 (#502)
- Update dependency faker to v22.7.0 (#501)
- Update dependency @sentry/react to v7.100.1 (#499)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.18 (#498)
- Update dependency uwsgi to v2.0.24 (#497)
- Update all non-major dev-dependencies (#500)
- Update dependency boto3 to v1.34.39 (#496)
- Update dependency Django to v4.2.10 (#495)
- Update dependency @ckeditor/ckeditor5-dev-utils to v39.6.1 (#493)
- Update dependency @ckeditor/ckeditor5-dev-translations to v39.6.1 (#492)
- Update all non-major dev-dependencies (#491)
- fix topics schema (#488)
- Use root document counts to avoid overcounting in aggregations (#484)

Version 0.3.1 (Released February 14, 2024)
-------------

- Avoid integrity errors when loading instructors (#478)
- Load fixtures by default in dev environment (#483)
- upgrading version of poetry (#480)
- Fix multiword search filters & aggregations, change Non Credit to Non-Credit
- Update dependency nplusone to v1 (#381)
- Update dependency pytest-env to v1 (#382)

Version 0.3.0 (Released February 09, 2024)
-------------

- Allow for blank OCW terms/years (adjust readable_id accordingly), raise an error at end of ocw_courses_etl function if any exceptions occurred during processing (#475)
- Remove all references to open-discussions (#472)
- Fix prolearn etl (#471)
- Multiple filter options for learningresources and contenfiles API rest endpoints (#449)
- Lock file maintenance (#470)
- Update dependency pluggy to v1.4.0 (#468)
- Update dependency jekyll-feed to v0.17.0 (#467)
- Update dependency @types/react to v18.2.53 (#469)
- Update dependency ipython to v8.21.0 (#466)
- Update dependency google-api-python-client to v2.116.0 (#465)
- Update dependency django-debug-toolbar to v4.3.0 (#464)
- Update dependency @sentry/react to v7.99.0 (#463)
- Update apache/tika Docker tag to v2.5.0 (#461)
- Update docker.elastic.co/elasticsearch/elasticsearch Docker tag to v7.17.17 (#460)
- Update dependency prettier to v3.2.5 (#462)
- Update dependency social-auth-core to v4.5.2 (#458)
- Update dependency toolz to v0.12.1 (#459)
- Update dependency moto to v4.2.14 (#457)
- Update dependency drf-spectacular to v0.27.1 (#456)
- Update dependency boto3 to v1.34.34 (#454)
- Update dependency beautifulsoup4 to v4.12.3 (#453)
- Update dependency axios to v1.6.7 (#452)
- Update codecov/codecov-action action to v3.1.6 (#451)
- Update all non-major dev-dependencies (#450)
- Added support to set SOCIAL_AUTH_ALLOWED_REDIRECT_HOSTS (#429)
- do not allow None in levels/languages (#446)

Version 0.2.2 (Released February 02, 2024)
-------------

- Fix webhook url (#442)
- Update akhileshns/heroku-deploy digest to 581dd28 (#366)
- Poetry install to virtualenv (#436)
- rename oasdiff workflow (#437)
- Upgrade tika and disable OCR via headers (#430)
- Add a placeholder dashboard page (#428)
- Update dependency faker to v22 (#378)
- Update dependency jest-fail-on-console to v3 (#380)
- Save OCW contentfiles as absolute instead of relative (#424)
- Check for breaking openapi changes on ci (#425)
- Initial E2E test setup with Playwright (#419)
- Use DRF NamespaceVersioning to manage OpenAPI api versions (#411)

Version 0.2.1 (Released January 30, 2024)
-------------

- Modify OCW webhook endpoint to handle multiple courses (#412)
- Optionally skip loading OCW content files (#413)
- Add /api/v0/users/me API (#415)

Version 0.2.0 (Released January 26, 2024)
-------------

- Get rid of tika verify warning (#410)
- Improve contentfile api query performance (#409)
- Search: Tweak aggregations formattings, add OpenAPI schema for metadata (#407)
- Remove unused django apps (#398)

Version 0.1.1 (Released January 19, 2024)
-------------

- Replace Sass styles with Emotion's CSS-in-JS (#390)
- move openapi spec to subdir (#397)
- Add Storybook to present front end components (#360)
- remove legacy search (#365)
- Remove author from LearningPath serializer (#385)

Version 0.1.0 (Released January 09, 2024)
-------------

- chore(deps): update dependency github-pages to v228 (#379)
