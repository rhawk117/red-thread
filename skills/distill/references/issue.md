# Lens: issue

Reader: maintainers on GitHub. They do not have the case file, so the issue has to stand without it.

Sections the script writes: Summary, Findings (the `known` findings), Open questions, Ruled out, Next steps, References (the `resource` findings), How to read. Budget: 80 lines.

## Choosing

- `title`: the problem or the proposed change in 70 characters or fewer.
- `goal`: two or three sentences: what is wrong or proposed, and who it affects.
- `include`: the findings that show the problem, the open questions a maintainer can answer, the next steps, and the references worth a click. Leave out how the investigation went.
- `blocking`: leave it out unless an open question blocks the work.

## Checklist

- A maintainer can open each citation. A `path:line` is read at the commit named in the line under the title. The command of an experiment names a script under `.red-thread/`, which maintainers do not have: say in `goal`, in one more sentence, what the script did, so that they can repeat it.
- Nothing private is in it: internal hosts, customer names, anything the owner would not post. The script redacts secret patterns only.
- The first line is the title as a heading. Leave it out of the body when you create the issue.

## Delivering

Creating an issue is public and hard to take back. Write the owner a message before you open the dialog, with the path of the exported file and what the issue will say in two or three sentences. Then ask with AskUserQuestion, naming the repository, the title and any labels. Take TITLE from the first line of the exported file, where a secret the script knows is already replaced. Then:

```sh
tail -n +3 CASE/out/issue.md | gh issue create --title 'TITLE' --body-file -
```

Write an apostrophe in the title as `'\''`.

Afterwards record the issue link as a `resource` finding, so the case points at where the work went.
