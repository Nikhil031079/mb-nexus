# AI Strategy

**Version:** 1.0.0
**Status:** Approved
**Last Updated:** 2026-07-25

---

## Overview

AI is not a feature of MB Nexus. It is a layer that permeates the entire system. Every module can use AI capabilities, every workflow can be AI-assisted, and every decision can be AI-informed. But AI is always a suggestion engine, never an autonomous actor.

This document defines the AI architecture, roles, memory systems, and orchestration strategy.

---

## AI Architecture

### Layer Position

The AI Layer is a peer to the Core Layer, not a sublayer of it. It receives requests from modules and the Core Layer, processes them through model inference, and returns results.

```
Module Layer → AI Layer → Model Inference → Module Layer
     ↑                                              ↓
Core Layer (orchestration, logging)         Business data (approved by user)
```

### Components

| Component | Responsibility |
|-----------|---------------|
| Model Manager | Load, switch, and monitor AI models |
| Prompt Engine | Template management, variable injection, versioning |
| Memory System | Conversation history, context persistence, knowledge retrieval |
| Agent Orchestrator | Multi-agent coordination, task delegation |
| Response Pipeline | Input processing, inference, output formatting, safety checks |
| Feedback Loop | Track AI accuracy, improve prompts over time |

### Model Strategy

MB Nexus supports two model tiers:

#### Local Models (Ollama)

- **When:** Default for self-hosted deployments
- **Models:** Llama 3, Mistral, Phi, or task-specific fine-tuned models
- **Advantage:** No data leaves the business network; free; no API rate limits
- **Limitation:** Slower inference; limited model capability on consumer hardware

#### Remote Models (API)

- **When:** When local models are insufficient, or for SaaS deployments
- **Models:** Claude, GPT-4, or equivalent
- **Advantage:** Higher capability; faster inference; no local hardware required
- **Limitation:** Data leaves the business network; costs money; rate limits apply

#### Model Selection

The system selects models based on:

1. **Tenant configuration** - Tenant specifies preferred model provider
2. **Capability requirements** - Complex tasks may require remote models
3. **Availability** - If local model is down, fall back to remote (if configured)
4. **Cost** - Local models are preferred for high-volume, low-complexity tasks

---

## AI Roles

### Architect AI

**Purpose:** Assist with system design and architecture decisions.

| Aspect | Detail |
|--------|--------|
| Runs when | Sprint planning, architecture reviews, major refactors |
| Input | Current system state, requirements, constraints |
| Output | Architecture suggestions, risk analysis, trade-off evaluation |
| Trust level | Advisory only; human makes all final decisions |
| Model | Remote (requires deep reasoning capability) |

### Builder AI

**Purpose:** Assist with code generation and implementation.

| Aspect | Detail |
|--------|--------|
| Runs when | During development, code generation, refactoring |
| Input | Code context, requirements, coding standards |
| Output | Code suggestions, implementation plans, test cases |
| Trust level | All output reviewed before commit |
| Model | Remote or local (task-dependent) |

### Reviewer AI

**Purpose:** Code review, security analysis, quality checks.

| Aspect | Detail |
|--------|--------|
| Runs when | Pre-commit, pre-merge, scheduled security scans |
| Input | Code diff, coding standards, security rules |
| Output | Review comments, security findings, quality metrics |
| Trust level | Advisory; human reviewer decides what to act on |
| Model | Remote (requires nuanced understanding) |

### Support AI

**Purpose:** Help users accomplish tasks within the system.

| Aspect | Detail |
|--------|--------|
| Runs when | User requests assistance |
| Input | User query, current context, module data |
| Output | Step-by-step guidance, data entry assistance, workflow automation |
| Trust level | Suggestions only; user confirms all actions |
| Model | Local preferred (data stays on-premises) |

### Marketing AI

**Purpose:** Content generation, campaign management, market analysis.

| Aspect | Detail |
|--------|--------|
| Runs when | On-demand for marketing workflows |
| Input | Business context, audience data, campaign goals |
| Output | Content drafts, campaign plans, performance analysis |
| Trust level | All content reviewed before publishing |
| Model | Remote (requires creative capability) |

### Business Analyst AI

**Purpose:** Data analysis, reporting, insights generation.

| Aspect | Detail |
|--------|--------|
| Runs when | Scheduled reports, on-demand analysis |
| Input | Module data, historical trends, business KPIs |
| Output | Insights, trend analysis, anomaly detection, forecasts |
| Trust level | Insights presented for human review; auto-reports clearly marked as AI-generated |
| Model | Local or remote (task-dependent) |

---

## Memory System

### Types of Memory

| Memory Type | Purpose | Storage | Retention |
|-------------|---------|---------|-----------|
| Conversation | Per-user chat history | Redis + PostgreSQL | Configurable (default: 30 days) |
| Context | Current session state | Redis | Session duration |
| Knowledge | Business-specific facts | PostgreSQL | Indefinite |
| Procedural | How to perform tasks | Prompt templates | Version-controlled |
| Episodic | Past interactions and outcomes | PostgreSQL | 90 days |

### Conversation Memory

Each user's AI conversation is stored and retrievable:

```python
{
    "user_id": 123,
    "session_id": "abc-def-ghi",
    "messages": [
        {"role": "user", "content": "Show me this month's invoices"},
        {"role": "assistant", "content": "You have 12 invoices this month totaling..."},
    ],
    "context": {
        "current_module": "finance",
        "current_page": "invoices",
        "filters": {"month": "2026-07"},
    }
}
```

### Knowledge Memory

The system learns business-specific facts over time:

- Vendor names and categories
- Customer preferences and patterns
- Tax rules and regulations
- Business terminology and abbreviations
- Common workflows and shortcuts

Knowledge is stored as structured facts, not raw text:

```python
{
    "fact": "MB Crunchy uses 'RC-402' as the internal code for roofing materials",
    "source": "user_correction",
    "confidence": 1.0,
    "module": "inventory",
    "created_at": "2026-07-25T10:00:00Z"
}
```

### Memory Rules

1. **Privacy first** - Memory is per-tenant; no cross-tenant memory sharing
2. **Consent required** - Users must opt-in to persistent memory
3. **Deletable** - Users can delete their conversation history at any time
4. **Transparent** - Users can see what the system remembers about them
5. **Accurate** - Facts are validated before being stored; corrections update existing facts

---

## Prompt Management

### Prompt Templates

Prompts are stored as versioned templates in the `prompts/` directory:

```
prompts/
├── chatgpt/
├── claude/
│   ├── invoice_categorization.md
│   ├── expense_forecast.md
│   └── customer_sentiment.md
├── copilot/
├── cursor/
└── gemini/
```

### Template Structure

```markdown
# Invoice Categorization

## Context
You are an AI assistant for {business_name}. You categorize invoices based on their contents.

## Input
Vendor: {vendor_name}
Items: {invoice_items}
Amount: {amount}

## Rules
1. Assign the most specific category that applies
2. If uncertain, suggest the top 3 categories with confidence scores
3. Never invent categories; use only from the approved list

## Approved Categories
{category_list}

## Output Format
```json
{
    "category": "string",
    "confidence": 0.0-1.0,
    "alternatives": [{"category": "string", "confidence": 0.0-1.0}]
}
```
```

### Prompt Versioning

- Every prompt change is versioned
- Previous versions are retained for comparison
- Prompt performance is tracked (accuracy, user acceptance rate)
- Underperforming prompts are flagged for review

### Prompt Selection

The system selects prompts based on:
1. **Module** - Which module is requesting AI assistance
2. **Task** - What specific task is being performed
3. **Model** - Which AI model will process the prompt
4. **Tenant** - Tenant-specific prompt customizations

---

## Agent Orchestration

### Single Agent Mode (Default)

Most interactions involve a single AI agent performing one task:

```
User → "Categorize this invoice" → Support AI → Category suggestion → User
```

### Multi-Agent Mode (Future)

Complex workflows may involve multiple agents collaborating:

```
User → "Optimize this month's procurement" →
  ├── Business Analyst AI → Analyzes spending patterns
  ├── Support AI → Checks inventory levels
  └── Agent Orchestrator → Combines insights → Recommendation → User
```

### Orchestration Rules

1. **Agents do not act autonomously** - All actions require user confirmation
2. **Agents do not communicate directly** - All coordination goes through the orchestrator
3. **Agents are stateless** - Context is provided by the memory system
4. **Agents are replaceable** - Any agent can be swapped without affecting others
5. **Agents are auditable** - All agent actions are logged with full context

---

## AI Safety

### Principles

1. **Human in the loop** - AI suggests; humans decide
2. **Transparency** - Users know when they are interacting with AI
3. **Accuracy tracking** - AI performance is measured and reported
4. **Graceful degradation** - System works without AI; AI is an enhancement
5. **No hallucination propagation** - AI outputs are validated before being used as data

### Safety Mechanisms

| Mechanism | Purpose |
|-----------|---------|
| Confidence threshold | Suggestions below 70% confidence are flagged as uncertain |
| Validation pipeline | AI outputs are validated against business rules before storage |
| Rate limiting | AI requests are throttled to prevent abuse |
| Audit logging | All AI interactions are logged with full context |
| Opt-out | Users can disable AI for specific workflows or entirely |
| Fallback | If AI is unavailable, workflows continue without AI assistance |

---

## Performance Targets

| Metric | Target | Measurement |
|--------|--------|-------------|
| AI response time (local) | < 5 seconds | Time from request to response |
| AI response time (remote) | < 3 seconds | Time from request to response |
| Suggestion accuracy | > 85% | User acceptance rate |
| False positive rate | < 10% | Suggestions that are wrong |
| System availability without AI | 100% | System works even when AI is down |
| Memory retrieval latency | < 100ms | Time to retrieve relevant context |

---

## Future: AI Orchestration Platform

As MB Nexus matures, the AI Layer evolves into a full orchestration platform:

1. **Phase 1 (Current):** Single-agent, task-specific AI assistance
2. **Phase 2:** Multi-agent workflows for complex business processes
3. **Phase 3:** Autonomous AI agents that handle routine operations end-to-end
4. **Phase 4:** Cross-tenant AI learning (anonymized patterns improve all tenants)
5. **Phase 5:** AI-driven business optimization (pricing, staffing, inventory)

Each phase builds on the previous. No phase is started until the previous phase is production-validated.

---

*AI should make smart people faster, not replace them. Build AI that amplifies human capability, not AI that assumes human judgment is unnecessary.*
