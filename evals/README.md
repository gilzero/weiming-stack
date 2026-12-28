# Skill evaluations

Run `make evaluations` in the source checkout. Run `make qc` for packaging, project export and installation tests too.

- The AR, mixed reality and visionOS suites exercise scanners, API availability, USDZ handling, sample compilation and failure cases. Python processes run separately because the original suites import modules with overlapping names. Apple SDK and USD tool tests run when the tools are available. Linux runs the portable subset.
- `uv run python evals/check.py` verifies HIG page references, shared guidance, paired scripts, CSS tokens, contrast and the alignment between prompts and grading rules.
- The Bun suites run fold audits, Mini Program handler tests and App Store placement recovery against synthetic media and a simulated API. FFmpeg and ffprobe must be on PATH.
- The six restored prompt suites and the two release suites are manual scenarios. Choose a case in `evals/<skill>/evals.json`, copy only its input files to a temporary workspace and provide the prompt to the skill. Evaluate the response against the listed assertions. Grade release scenarios offline using recorded or fictitious status data. Never upload, sign, submit or publish from an evaluation.

Automated checks validate the scenario structure and fixture paths. They do not claim an agent passed a manual scenario. Do not commit run transcripts or generated workspaces.
