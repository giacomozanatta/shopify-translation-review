# Tasks: Optional meaning check with a language model

Tests come first in each part and are seen failing. No test calls a model.

## Part 1: Check, command and evaluation (first pull request)

- [x] T001 [US1] `tests/ai/test_findings.py`: different facts, equal amounts in other units, dropped quotes, facts on one side, verdict levels, highlights across tags
- [x] T002 [US1] `tests/ai/test_model.py`: the command line, its environment and folder; time limit, failure, missing or malformed answer, missing command
- [x] T003 [US1] `tests/ai/test_instructions.py`: no language is named; the rule about product text is there; a changed text needs a new version
- [x] T004 [US3] `tests/ai/test_results.py` and `tests/ai/test_check.py`: saved rows, the newest answer counts, a failure hides nothing; two calls at a time, stop, three failures in a row
- [x] T005 [US2] `tests/ai/test_scoring.py`: caught, missed, false alarm, not run, kept apart
- [x] T006 [US1] [US3] `tests/test_ai_commands.py` and `tests/test_web.py`: `serve --ai`, `ai-check`, `evaluate --ai`; the page with and without results
- [x] T007 `src/translation_review/ai/`, `review.py`, `checks/warnings.py`
- [x] T008 `cli.py`, `web/app.py` and `templates/page.html`: saved results on the page
- [x] T009 [US2] `sample_data/ai_cases.json`: wrong words of the sample errors, invented cases, some kept apart
- [x] T010 [US2] Try the instructions on the cases that are not kept apart (no change was needed), then run `evaluate --ai` once and put the numbers in the README
- [ ] T011 Stop: the project owner reads the numbers and decides on part 2

## Part 2: Page (second pull request)

- [ ] T012 [US1] "Check with Claude" on each item
- [ ] T013 [US3] "Check all": confirmation, progress, stop
- [ ] T014 [US1] Recorded results in the demo
- [ ] T015 README, `quickstart.md` walked through, screenshots for the project owner
