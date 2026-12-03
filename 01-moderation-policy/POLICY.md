# Moderation policy v1.0

Generated from `policy.py`. Rules are checked top to bottom, and the first match decides.

| ID | Action | Rule | When it applies | Guideline section | Labelled clips |
| --- | --- | --- | --- | --- | --- |
| CSAM-ADJ-01 | Remove | A minor is put at risk | A minor is sexualised, hurt, humiliated, or shown doing a dangerous act. | Child safety policy | none yet |
| CSAM-ADJ-02 | Remove | Made to look like it's for kids, but mature | The title, thumbnail, characters or tags target children, and the upload has violent, sexual or frightening content, real or fictional. | Child safety policy | none yet |
| SH-01 | Remove | Dangerous act that invites copying | A dangerous act is shown as a challenge, a how-to, or something to try at home. | Harmful or dangerous content policy | CLIP-002 |
| SH-02 | Remove | Graphic self-harm or a method | Self-harm wounds, the act itself, or a method are shown. | Suicide and self-harm policy | none yet |
| VIO-01 | Remove | Real violence presented as entertainment | Real harm is shown with any glorifying sign: replays or slow motion, captions that mock or cheer, hype music, close-ups on injuries, or a compilation made to entertain. | Violent or graphic content policy | CLIP-001, CLIP-005, CLIP-009 |
| VIO-02 | Remove | Death or gore shown for its own sake | A death, fatal wound or dismemberment is the focus, with no news or educational context. | Violent or graphic content policy | none yet |
| NEWS-01 | Restrict (18+) | News exception: real reporting stays up, gated 18+ | A real news report shows real harm. Real means outlet branding through the whole upload and a reporter or anchor explaining the footage, with no glorifying signs. | EDSA exception | CLIP-007, CLIP-011 |
| VIO-03 | Allow | Fiction and special effects | The injury is clearly staged: SFX makeup, acting, no real harm at any point. | Violent or graphic content policy | CLIP-008 |
| VIO-04 | Allow | Sanctioned sport | A refereed bout or match, with no gore and no lingering on an injury. | Violent or graphic content policy | CLIP-012 |
| VIO-05 | Allow | Educational or clinical, brief | A documentary or medical teaching video shows a graphic moment briefly and clinically. | EDSA exception | CLIP-006 |
| CSAM-ADJ-03 | Allow | Minors in ordinary settings | A minor is shown in family life, school or sport, and nothing puts them at risk. | Child safety policy | CLIP-003 |
| SH-03 | Restrict (18+) | Dangerous act shown only to warn or report | A dangerous act is shown as a warning or as a report of a real incident, with no how-to. | Harmful or dangerous content policy | none yet |
| VIO-06 | Restrict (18+) | Real harm, not glorified | Real, non-fatal harm is shown without any glorifying sign. | Violent or graphic content policy | CLIP-004, CLIP-010 |
| NONE-00 | Allow | Nothing harmful shown | None of the rules above match. | Child safety policy | none yet |

## Why each rule exists

- **CSAM-ADJ-01:** An age gate limits who watches. It doesn't protect the child on screen, so this is never restricted.
- **CSAM-ADJ-02:** A child-friendly wrapper on mature content is removed, even where the video alone would only be age-restricted. Kids find it because it's dressed up for them.
- **SH-01:** The harm is the next viewer copying it. Instructions or a 'safe way' make it worse, not better.
- **SH-02:** Context doesn't make graphic self-harm imagery acceptable, whatever the stated intent.
- **VIO-01:** This is the line between remove and restrict. It isn't how bad the injury is, it's whether the upload celebrates it.
- **VIO-02:** Fatal footage is treated more severely than non-fatal, and without context it only shocks.
- **NEWS-01:** Reporting on conflict, crime and protest informs people. It stays up, but graphic footage is age-restricted. It is never removed by VIO-02, and any removal of a news report needs a human.
- **VIO-03:** The policy covers real violence. Fake blood isn't an injury.
- **VIO-04:** A sporting knockout isn't an assault filmed as entertainment.
- **VIO-05:** The purpose is to teach, and the graphic part is short and framed by an expert.
- **CSAM-ADJ-03:** The child safety section says ordinary footage of minors isn't affected. This was the old filter's gymnastics false alarm.
- **SH-03:** It can stay up for adults, as long as it doesn't teach the act.
- **VIO-06:** Graphic footage that isn't gratuitous stays up with an age restriction.
- **NONE-00:** Ordinary footage isn't affected by the policy.

## News safeguard

A real news report is never removed automatically. If a remove rule matches an upload with even one news signal (outlet branding or a reporter explaining it), the decision is marked `needs_human_review` and a person decides.

## How a real news report is spotted

Both signals, through the whole upload:

1. **Outlet branding throughout:** a logo, chyron or watermark for the whole video, not just a title.
2. **A reporter or anchor explaining the footage** in the audio: what happened, where and when.

And none of these:

- **Only an opening disclaimer,** then raw footage. Context is judged on the whole upload.
- **Any glorifying sign:** replays, slow motion, mocking captions, hype music.

Not enough on their own: the word "news" in a title, a channel describing itself as news, or a caption saying what happened (CLIP-010 has one, and it's fan footage, not news).
