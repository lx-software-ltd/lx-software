# Plans

A yellow-zone change starts as a short plan copied from [`_template.md`](_template.md).
Red-zone work is planned in chat and waits for an explicit approval
before any write. The zone map is [`docs/architecture/zones.md`](../architecture/zones.md).

| File | What it covers |
| --- | --- |
| [`2026-12-11-board-before-phase-3.md`](2026-12-11-board-before-phase-3.md) | G1–G9 before phase 3. P8 Search Console is approved and not built here |
| [`linkedin-reach-rules.md`](linkedin-reach-rules.md) | LinkedIn reach rules |
| [`2026-11-24-bandit-application-asserts.md`](2026-11-24-bandit-application-asserts.md) | Reviewed assert Bandit still reports in the GitHub client |
| [`2026-11-25-board-sweep-fixes.md`](2026-11-25-board-sweep-fixes.md) | Executive Board fixes from the 2026-11-25 sweep |
| [`2026-11-25-openrouter-mistral-large-4.md`](2026-11-25-openrouter-mistral-large-4.md) | Replace retired Medium 3 with Mistral Large 4 |
| [`2026-11-25-code-scanning-alerts.md`](2026-11-25-code-scanning-alerts.md) | Clear the open Semgrep alerts on usage-pull logs and fixed HTTPS clients |
| [`2026-11-26-semgrep-category.md`](2026-11-26-semgrep-category.md) | Upload Semgrep to the category the open alerts already use |
| [`2026-11-26-request-id-problem-code.md`](2026-11-26-request-id-problem-code.md) | Reset the request id per invocation and keep only a matching problem code |
| [`2026-11-26-board-alias-wire-cache.md`](2026-11-26-board-alias-wire-cache.md) | Keep the old board paths and header for one deploy, and cache the wire contract |
| [`2026-11-26-drop-board-alias.md`](2026-11-26-drop-board-alias.md) | Remove the board aliases and check the admin SPA uses the API hostname |
| [`2026-11-26-request-id-on-plain-text.md`](2026-11-26-request-id-on-plain-text.md) | Put the request id on newsletter, outreach, and Meta plain-text responses |
| [`2026-11-27-dependabot-batch.md`](2026-11-27-dependabot-batch.md) | Open one pull request for routine Dependabot updates |
| [`2026-12-02-social-publish-approval-gate.md`](2026-12-02-social-publish-approval-gate.md) | Facebook and Instagram posts need the founder's approval |
| [`2026-12-02-brand-creatives-and-grounded-content-plan.md`](2026-12-02-brand-creatives-and-grounded-content-plan.md) | Redraw the social cards on the brand and ground the weekly plan in real listings |
| [`2026-12-02-content-plan-settings-form.md`](2026-12-02-content-plan-settings-form.md) | A Settings card for posts per week, pillars and voice |
| [`2026-12-02-channel-ids-and-keyword-lines.md`](2026-12-02-channel-ids-and-keyword-lines.md) | Keep channel ids on the wire, and a new keyword on its own line |
| [`2026-12-03-finding-alpha-aws-cost-split.md`](2026-12-03-finding-alpha-aws-cost-split.md) | Split Finding Alpha AWS spend out of the LX Software catch-all |
| [`2026-12-03-finding-alpha-statement-book.md`](2026-12-03-finding-alpha-statement-book.md) | Finding Alpha dashboard, expenses, and gains under Siu Tin Dei |
| [`2026-12-03-move-expense-across-projects.md`](2026-12-03-move-expense-across-projects.md) | Move an expense among LX Software, Siu Tin Dei, and Finding Alpha |
| [`2026-12-03-finance-sheet-history.md`](2026-12-03-finance-sheet-history.md) | Keep every version of a House Finance sheet row |
| [`2026-12-03-finance-history-review-fixes.md`](2026-12-03-finance-history-review-fixes.md) | Fix the history review findings on conflicts, duplicates, and paging |
| [`2026-12-03-finance-history-commit-encoding.md`](2026-12-03-finance-history-commit-encoding.md) | Send House Finance sheet saves to DynamoDB once encoded |
| [`2026-12-03-market-watchlist-page-links.md`](2026-12-03-market-watchlist-page-links.md) | Open market page links and highlight change-note words |
| [`2026-12-03-openrouter-missing-choices.md`](2026-12-03-openrouter-missing-choices.md) | Report the provider error when OpenRouter returns no choices |
| [`2026-12-03-pipeline-skip-known-orgs.md`](2026-12-03-pipeline-skip-known-orgs.md) | Skip pipeline duplicates and organisations already in siutindei |
| [`2026-12-03-pipeline-identity-review-fixes.md`](2026-12-03-pipeline-identity-review-fixes.md) | Bound the organisation cache and tighten prospect matching |
| [`2026-12-03-prospect-brand-match.md`](2026-12-03-prospect-brand-match.md) | Match a venue suffix to the ingested organisation |
| [`2026-12-03-pipeline-hide-suppressed.md`](2026-12-03-pipeline-hide-suppressed.md) | Hide suppressed prospects from the Pipeline All view |
| [`2026-12-03-pipeline-neighbour-column.md`](2026-12-03-pipeline-neighbour-column.md) | Neighbourhood column. The table matches a partial district or neighbourhood. The staff list stays an exact district name. |
| [`2026-12-03-messages-tab-fixes.md`](2026-12-03-messages-tab-fixes.md) | White message cards, WhatsApp errors that clear, Instagram last received |
| [`2026-12-03-messages-status-followup.md`](2026-12-03-messages-status-followup.md) | Instagram received time from stored threads, a subscribed Page, and the stuck WhatsApp error |
| [`2026-12-03-cxo-chat-status-chatter.md`](2026-12-03-cxo-chat-status-chatter.md) | Drop the Go / Final / OK / Writing loop from CXO chat |
| [`2026-12-05-reply-language-match.md`](2026-12-05-reply-language-match.md) | Reply in the language of the inbound message |
| [`2026-12-05-reply-language-review-fixes.md`](2026-12-05-reply-language-review-fixes.md) | Mixed Cantonese, quoted mail, and a later message keep the right reply language |
| [`2026-12-05-instagram-media-ready.md`](2026-12-05-instagram-media-ready.md) | Wait until the Instagram container is FINISHED before `media_publish` |
| [`2026-12-05-founder-calendar.md`](2026-12-05-founder-calendar.md) | Founder's calendar tab, board tools, and full-scope key CRUD |
| [`2026-12-06-founder-calendar-review-fixes.md`](2026-12-06-founder-calendar-review-fixes.md) | Calendar review fixes: monthly day, ticks, notes, and the editor |
| [`2026-12-05-stop-unwanted-board-tasks.md`](2026-12-05-stop-unwanted-board-tasks.md) | Stop catalog, review, inbound and qualify tasks the founder has to cancel |
| [`2026-12-05-stop-unwanted-board-tasks-review.md`](2026-12-05-stop-unwanted-board-tasks-review.md) | Fix the review of those stops: digest order, qualify pause, and the ignore box |
| [`2026-12-07-ledger-total-in-category.md`](2026-12-07-ledger-total-in-category.md) | House Finance Income and Expenses total sits in Category |
| [`2026-12-07-linkedin-mandatory-reasoning.md`](2026-12-07-linkedin-mandatory-reasoning.md) | LinkedIn drafts use a low reasoning effort when the model requires it |
| [`2026-12-07-linkedin-reasoning-review.md`](2026-12-07-linkedin-reasoning-review.md) | One model row, a small token headroom, and a shared timeout |
| [`2026-12-07-board-reasoning-policy.md`](2026-12-07-board-reasoning-policy.md) | Board calls turn reasoning off when the model allows it |
| [`2026-12-07-deep-dive-thinking.md`](2026-12-07-deep-dive-thinking.md) | Deep-dive challenge and minutes think inside an 800-token cap |
| [`2026-12-08-whatsapp-channel-content.md`](2026-12-08-whatsapp-channel-content.md) | Thursday List on the WhatsApp Channel, posted by hand |
| [`2026-12-08-board-photo-cards.md`](2026-12-08-board-photo-cards.md) | Photo cards, Instagram carousels and a picture library for the board |
| [`2026-12-08-board-content-guards.md`](2026-12-08-board-content-guards.md) | Photo cards name their catalog places; carousels publish inside the budget |
| [`2026-12-08-messages-history-and-filters.md`](2026-12-08-messages-history-and-filters.md) | Plain WhatsApp history refusal, bold subscribed Page, mail-style channel chips |
| [`2026-12-08-parse-notify-ingested-lines.md`](2026-12-08-parse-notify-ingested-lines.md) | Success parse mail lists the ingested statement lines |
| [`2026-12-09-market-change-competitor-name.md`](2026-12-09-market-change-competitor-name.md) | Name the competitor on market change-note bullets |
| [`2026-12-10-board-that-drives.md`](2026-12-10-board-that-drives.md) | Review of the Executive Board so far, and the programme to make it simpler, quicker and able to set strategy. Phases 1 to 3 are merged. E4 waits for a switch that has been off for two weeks |
| [`2026-12-10-board-phase-1-fixes.md`](2026-12-10-board-phase-1-fixes.md) | Board phase 1: positions, post reach, digest, brief warning, chat traces, listing ids, repeated actions, directory one-liner |
| [`2026-12-10-board-phase-1-review.md`](2026-12-10-board-phase-1-review.md) | Phase 1 review: no automatic boost, plain-text digests, retries that keep the work already done |
| [`2026-12-10-board-meeting-json.md`](2026-12-10-board-meeting-json.md) | Agenda and challenge accept a JSON array or one misnamed list; a bad reply is asked once inside the phase timeout |
| [`2026-12-10-board-minutes-cutoff.md`](2026-12-10-board-minutes-cutoff.md) | A chair reply cut off at its token limit is asked again at 6000 tokens, as compact JSON |
| [`2026-12-10-board-phase-2.md`](2026-12-10-board-phase-2.md) | Stand-up fact sheet and three daily voices, silence defaults, a 600-minute founder week, paused prospect qualification, recorded similar-title drops, lessons with a 48-hour veto, and a headline template that ships off |
| [`2026-12-10-partnerships-target-field.md`](2026-12-10-partnerships-target-field.md) | Settings field for qualified partnerships per week, so the owner can finish that target from the console |
| [`2026-12-11-mail-kit.md`](2026-12-11-mail-kit.md) | Phase 1 mail kit: one renderer for all 38 messages, no live sender changed |
| [`2026-12-11-mail-kit-phase-2.md`](2026-12-11-mail-kit-phase-2.md) | Phase 2: lx-software internal notices, including the CI worker, send through the kit |
| [`2026-12-11-mail-kit-phase-3.md`](2026-12-11-mail-kit-phase-3.md) | Phase 3: lx-software customer mail. Siu Tin Dei and Finding Alpha move in their own repositories. Evolve Sprouts stays out |
| [`2026-12-11-mail-kit-phase-3-review.md`](2026-12-11-mail-kit-phase-3-review.md) | Phase 3 review: one-line board replies, outreach subjects, per-recipient issue progress, confirm copy, security Reply-To |
| [`2026-12-11-board-phase-3-readiness.md`](2026-12-11-board-phase-3-readiness.md) | Review after phase 2: speakers without facts, minutes that fail first time, asks with no answer path, lessons that miss most rejections. Nine fixes, a ten-line gate, and a changed order for phase 3 |
| [`2026-12-11-board-scoreboard.md`](2026-12-11-board-scoreboard.md) | Phase 3 D1: target, actual and pace from the numbers the board can already read. Search rows say they need the Search Console tool |
| [`2026-12-11-board-voice.md`](2026-12-11-board-voice.md) | Phase 3 D7: prompts use the verdict rules. A memo over 250 words fails a test |
| [`2026-12-11-board-drive-now.md`](2026-12-11-board-drive-now.md) | Strategy memory, bet reads, a stored memo with digest mail still default, and Today |
| [`2026-12-14-board-phase-3-rest.md`](2026-12-14-board-phase-3-rest.md) | Monday strategy review, optional memo model, ten-approval ramp, directory personas, six operators |
| [`2026-12-14-board-phase-3-review-fixes.md`](2026-12-14-board-phase-3-review-fixes.md) | Strategy thinking, memo off the HTTP path, decision rights, operators |
| [`2026-12-14-board-phase-3-follow-up.md`](2026-12-14-board-phase-3-follow-up.md) | Decision rights that take effect, listing sweep, strategy headroom, operator tasks |
| [`2026-12-14-board-phase-3-review-round.md`](2026-12-14-board-phase-3-review-round.md) | Staging Do, code-production streak, listing approvals, unchanged edits |
| [`2026-12-14-board-ramp-follow-up.md`](2026-12-14-board-ramp-follow-up.md) | Demotion keeps Ask and Hold, listing expiry, bulk import class, review-page promotions |
| [`2026-12-11-board-memo-mail-kit.md`](2026-12-11-board-memo-mail-kit.md) | Memo mail goes through `board_review_mail`, so `board_memo.py` stays off the mail-kit import list |
| [`2026-12-11-board-search-console.md`](2026-12-11-board-search-console.md) | Phase 3 D5: read-only Search Console clicks and sitemap URLs on the web tool |
| [`2026-12-12-mail-preview-export.md`](2026-12-12-mail-preview-export.md) | Phase 2 of customer mail preview: export staging MIME and a manifest from the kit |
| [`2026-12-12-mail-preview-registry.md`](2026-12-12-mail-preview-registry.md) | Phase 3: preview registry, export script, and the gallery workflow |
| [`2026-12-14-ai-cxo-programme.md`](2026-12-14-ai-cxo-programme.md) | Move the Executive Board to `ai-cxo` and sell it as a product. Entry point: verdict, owner decisions, phases, package index. Planning only |
| [`2026-12-14-ai-cxo-architecture.md`](2026-12-14-ai-cxo-architecture.md) | AI CxO: whether the stack is fit for many boards, and the target architecture |
| [`2026-12-14-ai-cxo-extraction.md`](2026-12-14-ai-cxo-extraction.md) | AI CxO: what moves, how the engine becomes tenant-aware, tenant zero migration, removal from this repository |
| [`2026-12-14-ai-cxo-billing-entitlements.md`](2026-12-14-ai-cxo-billing-entitlements.md) | AI CxO: plans, entitlements, feature flags, credits, Stripe flows, subscription lifecycle |
| [`2026-12-14-ai-cxo-product-surfaces.md`](2026-12-14-ai-cxo-product-surfaces.md) | AI CxO: public site, sign-up, onboarding, console, operator console, product mail, legal |
| [`2026-12-14-ai-cxo-work-packages-1.md`](2026-12-14-ai-cxo-work-packages-1.md) | AI CxO work packages, phases 0 to 3: foundations, lift, tenancy, cutover |
| [`2026-12-14-ai-cxo-work-packages-2.md`](2026-12-14-ai-cxo-work-packages-2.md) | AI CxO work packages, phases 4 to 7: commerce, sales channel, connectors, scale |
| [`2026-12-15-ai-cxo-cost-baseline.md`](2026-12-15-ai-cxo-cost-baseline.md) | F7. Chat, stand-up, and one strategy review from the completion logs. Deep dive, staff task, memo, duty, and global mode stay empty. D6 was answered on 26 December 2026 and recorded in `ai-cxo` |
| [`2026-12-23-ci-brief-and-week-cap.md`](2026-12-23-ci-brief-and-week-cap.md) | Keep the content brief, the week-cap test, and the Pillow audit passing |
| [`2027-01-01-finance-record-history.md`](2027-01-01-finance-record-history.md) | Show a House Finance row's stored versions from the kebab menu |
| [`2027-01-01-finance-history-review-fixes.md`](2027-01-01-finance-history-review-fixes.md) | Fix the Show history review findings on values, labels, focus, and loading |
| [`2027-01-01-allocation-monthly-actions.md`](2027-01-01-allocation-monthly-actions.md) | Allocations kebab applies one monthly amount to the accumulated total |
| [`2027-01-01-allocation-monthly-action-fixes.md`](2027-01-01-allocation-monthly-action-fixes.md) | Confirm, undo, and guard the Allocations monthly actions |
