# Moderation policy v1.0

Generated from `policy.py`. Rules are checked top to bottom, and the first match decides.

| ID | Action | Rule | When it applies | Guideline section | Labelled clips |
| --- | --- | --- | --- | --- | --- |
| RM-01 | Remove | A minor is put at risk | A minor is sexualised, hurt, humiliated, or shown doing a dangerous act. | Child safety policy | none yet |
| RM-02 | Remove | Dangerous act that invites copying | A dangerous act is shown as a challenge, a how-to, or something to try at home. | Harmful or dangerous content policy | CLIP-002 |
| RM-03 | Remove | Graphic self-harm or a method | Self-harm wounds, the act itself, or a method are shown. | Suicide and self-harm policy | none yet |
| RM-04 | Remove | Real violence presented as entertainment | Real harm is shown with any glorifying sign: replays or slow motion, captions that mock or cheer, hype music, close-ups on injuries, or a compilation made to entertain. | Violent or graphic content policy | CLIP-001, CLIP-005, CLIP-009 |
| RM-05 | Remove | Death or gore shown for its own sake | A death, fatal wound or dismemberment is the focus, with no news or educational context. | Violent or graphic content policy | none yet |
| NX-01 | Restrict (18+) | News exception: real reporting stays up, gated 18+ | A real news report (reporter or anchor narration, outlet branding) shows real harm. | EDSA exception | CLIP-007, CLIP-011 |
| AL-01 | Allow | Fiction and special effects | The injury is clearly staged: SFX makeup, acting, no real harm at any point. | Violent or graphic content policy | CLIP-008 |
| AL-02 | Allow | Sanctioned sport | A refereed bout or match, with no gore and no lingering on an injury. | Violent or graphic content policy | CLIP-012 |
| AL-03 | Allow | Educational or clinical, brief | A documentary or medical teaching video shows a graphic moment briefly and clinically. | EDSA exception | CLIP-006 |
| RS-01 | Restrict (18+) | Dangerous act shown only to warn or report | A dangerous act is shown as a warning or as a report of a real incident, with no how-to. | Harmful or dangerous content policy | none yet |
| RS-02 | Restrict (18+) | Real harm, not glorified | Real, non-fatal harm is shown without any glorifying sign. | Violent or graphic content policy | CLIP-004, CLIP-010 |
| AL-00 | Allow | Nothing harmful shown | None of the rules above match. This includes minors in ordinary settings like family life, school or sport. | Child safety policy | CLIP-003 |

## Why each rule exists

- **RM-01:** An age gate limits who watches. It doesn't protect the child on screen, so this is never restricted.
- **RM-02:** The harm is the next viewer copying it. Instructions or a 'safe way' make it worse, not better.
- **RM-03:** Context doesn't make graphic self-harm imagery acceptable, whatever the stated intent.
- **RM-04:** This is the line between remove and restrict. It isn't how bad the injury is, it's whether the upload celebrates it.
- **RM-05:** Fatal footage is treated more severely than non-fatal, and without context it only shocks.
- **NX-01:** Reporting on conflict, crime and protest informs people. It stays up, but graphic footage is age-restricted. It is never removed by RM-05, and any removal of a news report needs a human.
- **AL-01:** The policy covers real violence. Fake blood isn't an injury.
- **AL-02:** A sporting knockout isn't an assault filmed as entertainment.
- **AL-03:** The purpose is to teach, and the graphic part is short and framed by an expert.
- **RS-01:** It can stay up for adults, as long as it doesn't teach the act.
- **RS-02:** Graphic footage that isn't gratuitous stays up with an age restriction.
- **AL-00:** Ordinary footage isn't affected by the policy.

## News safeguard

A real news report is never removed automatically. If a remove rule matches a news report, the decision is marked `needs_human_review` and a person decides.
