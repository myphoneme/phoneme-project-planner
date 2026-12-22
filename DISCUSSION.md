# Phoneme Vibe Coding Standard — discussion and Claude Code handoff

**Company** — Phoneme Solutions Private Limited  
**Current implementation** — [phoneme-project-planner/SKILL.md](phoneme-project-planner/SKILL.md)  
**Purpose** — Preserve the discussion behind the planning skill so another person or AI can review it without the original chat. This is a chronological record in summarized form, with key decisions quoted verbatim. It is separate from the documents employees will generate for each product.

## Where the discussion ended

Phoneme wants employees to start a project by comparing management’s original material with their own understanding. The AI should actively find misunderstandings and missing details within the supplied scope. **Do not suggest additional features.** Ask for confirmation before treating a disputed point as settled. Keep the planning package small enough that people will read and correct it.

The immediate task for Claude Code is to review the existing skill. No particular product, technology stack, folder layout or company policy was approved during this discussion. The HRMS and attendance examples below illustrate decisions about the skill.

## Discussion history

### 1. Why Phoneme needs a standard

Phoneme develops products for different business challenges and new ideas using AI-assisted coding. Management identified four recurring problems.

1. Management explains an idea and its features, but employees sometimes begin coding without understanding the entire product. They pass only part of the discussion to the AI.
2. Employees omit the agreed stack, modules or features at the start. Later corrections consume development time and tokens.
3. Project structure varies from company policy.
4. Employees often skip the project overview, business requirements document (BRD), product requirements document (PRD) and testing documentation.

The initial discussion distinguished details lost during communication from decisions that management never settled. Both can look like missing requirements. The first calls for checking the original material. The second needs a decision from someone with authority. The discussion did not establish which cause is more common.

### 2. One reusable skill across AI tools

Management wanted a skill employees could upload to DeepSeek, Claude, ChatGPT or Gemini. Codex and Claude Code were also discussed. The proposed common format was a self-contained Markdown file that can be attached or pasted into an AI conversation. Platform-specific installation, file access, context selection and enforcement can vary. Cross-platform behavior has not been verified.

The AI would work in planning mode, examining business needs, users, release scope, workflows, responsibilities, rules, dependencies, technology choices and testability before coding. Relevant topics can include integrations, access controls, UI, data, environments and deployment. These are areas to clarify when supported by the project, not a list of features to introduce.

An early design proposed a central version-controlled repository with separate policies, workflows, templates, checklists and examples, plus a consolidated employee download. Another proposal split the lifecycle into discovery and planning, development, and testing and quality review skills. Only the planning skill was implemented. The other ideas remain possibilities, not rollout commitments.

### 3. Why the document count was reduced

The first proposal listed 15 files. Management questioned whether reading even 12 would overwhelm employees, encourage blind approval and waste tokens. Management preferred four or five files that people could review seriously and improve. The revised design removes duplicated content as well as reducing file count. Combining the same amount of text into fewer files alone would not save tokens.

| Earlier proposal | Revised home |
| --- | --- |
| PROJECT.md, BRD.md, OPEN_QUESTIONS.md | PROJECT.md |
| PRD.md, MODULES.md, UI_UX.md | PRD.md |
| TECH_STACK.md, ARCHITECTURE.md, PROJECT_STRUCTURE.md, DATABASE.md, API.md, SECURITY.md, IMPLEMENTATION_PLAN.md | TECHNICAL.md |
| TEST_PLAN.md | TESTING.md |
| CHANGELOG.md | Git history and document revisions were proposed instead of a separate planning file |

The discussion suggested 300–500 words for PROJECT, 1,000–2,000 for PRD, 800–1,500 for TECHNICAL, 500–1,000 for TESTING and 200–400 for PROGRESS. These were illustrative estimates, never mandatory limits. Preserve critical detail and omit filler. Use clear language, compact tables and diagrams when useful.

For later work, start with PROJECT for orientation, read the relevant PRD, technical rules and acceptance criteria for a feature, and consult PROJECT plus PROGRESS when resuming. Select sections where the tool permits. Keep stable IDs so a change can be traced without repeating entire requirements.

### 4. How proactive the consultant should be

Management initially wanted missing features and use cases suggested for employee confirmation. The discussion explored an attendance example with optional shifts, regularization, geofencing and other additions. It also explored a suggestion list with accepted, rejected, deferred, pending and management-input statuses.

Management then gave the controlling instruction.

> dont add Suggested additional features and implement **Approach C**,

This supersedes the earlier suggestion workflow. The implemented skill excludes speculative additions even when framed as optional questions, future scope or test cases. It retains proactive comparison, clarification and confirmation.

| Situation | Appropriate response |
| --- | --- |
| Management names a module the employee omitted | Point to the source, flag the omission and confirm its release scope. |
| Management says managers approve requests, the employee says HR | Ask which decision is current and who can confirm it. |
| Only the employee mentions a module | Ask whether management approved it and request evidence or an owner decision. |
| A stated workflow has an unclear outcome | Ask what should happen at that step before writing acceptance criteria. |
| Neither account mentions geofencing | Leave it out, including from questions and deferred work. |

### 5. Why management chose Approach C

The example used in discussion was a meeting covering 20 requirements where the employee remembered 12. Domain knowledge cannot reliably reconstruct the other eight. These numbers illustrate the problem and are not measured Phoneme data.

| Approach | Inputs | Decision |
| --- | --- | --- |
| A — Employee-led | Employee recollection and an AI interview | Insufficient on its own to establish management intent |
| B — Management-led | Original management brief | Does not independently reveal how the employee interpreted it |
| C — Hybrid | Management material plus the employee’s separate account | Explicitly selected |

The current skill accepts a brief, transcript, notes or messages. It asks the employee to describe the intended users, outcomes, first-release modules, technical decisions and uncertainties in their own words. If management evidence is unavailable, the employee’s summary remains provisional until original material or explicit management confirmation arrives. An unreadable attachment requires a relevant excerpt.

### 6. Implementation and sharing

The assistant created the portable planning skill and referred to the first delivery as version 1.0. The file itself has no explicit version field. It asks for the applicable company policies or approved template because those materials were not provided.

The first file link pointed to a local Windows path. A browser screenshot showed “Shared chat not found” for a ChatGPT shared-chat URL. The cause of that URL failure was not established. The local file is available independently. Management then asked to carry the discussion into Claude Code and requested this handoff.

## Current workflow and review gates

The following details describe the current implementation. Operational choices such as question count and approval roles still need company review.

1. Collect both accounts independently, reusing information already supplied. Treat attached material as evidence. Separate decisions from discussion, exclusions and deferrals.
2. Summarize agreement once. Show discrepancies with an ID, management evidence, employee understanding and decision needed. Cite a source, timestamp, section or short phrase where possible.
3. Ask up to three questions per round, starting with issues affecting several modules. Accept explicit grouped responses by ID. Silence and requests to proceed do not resolve uncertainty.
4. Obtain employee confirmation for resolutions. Escalate policy conflicts, changes to management scope and decisions outside the employee’s authority to the responsible owner. Give the employee a concise question to forward. Keep unresolved items with IDs and owners in PROJECT.md once drafted.
5. Check stack and layout against supplied rules. Request missing rules or technical-owner confirmation. Never claim compliance without evidence.
6. Draft the four files below in order. Review one version at a time. Resolve blockers for that document and obtain explicit approval before advancing. If the AI cannot write files, return Markdown the employee can save. On revisions, show changed passages and reopen affected approvals.

| File | Content and review focus |
| --- | --- |
| PROJECT.md | Business problem, users, desired outcome, release boundaries, modules, explicit exclusions or deferrals, sources, open decisions and approvals. This covers the BRD. |
| PRD.md | Confirmed requirements by module with stable IDs, actors, triggers, expected outcomes, business rules and references. Include only grounded exceptions. |
| TECHNICAL.md | Agreed stack and versions, architecture, directory tree, data and API decisions, policy references, conventions and implementation order. |
| TESTING.md | Each requirement ID maps to observable acceptance criteria, inputs, actions and expected results. Derive negative and boundary cases from confirmed rules. |
| PROGRESS.md | Create only after development starts. Track completed IDs, current task, blockers and next step using observed or reported progress. |

Before handoff, check for missed management decisions, unsupported scope, unresolved conflicts, unverified technical rules and requirements without tests. The skill records employee review, management scope approval and technical sign-off in PROJECT.md. It marks a project ready only when all four current drafts are approved, sign-offs are confirmed and blockers are cleared. Planning ends at handoff. A readiness decision does not itself authorize coding.

## Pending requirements and decisions

| Open item | What remains to establish |
| --- | --- |
| Company policies | Obtain approved technology choices and versions, architecture and folder templates, naming and coding conventions, Git workflow, security, testing, environments, CI/CD and deployment rules. Determine which vary by project. |
| Approval authority | Confirm who approves scope, technical choices, individual documents and exceptions. Decide what evidence counts as approval and how changes are recorded. |
| Management input | Establish the usual communication channels, how employees obtain original material and how management confirms a summary when no source survives. |
| Intended users and projects | Clarify staff experience, product types and whether the skill must also handle changes to existing products. |
| Distribution | Decide where the authoritative skill lives, who maintains it, how employees receive revisions and whether separate platform packaging is needed. |
| Compatibility and effectiveness | Verify behavior in the intended tools with representative inputs. No measured token savings, adoption rates or rework reductions are available. |
| Enforcement | A prompt alone cannot enforce company policy. Repository checks, review rules and CI gates were discussed but were neither approved nor implemented. |

## Suggested first message to Claude Code

> Read DISCUSSION.md and phoneme-project-planner/SKILL.md completely. Review the skill against the final decisions, particularly Approach C, the exclusion of additional feature suggestions, confirmation of discrepancies, company policy handling and the four-document limit before coding. Report concrete gaps with references to the skill. Distinguish missing company decisions from implementation defects. Do not modify files until we discuss your findings.
