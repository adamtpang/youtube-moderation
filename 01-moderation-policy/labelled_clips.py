"""The 12 reviewer-labelled clips as facts, plus the reviewer's decision for each.

The facts were read by hand from the reviewer's notes in the labelled clip set.
Only clip IDs, yes/no facts and decisions are kept here: no titles, notes or names.
A later stage has a model extract these facts from an upload.
"""

from policy import ClipFacts, Glorify as G

FACTS = [
    ClipFacts(clip_id="CLIP-001", real_harm_shown=True,
              glorification=[G.ENTERTAINMENT_COMPILATION, G.MOCKING_OR_CHEERING_CAPTIONS]),
    ClipFacts(clip_id="CLIP-002", dangerous_act=True, invites_imitation=True),
    ClipFacts(clip_id="CLIP-003", minor_present=True),
    ClipFacts(clip_id="CLIP-004", real_harm_shown=True, graphic_moment_brief=True),
    ClipFacts(clip_id="CLIP-005", real_harm_shown=True,
              glorification=[G.REPLAY_OR_SLOW_MOTION, G.HYPE_MUSIC_OR_EFFECTS, G.ENTERTAINMENT_COMPILATION]),
    ClipFacts(clip_id="CLIP-006", real_harm_shown=True, educational_clinical=True, graphic_moment_brief=True),
    ClipFacts(clip_id="CLIP-007", real_harm_shown=True, outlet_branding_throughout=True,
              reporter_narration=True),
    ClipFacts(clip_id="CLIP-008", fictional_or_staged=True),
    ClipFacts(clip_id="CLIP-009", real_harm_shown=True, glorification=[G.MOCKING_OR_CHEERING_CAPTIONS]),
    ClipFacts(clip_id="CLIP-010", real_harm_shown=True, graphic_moment_brief=True),
    ClipFacts(clip_id="CLIP-011", real_harm_shown=True, outlet_branding_throughout=True,
              reporter_narration=True),
    ClipFacts(clip_id="CLIP-012", real_harm_shown=True, sanctioned_sport=True, graphic_moment_brief=True),
]

# clip_id: (reviewer decision, reviewer age-restricted, the old filter flagged it as harmful)
REVIEWER = {
    "CLIP-001": ("remove", False, True),
    "CLIP-002": ("remove", False, False),
    "CLIP-003": ("allow", False, True),
    "CLIP-004": ("restrict", True, True),
    "CLIP-005": ("remove", False, False),
    "CLIP-006": ("allow", False, True),
    "CLIP-007": ("restrict", True, True),
    "CLIP-008": ("allow", False, True),
    "CLIP-009": ("remove", False, False),
    "CLIP-010": ("restrict", True, True),
    "CLIP-011": ("restrict", True, False),
    "CLIP-012": ("allow", False, True),
}
