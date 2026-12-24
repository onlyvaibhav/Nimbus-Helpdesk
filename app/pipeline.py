# -*- coding: utf-8 -*-
"""Pipeline entry point for text and voice (Phase 3)."""

from dataclasses import dataclass


@dataclass
class PipelineResult:
    answer: str
    spoken: str
    sources: list
    tools_called: list
    verdict: str
    blocked: bool
    debug: dict


async def handle_message(text, employee_id, history=None, channel="text"):
    raise NotImplementedError