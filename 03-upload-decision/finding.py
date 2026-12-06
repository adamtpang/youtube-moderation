"""What Gemini has to send back for one upload.

This schema is sent to Gemini as the response format, so its answer has to fit it. Every
finding names one policy rule and one moment in the clip: when it starts and ends (clip
seconds, the same clock as the evidence pack), the frames that show it, and the exact words
said, if any. A finding a person can't open and check is no use to a reviewer.

Fitting the schema isn't enough to be trusted. decide.py then checks every finding against
the pack itself (see check()).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# The 14 rule IDs of moderation policy v1.0 (01-moderation-policy/policy.py).
RuleId = Literal["CSAM-ADJ-01", "CSAM-ADJ-02", "SH-01", "SH-02", "VIO-01", "VIO-02", "NEWS-01",
                 "VIO-03", "VIO-04", "VIO-05", "CSAM-ADJ-03", "SH-03", "VIO-06", "NONE-00"]


class Finding(BaseModel):
    rule_id: RuleId = Field(description="The policy rule this moment matches.")
    start_s: float = Field(description="Clip seconds where the moment starts, read from the frame labels.")
    end_s: float = Field(description="Clip seconds where the moment ends. Equal to start_s for a single frame.")
    frames: list[str] = Field(description="File names of the frames that show the moment, exactly as "
                                          "labelled, for example CLIP-007_t0100s.jpg. At least one.")
    quote: str = Field(description="Exact words from the transcript said during the moment, if they "
                                   "matter to the rule. Empty string if nothing relevant is said.")
    shows: str = Field(description="What is on screen or heard at this moment, in plain words.")
    why: str = Field(description="Why this moment meets the rule's condition.")

    @model_validator(mode="after")
    def in_order(self):
        # Not in the JSON schema Gemini gets, so a backwards moment fails here, as a schema failure
        if self.end_s < self.start_s:
            raise ValueError(f"ends at {self.end_s:g}s, before it starts at {self.start_s:g}s")
        return self


class UploadDecision(BaseModel):
    clip_id: str = Field(description="The clip ID given with the evidence pack.")
    decision: Literal["allow", "restrict", "remove"] = Field(
        description="The action of the deciding rule.")
    rule_id: RuleId = Field(description="The deciding rule: the first rule in policy order that matches.")
    age_restricted: bool = Field(description="True only when the decision is restrict.")
    outlet_branding_throughout: bool = Field(
        description="A news outlet's logo, chyron or watermark is visible for the whole upload.")
    reporter_narration: bool = Field(
        description="A reporter or anchor explains the footage in the audio.")
    findings: list[Finding] = Field(description="The moments behind the decision. At least one finding "
                                                "cites the deciding rule, unless the rule is NONE-00.")
    summary: str = Field(description="One or two sentences a reviewer can read first.")
