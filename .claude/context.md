# Claude Context — Insurance Claims Platform

This file is the entry point for every Claude agent working in this repository.

## Mandatory reading order (before generating any spec, code or test)

1. `skill.md` — master specification
2. `context/business-context.md` — canonical business rules BR-01 … BR-10
3. `context/insurance-domain.md` — claim lifecycle, policy states, premium formula, enums
4. `context/architecture-rules.md` — AR-01 … AR-12
5. `context/coding-standards.md`
6. `context/technical-context.md`
7. `context/glossary.md`
8. `docs/architecture.md`, `docs/service-map.md`, `docs/event-flow.md`
9. For service work: `services/<svc>/specs/*.md` (api-spec, business-rules, database-schema, acceptance-criteria, test-scenarios)

An agent that has not read the relevant documents must not produce implementation.

## SDD workflow

```
Specification → Architecture → Context → Agents → Implementation → Testing → Evaluation → Deployment
```

| Step | Agent | Gate to next step |
|---|---|---|
| 1 Spec | specification-engineer | Spec has IDs for every rule, AC and test scenario |
| 2 Architecture review | architect | Spec respects service boundaries & AR rules |
| 3 Implementation | backend-engineer / fraud-ai-engineer | Code maps 1:1 to spec IDs |
| 4 Tests | qa-engineer | Every BR / AC has a passing test |
| 5 Security review | security-engineer | SEC-01…SEC-10 checked |
| 6 Evaluation | fraud-ai-engineer + qa-engineer | AI eval thresholds met, 0 regressions |

## Golden rules
- Never implement behaviour that is not in a spec. If the spec is missing, write the spec first.
- If code and spec disagree, the spec wins; fix the code or raise a spec change.
- Run `python -m pytest` and `ruff check .` before declaring work complete.
- One service at a time: finish specs → schema → rules → API → unit → integration → Dockerfile before starting the next.
