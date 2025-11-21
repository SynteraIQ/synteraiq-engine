SynteraIQ Prompt Registry

1. Purpose

The Prompt Registry is the central system for managing all LLM prompts used by:

Platform Agent

Assistant Agents

Tool-specific prompts

Domain reasoning templates

Guardrails and constraints

System/Persona prompts

Few-shot examples

Multi-turn instruction sequences

The registry provides:

Versioning & rollback

Multi-tenant overrides

Assistant-level prompt profiles

Structured referencing from assistant manifests

A/B testing & staged rollout

Auditability & diff history

Tool-aware prompt generation

Prompt inheritance & composition

Agents never embed prompts in code.
They reference prompts by id.
This makes SynteraIQ configurable, governable, and safe for enterprise use.

2. Prompt Types
2.1 System Prompts

Long-form instructions establishing the role, domain rules, voice, and behavioral constraints of the agent.

Examples:

CapEx Assistant persona

HR Knowledge Assistant persona

Platform Agent meta-reasoning persona

Safety guardrails

2.2 Tool Instruction Prompts

Used during the tool-selection and tool-reasoning phase:

tool descriptions

when to use which tool

how to construct arguments

input/output schema interpretation

multi-tool composite flows

2.3 User-Facing Output Prompts

Formatting instructions for final responses:

tone

professional style

summarization rules

table formatting

S3 attachment extraction style

2.4 Guardrail Prompts

Safety & compliance constraints:

PII handling

financial thresholds (CapEx)

cross-tenant rules

privacy redaction

escalation instructions

2.5 Few-Shot Examples

Reusable example sets:

“how to evaluate ROI from free-form documents”

“how to summarize HR responses while removing sensitive content”

“how to map internal acronyms”

3. Data Model

A prompt entry supports:

unique ID

category

content (markdown)

versioning

metadata

assistant overrides

tenant overrides

3.1 Prompt Schema
{
  "id": "capex.system.v1",
  "name": "CapEx System Prompt",
  "type": "system",
  "content": "You are the CapEx Assistant for …",
  "metadata": {
    "owner": "finance",
    "tags": ["capex", "persona"],
    "created_at": "2025-01-10T12:00:00Z"
  },

  "version": {
    "number": "1.0.0",
    "created_by": "admin",
    "notes": "Initial CapEx persona profile"
  },

  "inherits": [],

  "overrides": {
    "assistants": {
      "capex-advanced": "capex.system.v1.advanced"
    },
    "tenants": {
      "tenantXYZ": "capex.system.v1.xyz"
    }
  }
}

4. Prompt Composition

SynteraIQ uses compositional prompts, not monolithic ones.

Example for CapEx system prompt composition:

capex.system.base
    + capex.domain.rules
    + capex.tool_instructions
    + capex.output_guidelines
    + guardrails.finance
    + guardrails.privacy


The runtime composes these automatically at execution time based on:

assistant manifest

tenant policies

tool availability

override configuration

This enables:

consistent behavior across assistants

centralized enforcement of rules

override flexibility

testable/stable prompt sets

5. Prompt Profiles (per Assistant)

Each assistant has a prompt profile, defined in its manifest.

Example:

"prompt_profile": {
  "system_prompt_id": "capex.system.v2",
  "tool_prompt_ids": [
    "capex.tool-usage.v1",
    "temporal.workflow-tooling.v1"
  ],
  "output_prompt_id": "capex.output.v1",
  "injection_order": [
     "system",
     "domain",
     "tools",
     "guardrails",
     "output_format"
  ]
}


The runtime loads these prompts, composes them, and feeds them to the LLM.

6. Versioning & Rollback

Every prompt supports versioning:

semantic versioning (1.0.0, 1.1.0, etc.)

diff history

rollback

staged rollout for tenants or % traffic

6.1 Version metadata
"version": {
  "number": "2.3.1",
  "created_at": "2025-03-02T09:00:00Z",
  "created_by": "platform-agent",
  "notes": "Updated ROI reasoning instructions"
}

6.2 Prompt diffs

Diffs are stored and viewable in:

database

console

MLflow experiments

7. A/B Testing

The registry supports A/B testing:

multiple versions of same prompt id

traffic split per:

% users

% sessions

tenant

assistant

Example:

"A/B": {
  "enabled": true,
  "experiments": [
    {
      "version": "capex.system.v2",
      "weight": 0.7
    },
    {
      "version": "capex.system.v3",
      "weight": 0.3
    }
  ]
}


MLflow automatically stores:

success/fail metrics

tool usage differences

hallucination rate

speed/cost per version

8. Multi-Tenant Overrides

Tenants can override:

system prompts

output style

tool usage instructions

guardrails

Examples:

8.1 Tenant override
"overrides": {
  "tenants": {
    "tenantA": "capex.system.v1.for-tenantA"
  }
}

8.2 Assistant override
"overrides": {
  "assistants": {
    "capex-basic": "capex.system.v1.lite"
  }
}

8.3 Combined logic

Resolution priority:

tenant override
assistant override
default profile
fallback version

9. Integration with Tool Registry

Prompt Registry interacts with the Tool Registry in multiple ways:

9.1 Tool descriptions included in prompts

System prompt includes tool descriptions dynamically:

You have access to the following tools:
- capex.list_pending: Lists pending CapEx proposals.
- capex.calculate_roi: Computes ROI using attachments.


These entries are pulled from Tool Registry.

9.2 Tool prompts generated automatically

The Prompt Registry can auto-generate:

tool usage instructions

argument construction examples

input/output schema summaries

From Tool Registry metadata.

9.3 Deprecation tracking

If a tool is deprecated:

prompt entries referencing it are flagged

platform agent can recommend prompt updates

10. Prompt Lifecycle
10.1 Add or Update Prompt

Steps:

Create prompt .json or .md file.

Validate schema.

Register in Prompt Registry.

Optional:

link tool ids

attach metadata/tags

define overrides or inheritance

Publish.

Platform Agent triggers:

semantic analysis,

tool reasoning improvements,

regression detection.

10.2 Rollback

Select previous version.

Runtime automatically switches pointers.

Agent behavior returns to earlier state.

10.3 Retiring Prompts

Mark version as "deprecated": true.

Provide replacement.

Block usage after grace period.

11. Safety & Guardrails

Guardrails appear as prompt components:

PII removal rules

Financial threshold escalation

HR confidentiality rules

Tenant isolation

Prohibited actions (“never modify…”)

They are injected automatically during composition.

Guardrails can be:

global,

domain-specific,

tenant-specific.

12. Storage Format

Directory example:

prompt-registry/
  system/
    capex.system.v1.json
    capex.system.v2.json
  tools/
    capex.tool-usage.v1.json
    hr.tool-usage.v1.json
  guardrails/
    guardrails.finance.v1.json
    guardrails.privacy.v1.json
  output/
    capex.output.v1.json
  examples/
    capex.few-shot.v1.json
  metadata/
    index.json
    history.json


All prompt files should be:

JSON (.json)

or Markdown body (content.md)

Referenced by the same prompt id.

13. Future Enhancements
13.1 AI-assisted prompt authoring

Platform Agent can:

suggest new prompts

analyze performance

rewrite prompts automatically

adapt prompts to new tools

13.2 Prompt Graph

Showing dependencies:

capex.system → (domain rules, tools, guardrails, output)

13.3 Tool-based dynamic prompt injection

Injecting tool-specific instructions only when:

tool is available to assistant

tool is selected for use

tenant has permission

13.4 Prompt Linting

Validate:

clarity

harmful language

hallucination triggers

unused examples

14. Summary

The Prompt Registry gives SynteraIQ:

Consistent agent behavior

Versioned, testable prompts

Full governance & change tracking

Multi-tenant override mechanisms

Automated tool reasoning instructions

Seamless integration with Tool Registry

Composable prompt profiles per assistant

Foundation for future A/B optimizations
