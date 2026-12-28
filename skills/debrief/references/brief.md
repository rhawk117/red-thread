# Lens: brief

Reader: a planning session that has not seen this work. It may be an agent without this plugin, or a person reading it inside an issue. From the brief and the lines it cites, the reader should be able to write an implementation plan.

Sections the script writes: Goal, Decided, Constraints (the `known` findings), Ruled out, Open, Pointers, How to read. Budget: 60 lines. A `next`, `hypothesis` or `resource` finding has no section here, and export refuses a selection that names one. The planner works out the change itself, so a fix the case recorded as `next` stays in the case file: tell the owner so, or export the handoff, which shows it.

## Choosing

- `goal`: one or two sentences in terms of the decision the planner has to make. A finding you name here is in plain words with its finding id, and it also stands below with its citation. When you leave open findings out, add a sentence with their number and that they are in the case file.
- `include`: the knowns that bound the design, most constraining first, about twelve at most. Then every `ruled_out` finding a planner would otherwise chase, and each `open` finding whose answer could change the plan. Leave out a known that only helped find the answer.
- `blocking`: the open findings planning cannot proceed without. If there are none, send an empty list so each open finding is labelled not blocking.

## Checklist

- A planner could start from this page without the conversation.
- The result of the investigation appears under Decided. If it does not, the owner has not accepted a conclusion yet: go back to the gate in investigate instead of writing the conclusion into the goal.
- Nothing in Goal claims more than the findings below it.
- No finding is flagged as a lead, as a changed citation or as resting on a retired finding without the owner knowing.

## Delivering

Give the owner the path, and tell them how many open findings you left out. The next session starts by reading that file, then opens the citations it needs.
