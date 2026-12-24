"""Tests for practice problem assessment and concept tagging"""

import base64
import io

import pytest
from PIL import Image, ImageDraw
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel

from learning_resources import factories
from learning_resources.etl import problem_assessment
from learning_resources.etl.problem_assessment import (
    FigureProblemAssessment,
    ProblemAssessment,
    assess_problem,
    concepts_checksum,
    extract_concepts,
    is_sliced,
    problem_text,
    rejection_reason,
)
from learning_resources.models import PracticeProblem, ResourceProfileConfiguration
from learning_resources.profiles import claims

ASSESSED = {"challenge_level": "stretch", "standalone_probability": 0.9}


@pytest.fixture(autouse=True)
def decision_settings(settings):
    """Configure a decision model server"""
    settings.OL_LLM_DECISION_MODEL = "system-one:some-model"
    settings.OL_LLM_SYSTEMONE_BASE_URL = "http://localhost:11434"
    return settings


@pytest.fixture
def mock_agent(mocker):
    """Mock the decision agent's answer"""
    agent = mocker.Mock()
    agent.run_sync.return_value.output = ProblemAssessment(
        challenge_level="Stretch", standalone_probability=0.9
    )
    mocker.patch.object(problem_assessment, "_assessment_agent", return_value=agent)
    return agent


def _problem(**kwargs):
    return PracticeProblem(
        **{"statement": "Prove it.", "parts": [], "solution": "SECRET", **kwargs}
    )


def test_problem_text():
    """The models read the problem and what it cites, but not its solution"""
    text = problem_text(
        _problem(
            statement="Find $v$. ![a plot](https://example.com/p.png)",
            parts=[{"label": "a", "body": "At $t=0$."}],
            context="Take $g = 9.8$.",
        ),
        "Mechanics",
    )
    assert text == (
        "Course: Mechanics\n\nProblem: Find $v$. [Figure: a plot]\n\n(a) At $t=0$."
        "\n\nMaterial the problem refers to: Take $g = 9.8$."
    )


def test_assess_problem(mock_agent, settings):
    """Both answers are set in one request, and asked for again only on a change"""
    problem = _problem()
    assess_problem(problem, "Algebra")
    assert problem.challenge_level == "stretch"
    assert problem.standalone_probability == 0.9
    mock_agent.run_sync.assert_called_once_with("Course: Algebra\n\nProblem: Prove it.")

    assess_problem(problem, "Algebra")
    assert mock_agent.run_sync.call_count == 1

    problem.statement = "Prove it twice."
    assess_problem(problem, "Algebra")
    assert mock_agent.run_sync.call_count == 2

    settings.OL_LLM_DECISION_MODEL = "system-one:another-model"
    assess_problem(problem, "Algebra")
    assert mock_agent.run_sync.call_count == 3


def test_assess_problem_outage(mock_agent):
    """A problem keeps its answers when the model fails, and is asked about again"""
    mock_agent.run_sync.side_effect = ConnectionError
    problem = _problem(**ASSESSED, assessment_checksum="old")
    assess_problem(problem, "Algebra")
    assert problem.challenge_level == "stretch"
    assert problem.standalone_probability == 0.9
    assert problem.assessment_checksum == "old"


@pytest.mark.parametrize(
    "model", ["system-one:some-model", "azure-decision:Decision-1.1", ""]
)
def test_assess_problem_not_configured(mock_agent, settings, model):
    """No request is made without a decision model server"""
    settings.OL_LLM_DECISION_MODEL = model
    settings.OL_LLM_SYSTEMONE_BASE_URL = ""
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = ""
    problem = _problem()
    assess_problem(problem, "Algebra")
    assert problem.standalone_probability is None
    mock_agent.run_sync.assert_not_called()


def test_assessment_questions():
    """The questions form a valid agent output type"""
    agent = Agent(
        TestModel(
            custom_output_args={
                "challenge_level": "Foundational",
                "standalone_probability": 0.2,
            }
        ),
        output_type=ProblemAssessment,
    )
    output = agent.run_sync("A problem").output
    assert output.challenge_level.name == "foundational"
    assert output.standalone_probability == 0.2


@pytest.mark.parametrize(
    ("standalone", "cut_off", "expected"),
    [
        (None, None, None),
        (0.5, 0.6, None),
        (0.49, None, "standalone probability 0.49"),
        (0.9, 0.61, "figure cut off probability 0.61"),
        (None, 1.0, "figure cut off probability 1.00"),
    ],
)
def test_rejection_reason(settings, standalone, cut_off, expected):
    """Only problems judged past a threshold are held back"""
    problem = _problem(
        standalone_probability=standalone, figure_cut_off_probability=cut_off
    )
    settings.PRACTICE_PROBLEM_MIN_STANDALONE_PROBABILITY = 0.5
    settings.PRACTICE_PROBLEM_MAX_FIGURE_CUT_OFF_PROBABILITY = 0.6
    assert rejection_reason(problem) == expected

    # the defaults only record the answers
    settings.PRACTICE_PROBLEM_MIN_STANDALONE_PROBABILITY = 0.0
    settings.PRACTICE_PROBLEM_MAX_FIGURE_CUT_OFF_PROBABILITY = 1.0
    assert rejection_reason(problem) is None


def _figure(text_at=(40, 40), background="white", mode="RGB"):
    """Return a png with text at a position"""
    image = Image.new(mode, (200, 100), background)
    ImageDraw.Draw(image).text(text_at, "Strings and Blocks", fill="black")
    file = io.BytesIO()
    image.save(file, "PNG")
    return file.getvalue()


@pytest.mark.parametrize(
    ("figure", "expected"),
    [
        (_figure(), False),
        # sliced by the top and the bottom border
        (_figure((40, -5)), True),
        (_figure((40, 95)), True),
        # a filled drawing or a photo has no page margin to judge
        (_figure((40, -5), background="#555"), False),
        # transparent, shown on white
        (_figure(background=(0, 0, 0, 0), mode="RGBA"), False),
    ],
)
def test_is_sliced(figure, expected):
    """Text that runs off the image's border is found"""
    assert is_sliced(figure) is expected


FIGURE_PROBLEM = {
    "statement": "See ![a](https://x.org/media/content_file_figures/k/v/p1_1.png).",
    # the same figure again, and an image that is not a saved figure
    "context": "![a](https://x.org/media/content_file_figures/k/v/p1_1.png)"
    " ![b](https://x.org/other.png)",
}


@pytest.fixture
def mock_storage(mocker):
    """Mock the storage's files: one intact figure"""
    storage = mocker.patch.object(problem_assessment, "default_storage")
    storage.open.side_effect = lambda _name: io.BytesIO(_figure())
    return storage


@pytest.mark.parametrize(
    ("model", "reference", "body"),
    [
        (
            "azure-decision:Decision-1.1",
            "image:figure-1.png",
            {
                "assets": {
                    "figure-1.png": {
                        "type": "image",
                        "format": "png",
                        "data_base64": base64.b64encode(_figure()).decode(),
                    }
                }
            },
        ),
        (
            "system-one:some-model",
            "<image 1>",
            {"images": [base64.b64encode(_figure()).decode()]},
        ),
    ],
)
def test_assess_problem_figures(  # noqa: PLR0913
    mock_agent, mock_storage, settings, model, reference, body
):
    """A problem's figures are sent in the form its model's server takes"""
    settings.OL_LLM_DECISION_MODEL = model
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = "https://example.com"
    mock_agent.run_sync.return_value.output = FigureProblemAssessment(
        challenge_level="Stretch",
        standalone_probability=0.9,
        figure_cut_off_probability=0.3,
    )
    problem = _problem(**FIGURE_PROBLEM)
    assess_problem(problem, "Algebra")

    mock_storage.open.assert_called_once_with("content_file_figures/k/v/p1_1.png")
    (text,), kwargs = mock_agent.run_sync.call_args
    assert text.endswith(f"Its figures: {reference}")
    assert kwargs == {
        "output_type": FigureProblemAssessment,
        "model_settings": {"extra_body": body},
    }
    assert problem.figure_cut_off_probability == 0.3
    assert problem.assessment_checksum

    # a sliced figure is certain, whatever the model says
    mock_storage.open.side_effect = lambda _name: io.BytesIO(_figure((40, -5)))
    problem.assessment_checksum = ""
    assess_problem(problem, "Algebra")
    assert problem.figure_cut_off_probability == 1.0


def test_assess_problem_figures_refused(mock_agent, mock_storage):
    """If figures can't be judged, the rest is, and they are tried again"""
    answer = mock_agent.run_sync.return_value

    def refuse_images(_text, **kwargs):
        if kwargs:
            raise ValueError
        return answer

    mock_agent.run_sync.side_effect = refuse_images
    problem = _problem(**FIGURE_PROBLEM)
    assess_problem(problem, "Algebra")
    assert problem.standalone_probability == 0.9
    assert problem.figure_cut_off_probability is None
    assert problem.assessment_checksum == ""

    mock_storage.open.side_effect = FileNotFoundError
    mock_agent.run_sync.reset_mock()
    assess_problem(problem, "Algebra")
    mock_agent.run_sync.assert_called_once()
    assert problem.assessment_checksum == ""


@pytest.mark.django_db
def test_extract_concepts(mocker):
    """Concepts are named with the unit stage's prompt, without repeats"""
    ResourceProfileConfiguration.objects.update_or_create(
        stage=ResourceProfileConfiguration.Stage.UNIT,
        defaults={"llm_model": "test/model", "prompt": "SYSTEM"},
    )
    problem = factories.PracticeProblemFactory.create(solution="SECRET")

    def answer(extractor, _prompt):
        # claims the prompt describes but a problem doesn't need are ignored
        return extractor.schema.model_validate(
            {
                "summary": "s",
                "skills": [],
                "concepts": [
                    {"label": "Newton's  second law", "kind": "concept"},
                    {"label": "newton's second law"},
                    {"label": "x" * 300},
                    *({"label": f"Concept {n}"} for n in range(5)),
                ],
            }
        ), "raw"

    mock_llm = mocker.patch.object(claims, "call_llm", side_effect=answer)
    assert extract_concepts(problem, "Mechanics") == [
        "Newton's second law",
        "x" * 256,
        "Concept 0",
        "Concept 1",
        "Concept 2",
    ]
    extractor, prompt = mock_llm.call_args.args
    assert extractor.system == "SYSTEM"
    assert problem.statement in prompt
    assert problem.learning_resource.title in prompt
    assert "Title: Mechanics" in prompt
    assert "SECRET" not in prompt


@pytest.mark.django_db
def test_concepts_checksum():
    """Concepts are out of date when the problem's text or title changes"""
    problem = factories.PracticeProblemFactory.create()
    checksum = concepts_checksum(problem, "Mechanics")
    problem.solution = "changed"
    assert concepts_checksum(problem, "Mechanics") == checksum
    problem.learning_resource.title = "changed"
    assert concepts_checksum(problem, "Mechanics") != checksum
