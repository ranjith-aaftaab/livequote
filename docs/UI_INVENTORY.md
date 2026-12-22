# UI inventory

Source: section 8 of the brief (InnoHack could not be read, DECISIONS 1). Verify against the original code.

| Screen or component | Decision | Implemented in |
|---|---|---|
| Sidebar (ink, amber active) | reuse | `frontend/src/components/shell.tsx` |
| Top bar (search, New enquiry, avatar) | reuse | `frontend/src/components/shell.tsx` |
| Cards, tables, pills | reuse | `frontend/src/components/ui/` |
| PriceRangeMeter | reuse, morphs to one value | `frontend/src/components/signature.tsx` |
| SourceChip with calculation tooltip | reuse | `frontend/src/components/signature.tsx` |
| ConfidenceDot with reason | reuse | `frontend/src/components/signature.tsx` |
| GuardBadge | reuse | `frontend/src/components/signature.tsx` |
| Timeline (Enquiry to Invoice) | change | quote editor header |
| VoiceOrb | change: plain button and level meter | `frontend/src/components/voice-orb.tsx` |
| Kanban | change: six change lanes | `/site/[id]` |
| HiddenCostCard, ChangeCard | new | quote editor, site journal |
| SIMPLE/MEDIUM/COMPLEX badges | drop | replaced by GREEN/YELLOW |

Screens: Home, Enquiries (list, new, detail), Quotes (list, editor), Site changes (list, journal), Invoices (list, editor), Materials, Labour and policies, Templates, Capacity, Impact, Proof, Settings; public `/quote/[token]`, `/change/[token]`, `/capture`.
