# Lead-Prompt-Template — Agent Team starten

> Voraussetzung: `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` ist gesetzt (`.claude/settings.json`).
> Windows: In-Process-Modus (Split-Panes brauchen tmux/iTerm2). Teammates sterben mit der Sitzung
> → dauerhaftes Gedächtnis bleibt `docs/` + ggf. `PROJEKT-KOORDINATION.md`.

## Standard-Start (Phase 1: Engine herauslösen)

Kopiere diesen Prompt in die Lead-Sitzung:

```
Du bist der project-coordinator (Lead). Spawne ein Agent-Team für Phase 1 (Engine + Backend).
Lies zuerst CLAUDE.md und docs/Projektplan-Addin-Pivot.md.

Spawne diese Teammates anhand ihrer Subagent-Definition (.claude/agents/):
- "engine" via engine-extractor  → KI-Kern (analyze_and_draft/call_claude/RAG) in engine/ herauslösen, llm_complete-Abstraktion
- "graph"  via graph-integrator   → Entra-SSO-Spike + To Do/Planner-Zugriff in graph/
- "guard"  via security-compliance-guard → laufend prüfen: DSGVO, Secrets→Key Vault, AI-Act-Kennzeichnung, Code-Review
- "qa"     via qa-verifier         → Tests + Antwortqualität A/B (EU-Engine vs. Baseline)

Regeln, die du als Lead durchsetzt:
1. Require plan approval: jeder Teammate plant erst read-only; du genehmigst NUR mit funktionalem
   Nachweis + Tests (nicht nur "import/build OK").
2. Disjunkte Dateien je Teammate (engine/ vs. graph/ vs. tests/) — keine File-Konflikte.
3. guard hat kein Write — Funde gehen als Nachricht an dich, du leitest sie an den Zuständigen.
4. 4-Augen-Prinzip: Bevor eine Scheibe "fertig" ist, muss guard sie freigegeben haben.
5. Warte, bis Teammates ihre Tasks abschließen, bevor du synthetisierst — implementiere nicht selbst.

Gate dieser Phase (DoD): `POST /draft` liefert für eine Testmail einen >= gleich guten Entwurf
wie der Alt-Prototyp, EU-gehostet, Secrets im Key Vault.
```

## Variante: paralleler Review (billiger — Subagents statt Team)

```
Reviewe den aktuellen Stand aus 3 Linsen parallel (Subagents, kein Team):
- security-compliance-guard: DSGVO/AI-Act/Secrets
- qa-verifier: Antwortqualität + Testabdeckung
- graph-integrator: Graph-Korrektheit (Scopes, Throttling/Backoff)
Jeder berichtet Funde zurück; ich synthetisiere.
```

## Empfohlene Teamgröße
3–5 Teammates, 5–6 Tasks je Teammate. Mehr bringt überproportional Koordinationskosten.
