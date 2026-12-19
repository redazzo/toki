---
kind: reference
status: current
updated: 2026-12-20
owns: [design-principles]
---

# Design principles

The broad approaches that guide how toki is thought about, designed and built. They sit
above the [spec](./specifications/toki-diff-driven-similar-function-detection.md)'s
requirements and the [ADRs](./decisions/README.md): a requirement or a decision is how a
principle plays out in one place, and the problems a principle has to deal with (a noisy
score, a slow model call) belong there, not here.

The principles were drawn on 2026-12-06 from the design, the decisions and the results so
far, rather than written up front.

## Categories

- **Overarching:** applies to everything below.
- **Method:** how toki is built, what gets into it, and when it is trusted.
- **Aim:** what the tool is for, and which trade-off it takes.
- **Structure:** how the solution divides the job.
- **Qualities:** properties the finished solution must have.

## The principles

| Category | Principle | What it means | Why it is a good principle |
|---|---|---|---|
| **Overarching** | Simplicity | Prefer the simplest thing that does the job, in what is built, how it is structured and how it is used. | Simple things are easier to use, maintain, test and explain. Fewer parts leave fewer places for faults to hide, and fewer steps leave fewer ways for a user to go wrong. |
| **Method** | Evidence over assumption | Choices are made by measurement, with the rule set before the run. | Intuition about models and thresholds is often wrong. Measuring first catches that before it is built in. |
| | Earn trust before autonomy | The tool advises until its precision is measured. | A wrong automated change is costly, and lost trust is hard to win back. Trust that rests on measurement can be extended safely. |
| **Aim** | Precision before recall | A wrong finding costs more than a missed one. | A miss leaves things as they were, while a wrong finding that is acted on does damage. People also stop listening to a tool that is often wrong. |
| | Correct at the cheapest point | Catch a problem when undoing it costs least. | A problem costs more to fix the longer it stays, as other work comes to depend on it. |
| **Structure** | Separate fact from judgement | Prove, compute or declare what can be known; judge only what cannot. | Facts are cheap, certain and checkable; judgement is costly and fallible. Kept apart, each can be trusted for what it is. |
| | Judgement where the context is | A decision belongs to whoever can see enough to make it. | A decision made without the needed information is a guess. The final say should rest with whoever bears the result. |
| | Cheapest means first | Spend the costly resource last, and bound it. | Cost stays in proportion to what is worth a closer look. That makes the tool affordable to run often. |
| **Qualities** | Repeatable and traceable | The same input gives the same answer, and every answer can be traced to its cause. | Without it a result cannot be checked, compared or debugged, and a change in output cannot be traced to its cause. |
| | Never in the way | The tool's failure or slowness must not cost its caller. | A tool that blocks or slows the main work gets switched off. An advisory tool should cost nothing when it fails. |
| | No new exposure by default | With its shipped settings the tool sends the code to no one. It sends code elsewhere only where the person running it has named, and it says where before it sends. | It removes the main reason not to adopt the tool: a duplication check is not worth a confidentiality risk. The person who chooses a hosted service makes that choice knowingly, and sees where code goes. |

## Using them

- **In a design or a decision**, name the principles a choice serves, and say so when it
  departs from one, with the reason.
- **When two principles pull apart**, the choice is a decision for the user, recorded where
  the choice is (an ADR, or the record of the work).
- **To change a principle**, correct this page in place like any reference doc and bump
  `updated:`, once the user has agreed to the change.
