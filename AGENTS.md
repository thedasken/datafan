# DATA FAN

## Description

Projet de Master Data Management (MDM) visant à centraliser les données issues de sources externes dans une base de données qui sera utilisée comme source de référence consolidée pour les données référentielles des applications métier déployées.

## Commandes

L'essentiel des commandes du projet sont centralisées dans un `justfile` à la racine du projet. La commande `just` liste les recettes utilisables, utilise ces recettes avant les commandes classiques (`docker compose`, scripts, etc.).

## Architecture

Read `docs/ARCHITECTURE.md` before planning, implementing or reviewing any ticket.

Architecture decisions are mandatory constraints, even when not repeated in individual tickets.

Use the existing infrastructure defined in `compose.yml`.

Do not substitute infrastructure components without explicit approval.

## Implementation

A ticket is done when `just verify` passes. Launch it and iterate autonomously until it passes before going back to me.

## Agent skills

### Issue tracker

Markdown local dans `.scratch/<feature-slug>/`. Voir `docs/agents/issue-tracker.md`.

### Triage labels

Labels par défaut : `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. Voir `docs/agents/triage-labels.md`.

### Domain docs

Layout single-context (`GLOSSARY.md` + `docs/adr/` à la racine). Voir `docs/agents/domain.md`.
