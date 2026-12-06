# Judgement calls: rules, assistant, user

Plain code produces every number. Judgement calls (which recipe fits, what a column is, how serious a data problem is, which label means normal) all go through one function, `Decider.decide(question, rule_guess)` in `src/tinyml/decide/core.py`.

The order is the PRD's:

1. **Rules.** Built-in rules answer, plus rules learned from repeated corrections. If their confidence is at or above the cut-off for that decision type (`settings.json`, `assistant.cutoffs`), that is the answer.
2. **Jev** (TypeSafe) picks one option with a calibrated confidence, when it is configured (see below).
3. **The LLM.** When Jev is present, the LLM never picks: it only writes one plain follow-up question for the user. Without Jev, the LLM may pick (if `assistant.llm_as_chooser` is on), but its self-reported confidence must clear the cut-off plus `assistant.llm_choice_margin` (default 0.1), because it is not calibrated.
4. **The user** answers: in the web app as a highlighted question or dropdown, on the command line as a prompt.

Assistant calls get no tools: the Claude API is called without any, and Claude Code runs in an empty temporary folder with a `choice_timeout_s` limit. Jev gets one retry on a network error, 429 or 5xx. After three failures in a row, a provider is skipped for five minutes, so one dead service cannot stall a project. Intake runs independent fields together, and asks at most one question, about the field it is least sure of.

An assistant can make a data problem more serious, never less: a `block` set by code stays a `block`.

## Setting up the AI

Endpoints are named by what the user is doing, never by provider. Which AI answers is a setting, shown by `GET /api/ai/status` and `tinyml ai-status`, and logged with every decision.

**Keys** are read from environment variables, or from `~/.tinyml/secrets.toml` (path overridable with `TINYML_SECRETS`). They are never written to `settings.json` and never returned by the API.

```toml
# ~/.tinyml/secrets.toml
TYPESAFE_API_KEY = "..."
ANTHROPIC_API_KEY = "..."
```

**Jev** (the chooser) is on when `assistant.jev_enabled` is true, `jev_base_url` is an `https://` address, `jev_model` is a pinned version such as `jev-1.14` (aliases like `latest` are refused, so the log stays a fair test set), and `TYPESAFE_API_KEY` is set. Only the column summary, the user's sentence, the options and a few past corrections are sent. The request and response field names in `decide/providers/jev.py` are placeholders until TypeSafe's API reference is confirmed.

**The LLM** (the writer) is `assistant.provider`:

- **Ask me** (`off`): no AI at all. Every unsure point becomes a question for you. The product is fully usable this way, as the PRD requires.
- **Claude API** (`anthropic_api`): the official `anthropic` SDK with `ANTHROPIC_API_KEY`. Models are pinned per task in `assistant.anthropic_models` (defaults: `claude-haiku-5-5` for choosing, follow-up questions and explanations, `claude-sonnet-5-5` for package questions). When choosing, a JSON schema limits the answer to the options. A refusal counts as no answer, so you are asked.
- **Claude Code** (`claude_code`): tinyml runs `claude -p "<prompt>" --output-format json` on your machine with your own login. Handy locally, never required.
- **Claude chat** (`claude_chat`): tinyml shows the prompt for you to paste into Claude chat. You paste the JSON answer back, or simply pick an option.

The same setting powers the **Ask** box in the assistant panel. Questions go with a summary of the project (the requirements and the review cards, never raw data); with a built package, Claude Code can also read the unpacked package. With Claude Code, it unpacks the package and lets Claude read it (read-only tools); with Claude chat, you get a ready prompt that includes the report and header.

## The decision log

Every call is logged in the `decisions` table with the decision type, the summary that was sent, the options, the answer and confidence, the source (rules, learned rule, Claude Code, Claude chat or user), the assistant version, any follow-up question, your final choice, and whether the build that followed passed. The log is visible in the app under **Decisions** and with `tinyml decisions`.

The log is put to work in two ways today.

- **Fixed rules.** After the same correction to a *data* decision in three different projects (column role, normal label) with the same fingerprint, the correction becomes a fixed rule (re-checking one dataset several times counts once). A column's fingerprint is its name, type, number of distinct values and whether it always increases; a normal label's fingerprint is its label set. For example, a text column `trip` with few values, corrected to `recording_id`. Decisions read from the user's sentence (recipe, task, connectivity, power, priority) never become rules, because the right answer depends on the words.
- **Examples.** The most similar past corrections are added to the assistant prompt: matched by the user's words for sentence decisions, and by fingerprint for data decisions. Tuning cut-offs per type, and training a small classifier to sit behind `decide()`, can be built on the same table.

## AI endpoints

All are under the **AI** tag in Swagger (`/docs`). Each works with the assistant off.

| Endpoint | What it is for |
|---|---|
| `GET /api/ai/status` | Which chooser and writer are set up, their pinned versions, whether each key is present (never the key), and whether a provider is paused after failures. |
| `GET /api/decisions` | The decision log. |
| `PATCH /api/decisions/{id}` | You pick an option. It is recorded and carried into the project's requirements or column roles, so the log and the project agree. |
| `POST /api/decisions/{id}/reply` | You answer a follow-up question in your own words. Keyword rules read it first, then Jev (or the LLM when it may choose). When sure, the choice is applied with source `user_reply`; otherwise the options come back. Replies read by an assistant never become fixed rules. |
| `POST /api/projects/{id}/datasets/issues/{code}/explain` | The LLM explains one data problem from the latest upload, using only the problem's message and the facts code computed. Cached. Any number it adds is listed in `unverified_numbers`. |
| `POST /api/projects/{id}/ask` | A question about the project or a package. Answered by whichever writer is set (Claude API, Gemini, Claude Code), or returned as a prompt for Claude chat. Any number not in the context sent is listed in `unverified_numbers`. |
| `GET /api/decisions/stats` | How decisions were settled and how often people overruled the pick, by decision type, by who picked, and by month, plus counts, failures and latency of the other assistant calls. |
| `POST /api/decisions/eval` | Replays decisions people settled themselves through Jev (`target: "jev"`) or the LLM (`"llm"`) and scores its picks, including how often it is right when sure enough to decide alone. One paid call per case, at most 200. Run it before changing a pinned version. |
| `GET /api/learned-rules` | The fixed rules learned from corrections. |

Calls outside `decide()` (reply, explain, ask, eval) are logged in the `ai_calls` table with kind, provider, model, success and latency, never with the prompt or answer text.

## Finishing the Jev client

When TypeSafe's API reference is in hand, adjust only `CHOOSE_PATH`, `_to_request` and `_from_response` in `decide/providers/jev.py`, and the fake responses in `tests/unit/test_ai_providers.py`.
