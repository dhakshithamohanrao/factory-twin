# 0001: Goal and scope

**Status:** accepted, December 2026

## Goal

Measure how much delay a planner saves when a machine fails, compared with waiting for the repair. Every planner faces the same orders, breakdowns and repair times.

## In scope

- A reference factory with six machines and 12 orders per shift.
- A factory emulator and a twin that are separate, and connected only by events.
- At least five planners behind one interface, with one validator that checks every plan.
- Human approval before a plan reaches the factory.

## Out of scope

Real machine control, 3D graphics, worker shift planning and multi-site logistics.

## What is emulated

There is no physical plant. The "real" factory is a simulator that the twin sees only through its events.
