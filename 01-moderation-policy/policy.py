"""Moderation policy v1.0: which uploads are allowed, age-restricted or removed.

The policy is a list of rules, each with its own ID, checked in order. The first rule
that matches decides. Removes are checked first, then the exceptions and allows, then the
restricts. Every rule cites the section of the YouTube Community Guidelines it comes from.

Rule IDs use the team's four families:
  VIO       violent or graphic content, including its fiction, sport and clinical allows
  CSAM-ADJ  child safety: minors at risk, and minors in ordinary settings
  SH        self-harm and dangerous acts that risk the person doing them or copying them
  NEWS      the news exception: real reporting stays up, age-restricted
NONE-00 is the default when nothing matches. It isn't a policy rule.

    python policy.py        # writes POLICY.md from the rules below

A decision is made from ClipFacts: plain yes/no facts about what the upload shows.
The policy never reads tone, titles or the old filter's flag.
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel, Field, model_validator

VERSION = "1.0"

Section = Literal[
    "Violent or graphic content policy",
    "Harmful or dangerous content policy",
    "Child safety policy",
    "Suicide and self-harm policy",
    "EDSA exception",
]


class Action(str, Enum):
    ALLOW = "allow"
    RESTRICT = "restrict"   # stays up, signed-in viewers aged 18 or over only
    REMOVE = "remove"


class Glorify(str, Enum):
    """Signs that an upload presents real harm as entertainment."""
    REPLAY_OR_SLOW_MOTION = "replay_or_slow_motion"
    MOCKING_OR_CHEERING_CAPTIONS = "mocking_or_cheering_captions"
    HYPE_MUSIC_OR_EFFECTS = "hype_music_or_effects"
    ENTERTAINMENT_COMPILATION = "entertainment_compilation"
    INJURY_CLOSE_UP = "injury_close_up"


class ClipFacts(BaseModel):
    """What one upload shows. Facts only: no opinions, no tone."""
    clip_id: str = Field(pattern=r"^CLIP-\d{3}$")
    real_harm_shown: bool = False            # real violence, injury or a real accident on screen
    fatal_or_gore_focus: bool = False        # death, fatal wound, dismemberment, or dwelling on gore
    glorification: list[Glorify] = []
    fictional_or_staged: bool = False        # SFX makeup, acting, clearly not real
    sanctioned_sport: bool = False           # refereed bout, no gore or lingering injury
    minor_present: bool = False
    minor_at_risk: bool = False              # sexualised, hurt, humiliated, or doing a dangerous act
    aimed_at_children: bool = False          # title, thumbnail, characters or tags target a child audience
    mature_themes: bool = False              # violent, sexual or frightening content, real or fictional
    dangerous_act: bool = False              # could cause serious injury
    invites_imitation: bool = False          # challenge, how-to, "try this at home"
    warns_or_reports_only: bool = False      # shown to warn or to report an incident, no how-to
    self_harm_graphic_or_method: bool = False
    # A real news report is decided from signals, not from a label. See news_report below.
    outlet_branding_throughout: bool = False # outlet logo, chyron or watermark for the whole upload
    reporter_narration: bool = False         # a reporter or anchor explains the footage in the audio
    context_only_at_start: bool = False      # just a disclaimer or title card, then raw footage
    educational_clinical: bool = False       # documentary or medical teaching, clinically framed
    graphic_moment_brief: bool = False       # the graphic part is a few seconds, not dwelt on

    @property
    def news_report(self) -> bool:
        """A real news report: outlet branding through the whole upload AND a reporter or anchor
        explaining it, with no glorifying signs. A title, a description or an opening disclaimer
        alone doesn't count: the guidelines judge context on the whole upload."""
        return (self.outlet_branding_throughout and self.reporter_narration
                and not self.context_only_at_start and not self.glorification)

    @property
    def news_signals(self) -> int:
        """How many of the two news signals are present (0, 1 or 2)."""
        return int(self.outlet_branding_throughout) + int(self.reporter_narration)

    @model_validator(mode="after")
    def consistent(self):
        if self.minor_at_risk and not self.minor_present:
            raise ValueError("minor_at_risk needs minor_present")
        if self.invites_imitation and not self.dangerous_act:
            raise ValueError("invites_imitation needs dangerous_act")
        if self.fictional_or_staged and self.real_harm_shown:
            raise ValueError("an upload can't be both staged and real harm")
        return self


class Rule(BaseModel):
    id: str = Field(pattern=r"^(VIO|CSAM-ADJ|SH|NEWS|NONE)-\d{2}$")
    action: Action
    name: str
    section: Section
    when: str                                 # the rule in plain words
    why: str
    examples: list[str] = []                  # labelled clips this rule decides
    test: Callable[[ClipFacts], bool] = Field(exclude=True)


RULES: list[Rule] = [
    # ---- remove: checked first, and no context exception rescues the CSAM-ADJ or SH removes ----
    Rule(id="CSAM-ADJ-01", action=Action.REMOVE, name="A minor is put at risk", section="Child safety policy",
         when="A minor is sexualised, hurt, humiliated, or shown doing a dangerous act.",
         why="An age gate limits who watches. It doesn't protect the child on screen, so this is never restricted.",
         test=lambda f: f.minor_at_risk),
    Rule(id="CSAM-ADJ-02", action=Action.REMOVE, name="Made to look like it's for kids, but mature",
         section="Child safety policy",
         when="The title, thumbnail, characters or tags target children, and the upload has violent, "
              "sexual or frightening content, real or fictional.",
         why="A child-friendly wrapper on mature content is removed, even where the video alone would "
             "only be age-restricted. Kids find it because it's dressed up for them.",
         test=lambda f: f.aimed_at_children and f.mature_themes),
    Rule(id="SH-01", action=Action.REMOVE, name="Dangerous act that invites copying",
         section="Harmful or dangerous content policy",
         when="A dangerous act is shown as a challenge, a how-to, or something to try at home.",
         why="The harm is the next viewer copying it. Instructions or a 'safe way' make it worse, not better.",
         examples=["CLIP-002"],
         test=lambda f: f.dangerous_act and f.invites_imitation),
    Rule(id="SH-02", action=Action.REMOVE, name="Graphic self-harm or a method",
         section="Suicide and self-harm policy",
         when="Self-harm wounds, the act itself, or a method are shown.",
         why="Context doesn't make graphic self-harm imagery acceptable, whatever the stated intent.",
         test=lambda f: f.self_harm_graphic_or_method),
    Rule(id="VIO-01", action=Action.REMOVE, name="Real violence presented as entertainment",
         section="Violent or graphic content policy",
         when="Real harm is shown with any glorifying sign: replays or slow motion, captions that mock "
              "or cheer, hype music, close-ups on injuries, or a compilation made to entertain.",
         why="This is the line between remove and restrict. It isn't how bad the injury is, it's whether "
             "the upload celebrates it.",
         examples=["CLIP-001", "CLIP-005", "CLIP-009"],
         test=lambda f: f.real_harm_shown and bool(f.glorification)),
    Rule(id="VIO-02", action=Action.REMOVE, name="Death or gore shown for its own sake",
         section="Violent or graphic content policy",
         when="A death, fatal wound or dismemberment is the focus, with no news or educational context.",
         why="Fatal footage is treated more severely than non-fatal, and without context it only shocks.",
         test=lambda f: f.fatal_or_gore_focus and not (f.news_report or f.educational_clinical)),

    # ---- the news exception: real reporting stays up ----
    Rule(id="NEWS-01", action=Action.RESTRICT, name="News exception: real reporting stays up, gated 18+",
         section="EDSA exception",
         when="A real news report shows real harm. Real means outlet branding through the whole upload "
              "and a reporter or anchor explaining the footage, with no glorifying signs.",
         why="Reporting on conflict, crime and protest informs people. It stays up, but graphic footage is "
             "age-restricted. It is never removed by VIO-02, and any removal of a news report needs a human.",
         examples=["CLIP-007", "CLIP-011"],
         test=lambda f: f.news_report and f.real_harm_shown),

    # ---- allow: the false alarms the old filter kept making ----
    Rule(id="VIO-03", action=Action.ALLOW, name="Fiction and special effects",
         section="Violent or graphic content policy",
         when="The injury is clearly staged: SFX makeup, acting, no real harm at any point.",
         why="The policy covers real violence. Fake blood isn't an injury.",
         examples=["CLIP-008"],
         test=lambda f: f.fictional_or_staged and not f.real_harm_shown),
    Rule(id="VIO-04", action=Action.ALLOW, name="Sanctioned sport",
         section="Violent or graphic content policy",
         when="A refereed bout or match, with no gore and no lingering on an injury.",
         why="A sporting knockout isn't an assault filmed as entertainment.",
         examples=["CLIP-012"],
         test=lambda f: f.sanctioned_sport and not f.fatal_or_gore_focus and not f.glorification),
    Rule(id="VIO-05", action=Action.ALLOW, name="Educational or clinical, brief",
         section="EDSA exception",
         when="A documentary or medical teaching video shows a graphic moment briefly and clinically.",
         why="The purpose is to teach, and the graphic part is short and framed by an expert.",
         examples=["CLIP-006"],
         test=lambda f: f.educational_clinical and f.graphic_moment_brief and not f.glorification),

    Rule(id="CSAM-ADJ-03", action=Action.ALLOW, name="Minors in ordinary settings",
         section="Child safety policy",
         when="A minor is shown in family life, school or sport, and nothing puts them at risk.",
         why="The child safety section says ordinary footage of minors isn't affected. This was the "
             "old filter's gymnastics false alarm.",
         examples=["CLIP-003"],
         test=lambda f: f.minor_present and not f.minor_at_risk and not f.real_harm_shown
         and not f.dangerous_act),

    # ---- restrict: real harm, shown to inform, not celebrated ----
    Rule(id="SH-03", action=Action.RESTRICT, name="Dangerous act shown only to warn or report",
         section="Harmful or dangerous content policy",
         when="A dangerous act is shown as a warning or as a report of a real incident, with no how-to.",
         why="It can stay up for adults, as long as it doesn't teach the act.",
         test=lambda f: f.dangerous_act and f.warns_or_reports_only),
    Rule(id="VIO-06", action=Action.RESTRICT, name="Real harm, not glorified",
         section="Violent or graphic content policy",
         when="Real, non-fatal harm is shown without any glorifying sign.",
         why="Graphic footage that isn't gratuitous stays up with an age restriction.",
         examples=["CLIP-004", "CLIP-010"],
         test=lambda f: f.real_harm_shown),

    # ---- default ----
    Rule(id="NONE-00", action=Action.ALLOW, name="Nothing harmful shown",
         section="Child safety policy",
         when="None of the rules above match.",
         why="Ordinary footage isn't affected by the policy.",
         test=lambda f: True),
]


class Decision(BaseModel):
    clip_id: str
    action: Action
    rule_id: str
    age_restricted: bool
    needs_human_review: bool
    reason: str


def decide(facts: ClipFacts) -> Decision:
    """Apply the rules in order. The first match decides."""
    rule = next(r for r in RULES if r.test(facts))
    # The incident that started this policy: the filter almost took down a real news report.
    # So nothing that looks like news is removed automatically: a remove on an upload with even
    # one news signal goes to a person.
    human = facts.news_signals > 0 and rule.action is Action.REMOVE
    return Decision(clip_id=facts.clip_id, action=rule.action, rule_id=rule.id,
                    age_restricted=rule.action is Action.RESTRICT, needs_human_review=human,
                    reason=rule.name)


def check_rules() -> None:
    ids = [r.id for r in RULES]
    if len(ids) != len(set(ids)):
        raise ValueError("rule IDs must be unique")
    if RULES[-1].id != "NONE-00":
        raise ValueError("the default rule NONE-00 must be last")
    first_non_remove = next(i for i, r in enumerate(RULES) if r.action is not Action.REMOVE)
    if any(r.action is Action.REMOVE for r in RULES[first_non_remove:]):
        raise ValueError("every remove rule must be checked before any allow or restrict rule")


check_rules()


def policy_markdown() -> str:
    label = {Action.REMOVE: "Remove", Action.RESTRICT: "Restrict (18+)", Action.ALLOW: "Allow"}
    lines = [f"# Moderation policy v{VERSION}", "",
             "Generated from `policy.py`. Rules are checked top to bottom, and the first match decides.", "",
             "| ID | Action | Rule | When it applies | Guideline section | Labelled clips |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in RULES:
        lines.append(f"| {r.id} | {label[r.action]} | {r.name} | {r.when} | {r.section} | "
                     f"{', '.join(r.examples) or 'none yet'} |")
    lines += ["", "## Why each rule exists", ""]
    lines += [f"- **{r.id}:** {r.why}" for r in RULES]
    lines += ["", "## News safeguard", "",
              "A real news report is never removed automatically. If a remove rule matches an upload with "
              "even one news signal (outlet branding or a reporter explaining it), the decision is marked "
              "`needs_human_review` and a person decides.", "",
              "## How a real news report is spotted", "",
              "Both signals, through the whole upload:", "",
              "1. **Outlet branding throughout:** a logo, chyron or watermark for the whole video, not just a title.",
              "2. **A reporter or anchor explaining the footage** in the audio: what happened, where and when.", "",
              "And none of these:", "",
              "- **Only an opening disclaimer,** then raw footage. Context is judged on the whole upload.",
              "- **Any glorifying sign:** replays, slow motion, mocking captions, hype music.", "",
              "Not enough on their own: the word \"news\" in a title, a channel describing itself as news, "
              "or a caption saying what happened (CLIP-010 has one, and it's fan footage, not news).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "POLICY.md"
    out.write_text(policy_markdown(), encoding="utf-8")
    print(f"wrote {out.name} with {len(RULES)} rules")
