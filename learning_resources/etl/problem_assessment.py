"""
Judge and tag practice problems with models.

A decision model answers a few questions about a problem in one request: how
challenging it is, whether it can be attempted from its own text (unlike
"Axler, page 19, exercise 5."), and, for a problem with figures, whether they
were cut off when they were cropped. A language model, with the resource
profiles' unit prompt, names the concepts it practices.
"""

import base64
import io
import logging
import re
from functools import cache

from django.conf import settings
from django.core.files.storage import default_storage
from pydantic import BaseModel, ConfigDict, Field

from learning_resources.constants import PracticeProblemChallengeLevel
from learning_resources.models import PracticeProblem
from main.utils import checksum_for_content

log = logging.getLogger(__name__)

# Part of the assessment checksum: bump it when the questions below change, so
# that problems are asked again
ASSESSMENT_VERSION = 1
# how much of a problem the decision model reads. Its own text comes before the
# material it cites, so that is what is cut.
ASSESSMENT_MAX_CHARS = 12000
CONCEPT_MAX_CHARS = PracticeProblem._meta.get_field(  # noqa: SLF001
    "concepts"
).base_field.max_length

# the most concepts a problem is tagged with
MAX_CONCEPTS = 5

# an image's link says nothing about the problem; its description does
IMAGE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<link>[^)]*)\)")

# the most images Decision-1.1 takes in one request
MAX_FIGURES = 8
# Figures are cropped with a margin, so ink on an image's border was cut. Of 98
# figures on RC, the 3 with sliced text had 4 or more separate marks along a
# border, and no intact one had more than 1.
MIN_SLICED_MARKS = 3
# how far from the border's background colour (0-255) ink is
INK_CONTRAST = 60
# a border darker than this is a photo's or a filled drawing's, not a page's
MIN_PAGE_BRIGHTNESS = 200


class ProblemAssessment(BaseModel):
    """The questions asked about a problem: each field is one"""

    challenge_level: PracticeProblemChallengeLevel = Field(
        description=(
            "How challenging is this problem for a student taking the course?"
            " Foundational: directly applies one definition, formula or routine"
            " procedure. Intermediate: combines several ideas or steps."
            " Stretch: needs an original argument, a proof or design, or an"
            " extended synthesis of ideas."
        )
    )
    standalone_probability: float = Field(
        ge=0,
        le=1,
        description=(
            "Does this text state a complete task that a student could start"
            " working on? Answer no if it only points to an exercise, page or"
            " section of a book or another document, or if the question itself"
            " is missing."
        ),
    )


class FigureProblemAssessment(ProblemAssessment):
    """The questions asked about a problem with figures"""

    figure_cut_off_probability: float = Field(
        ge=0,
        le=1,
        description=(
            "Is any text or drawing in a figure cut off at the edge of the"
            " image, so that part of a word, label or line is missing?"
        ),
    )


def problem_text(problem: PracticeProblem, course_title: str) -> str:
    """Return a problem as the models read it; its solution is left out"""
    sections = [
        f"Course: {course_title}",
        f"Problem: {problem.statement}",
        *(f"({part['label']}) {part['body']}" for part in problem.parts),
    ]
    if problem.context:
        sections.append(f"Material the problem refers to: {problem.context}")
    return IMAGE.sub(
        lambda match: f"[Figure: {match['alt']}]", "\n\n".join(sections)
    ).strip()


def _decision_model_configured() -> bool:
    """Whether OL_LLM_DECISION_MODEL's server is configured"""
    if settings.OL_LLM_DECISION_MODEL.startswith("azure-decision:"):
        return bool(settings.OL_LLM_AZURE_DECISION_ENDPOINT)
    if settings.OL_LLM_DECISION_MODEL.startswith("system-one:"):
        return bool(settings.OL_LLM_SYSTEMONE_BASE_URL)
    return bool(settings.OL_LLM_DECISION_MODEL)


def _figure_names(problem: PracticeProblem) -> list[str]:
    """Return the storage names of the figures shown with a problem, in order"""
    prefix = f"{settings.OCR_FIGURES_STORAGE_PREFIX}/"
    markdown = "\n".join(
        [problem.statement, *(part["body"] for part in problem.parts), problem.context]
    )
    names = [
        prefix + match["link"].split(prefix, 1)[1].split("?")[0]
        for match in IMAGE.finditer(markdown)
        if prefix in match["link"]
    ]
    return list(dict.fromkeys(names))


def _read_figures(names: list[str]) -> list[bytes]:
    """Return the figures' files, without any that can't be read"""
    figures = []
    for name in names:
        try:
            with default_storage.open(name) as file:
                figures.append(file.read())
        except Exception:
            log.exception("Could not read figure %s", name)
    return figures


def is_sliced(figure: bytes) -> bool:
    """Whether a figure's text or drawing runs off a border of its image"""
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(figure)) as image:
        # transparent pixels are shown on white
        rgba = image.convert("RGBA")
        page = Image.new("RGBA", rgba.size, "white")
        pixels = np.asarray(Image.alpha_composite(page, rgba).convert("L")).astype(int)
    for border in (pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]):
        background = np.median(border)
        if background < MIN_PAGE_BRIGHTNESS:
            continue
        ink = np.abs(border - background) > INK_CONTRAST
        marks = int(ink[0]) + int((ink[1:] & ~ink[:-1]).sum())
        if marks >= MIN_SLICED_MARKS:
            return True
    return False


def _figure_request(text: str, figures: list[bytes]) -> tuple[str, dict]:
    """
    Return the text and the extra request body that show figures to the model.

    pydantic-ai's System One client takes no images itself, and its servers
    take them differently: Azure as named assets, Ollama as a list.
    """
    images = [base64.b64encode(figure).decode() for figure in figures]
    if settings.OL_LLM_DECISION_MODEL.startswith("azure-decision:"):
        assets = {
            f"figure-{index}.png": {
                "type": "image",
                "format": "png",
                "data_base64": image,
            }
            for index, image in enumerate(images, 1)
        }
        references = [f"image:{name}" for name in assets]
        body = {"assets": assets}
    else:
        references = [f"<image {index}>" for index in range(1, len(images) + 1)]
        body = {"images": images}
    return f"{text}\n\nIts figures: {' '.join(references)}", body


@cache
def _assessment_agent():
    """
    Build the decision agent, once per process.

    ol_llm is imported here rather than at module level: importing it loads
    opik, which main/boot_imports_test.py keeps off the boot path.
    """
    import ol_llm
    from pydantic_ai import Agent

    from main.llm import configure_ol_llm, decision_use_case

    configure_ol_llm()
    return Agent(
        ol_llm.build_model(decision_use_case("practice-problem-assessment")),
        output_type=ProblemAssessment,
        instructions="Assess this practice problem from an MIT course.",
    )


def _ask(text: str, figures: list[bytes]) -> ProblemAssessment:
    """Ask the decision model about a problem, with its figures if it has any"""
    agent = _assessment_agent()
    if not figures:
        return agent.run_sync(text).output
    text, body = _figure_request(text, figures[:MAX_FIGURES])
    return agent.run_sync(
        text,
        output_type=FigureProblemAssessment,
        model_settings={"extra_body": body},
    ).output


def assess_problem(problem: PracticeProblem, course_title: str) -> None:
    """
    Set the decision model's answers about a problem, without saving it.

    The model is asked only when the problem's text or figures, the model or
    the questions changed. If it can't be asked, the problem keeps the answers
    it has, and is asked about the next time it is loaded. If it only can't be
    asked about the figures, the rest is still answered.

    Args:
        problem (PracticeProblem): the problem, with its current text
        course_title (str): the title of the course it is from
    """
    if not _decision_model_configured():
        return
    text = problem_text(problem, course_title)[:ASSESSMENT_MAX_CHARS]
    figure_names = _figure_names(problem)
    checksum = checksum_for_content(
        "\n".join(
            [
                str(ASSESSMENT_VERSION),
                settings.OL_LLM_DECISION_MODEL,
                *figure_names,
                text,
            ]
        )
    )
    if problem.assessment_checksum == checksum:
        return
    figures = _read_figures(figure_names)
    complete = len(figures) == len(figure_names)
    try:
        try:
            assessment = _ask(text, figures)
        except Exception:
            if not figures:
                raise
            log.exception("Could not assess the figures of %s", problem.node_id)
            complete = False
            assessment = _ask(text, [])
    except Exception:
        log.exception("Could not assess practice problem %s", problem.node_id)
        return
    problem.challenge_level = assessment.challenge_level.name
    problem.standalone_probability = assessment.standalone_probability
    if any(is_sliced(figure) for figure in figures):
        # seen in the image itself, whatever the model says
        problem.figure_cut_off_probability = 1.0
    else:
        problem.figure_cut_off_probability = getattr(
            assessment, "figure_cut_off_probability", None
        )
    # asked again at the next load if its figures weren't all judged
    problem.assessment_checksum = checksum if complete else ""


def rejection_reason(problem: PracticeProblem) -> str | None:
    """
    Return why a problem isn't good enough to publish, or None if it is.

    One that was never assessed is published, so that an outage of the model
    doesn't hide good problems.
    """
    standalone = problem.standalone_probability
    if (
        standalone is not None
        and standalone < settings.PRACTICE_PROBLEM_MIN_STANDALONE_PROBABILITY
    ):
        return f"standalone probability {standalone:.2f}"
    cut_off = problem.figure_cut_off_probability
    if (
        cut_off is not None
        and cut_off > settings.PRACTICE_PROBLEM_MAX_FIGURE_CUT_OFF_PROBABILITY
    ):
        return f"figure cut off probability {cut_off:.2f}"
    return None


def concepts_checksum(problem: PracticeProblem, course_title: str) -> str:
    """Return the checksum of what a problem's concepts are read from"""
    return checksum_for_content(
        f"{problem.learning_resource.title}\n{problem_text(problem, course_title)}"
    )


def extract_concepts(problem: PracticeProblem, course_title: str) -> list[str]:
    """
    Return the names of the concepts a problem practices.

    Uses the prompt and model of the resource profiles' unit stage, so that a
    problem's concepts are named like its course's.

    Raises:
        ClaimExtractionError: when the stage isn't configured, or the model
            gives no valid response
    """
    # the profiles import langchain and litellm, which must not load at boot
    from learning_resources.models import ResourceProfileConfiguration
    from learning_resources.profiles.claims import call_llm, load_extractor
    from learning_resources.profiles.prompts import unit_combined_prompt
    from learning_resources.profiles.schemas import ConceptOutput
    from learning_resources.profiles.sources import truncate

    # The stage's prompt describes other claims, and evidence for each concept.
    # A problem's tags need only names, so the rest isn't asked for, and is
    # ignored if given, rather than costing a concept that lacks it.
    class ProblemConcept(BaseModel):
        """A concept's name"""

        model_config = ConfigDict(extra="ignore")

        label: str = Field(description=ConceptOutput.model_fields["label"].description)

    class ProblemConcepts(BaseModel):
        """The concepts a problem practices"""

        model_config = ConfigDict(extra="ignore")

        concepts: list[ProblemConcept] = Field(
            description=(
                "The concepts and methods a student practices by solving this"
                f" problem, most central first, {MAX_CONCEPTS} at most"
            )
        )
        extraction_notes: list[str] = Field(
            default_factory=list, description="Gaps and ambiguities"
        )

    extractor = load_extractor(ResourceProfileConfiguration.Stage.UNIT, ProblemConcepts)
    title = problem.learning_resource.title
    text, _ = truncate(
        problem_text(problem, course_title), extractor.config.max_file_tokens
    )
    parsed, _raw = call_llm(
        extractor,
        unit_combined_prompt(
            f"Title: {course_title}",
            f"title={title!r} | kind=practice problem",
            f"=== SOURCE S01 | type=problem | title={title!r} | relation=core ===\n"
            f"{text}\n=== END S01 ===\n",
        ),
    )
    labels = {}
    for concept in parsed.concepts:
        label = " ".join(concept.label.split())[:CONCEPT_MAX_CHARS]
        if label:
            labels.setdefault(label.casefold(), label)
    return list(labels.values())[:MAX_CONCEPTS]
