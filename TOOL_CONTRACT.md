# Tool Contract

This project treats code review as coordinated tool use.

The coordinator owns the run. Humans and agents are tools with different strengths, and every tool should receive a bounded request, a clear input, and a structured output.

## Human Tool

Use the human for judgment that benefits from context, taste, priorities, or authority.

Good human calls are small and answerable:

- Choose the next product direction.
- Decide whether agents may propose patches or only review.
- Calibrate severity when a finding is technically real but strategically minor.
- Resolve conflicts between reviewer perspectives.
- Approve publishing, pushing, or merging.

Avoid asking the human to do bulk diff reading unless that is the point of the run. The coordinator should package the question so the human can answer with leverage.


## Human Comments

Preferred human comments live in the GitHub PR UI. The coordinator imports those comments into the active round as `github_comments.md` so agents can use them as context without scraping the browser.

Local `human.md` files are still created for notes that should not be posted to GitHub or for offline runs.

## Agent Tools

Use agents for focused, parallel work. Each agent gets one lens and one output schema.

Good agent calls include:

- A narrow reviewer role.
- The exact diff or branch to inspect.
- The severity scale.
- The required JSON response schema.
- A request for concrete file and line references.

Agents do not own truth. They emit observations. The coordinator merges, deduplicates, challenges, and decides what becomes the final review.

## Branch Policy

Review-only agents do not need branches. They need the diff and enough repo context to reason well.

Patch-producing agents get isolated branches:

```text
agent-review/<run-id>/<agent-name>
```

A coordinator may later synthesize compatible patches into:

```text
agent-review/<run-id>/synthesis
```

The synthesis branch is the only branch intended for human merge review.

## GitHub Publishing

The final output of each round should go back to GitHub. The first publishing target is a single PR conversation comment per round, updated in place with an invisible marker. Inline comments are a later layer because they require diff position mapping and tighter validation.

## Output Quality Bar

Every finding should answer four questions:

- What is wrong?
- Where is it?
- Why does it matter?
- What would make it better?

Findings without a concrete failure mode, location, or action should stay in the reviewer summary instead of becoming inline review comments.


