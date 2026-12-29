"""Tests for credential metadata generation"""

import asyncio
import json
import logging

import pytest

from learning_resources.constants import (
    CredentialMetadataField,
    LearningResourceRelationTypes,
    LearningResourceType,
)
from learning_resources.credentials import (
    FIELDS_USING_CONTENT_FILES,
    MAX_ERROR_DETAIL_CHARS,
    RESPONSE_SCHEMAS,
    BadgeCriteria,
    BadgeDescription,
    CredentialContext,
    _get_llm,
    _prepare_marketing_page,
    build_credential_context,
    generate_and_save_credential_metadata,
    generate_credential_metadata,
)
from learning_resources.etl.constants import MARKETING_PAGE_FILE_TYPE
from learning_resources.factories import (
    ContentFileFactory,
    CredentialMetadataConfigurationFactory,
    LearningResourceFactory,
)
from learning_resources.models import (
    CredentialMetadata,
    CredentialMetadataConfiguration,
    CredentialMetadataGenerationLog,
    LearningResourceRelationship,
)
from main.factories import UserFactory
from main.utils import run_on_worker_loop

# Shaped like a real scraped program page: the program's own instructors come
# before every child course's content, and the site footer trails the last
# instructor bio under no heading of its own.
MARKETING_PAGE = """
## About this course

Learn to model fluid flow.

## What you will learn

- Apply conservation laws

## Prerequisites

Multivariable calculus

## Meet your instructors

### Prof. Somebody

Author of 40 papers on things irrelevant to this credential.

## Program Contents

### Advanced Fluids

## What you will learn

- Derive the Navier-Stokes equations

## Meet your instructors

### Prof. Someone Else

Holder of 12 patents, none of them a skill the learner gained.

Massachusetts Institute of Technology
[Terms of Service](/terms)
\u00a9 2026 Massachusetts Institute of Technology
"""

LLM_RESPONSES = {
    BadgeDescription: {"description": "A course about modelling fluid flow."},
    BadgeCriteria: {"criteria": ["Applied conservation laws", "Modelled fluid flow"]},
}


def chunk(content, **kwargs):
    """Build a retrieved content-file chunk payload"""
    return {
        "point_id": kwargs.pop("point_id", "point-1"),
        "chunk_content": content,
        "title": "Syllabus",
        "file_extension": ".html",
        "file_type": "text",
        **kwargs,
    }


@pytest.fixture(autouse=True)
def credential_settings(settings):
    """Point retrieval at a fixed query and leave it enabled"""
    settings.CREDENTIAL_METADATA_CONTENT_CHUNK_LIMIT = 10
    settings.CREDENTIAL_METADATA_MIN_CHUNK_CHARS = 20
    return settings


@pytest.fixture
def mock_llm(mocker):
    """
    Return an LLM whose structured output is canned per response schema.

    `prompts` maps each response schema to the prompt it was sent, so a test
    can assert what a given field's generator actually saw.
    """

    def with_structured_output(schema):
        async def ainvoke(prompt):
            llm.prompts[schema] = prompt
            return LLM_RESPONSES[schema]

        runnable = mocker.Mock()
        runnable.ainvoke = ainvoke
        return runnable

    llm = mocker.Mock()
    llm.prompts = {}
    llm.with_structured_output.side_effect = with_structured_output
    mocker.patch("learning_resources.credentials._get_llm", return_value=llm)
    return llm


@pytest.fixture
def mock_retrieval(mocker):
    """Mock the Qdrant content-file retrieval"""
    return mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        return_value=[chunk("A syllabus chunk long enough to be kept.")],
    )


@pytest.fixture
def no_configurations():
    """
    Empty the configuration table.

    Migration 0124 seeds one configuration per field, and a
    django_db(transaction=True) test flushes those rows without restoring them
    -- so whether a test finds them depends on test order. Every test that
    cares about which configurations exist starts from here.
    """
    CredentialMetadataConfiguration.objects.all().delete()


@pytest.fixture
def configurations(no_configurations):
    """One active configuration per credential metadata field"""
    return [
        CredentialMetadataConfigurationFactory.create(
            field=field.name,
            prompt=f"Generate the {field.name}.",
            retrieval_query=(
                "syllabus" if field.name in FIELDS_USING_CONTENT_FILES else ""
            ),
        )
        for field in CredentialMetadataField
    ]


@pytest.fixture
def resource():
    """Return a course with a marketing page"""
    resource = LearningResourceFactory.create(is_course=True)
    ContentFileFactory.create(
        learning_resource=resource,
        file_type=MARKETING_PAGE_FILE_TYPE,
        content=MARKETING_PAGE,
        published=True,
    )
    return resource


@pytest.fixture
def program_configurations(no_configurations):
    """One active program configuration per credential metadata field"""
    return [
        CredentialMetadataConfigurationFactory.create(
            field=field.name,
            resource_type=LearningResourceType.program.name,
            prompt=f"Generate the program {field.name}.",
        )
        for field in CredentialMetadataField
    ]


def add_marketing_page(resource):
    """Give a resource the marketing page generation requires"""
    ContentFileFactory.create(
        learning_resource=resource,
        file_type=MARKETING_PAGE_FILE_TYPE,
        content=MARKETING_PAGE,
        published=True,
    )


def add_course(program, criteria, *, position=0, published=True):
    """Add a course to a program, with `criteria` already generated or not"""
    course = LearningResourceFactory.create(is_course=True, published=published)
    if criteria:
        CredentialMetadata.objects.create(
            learning_resource=course, description="A course.", criteria=criteria
        )
    LearningResourceRelationship.objects.create(
        parent=program,
        child=course,
        position=position,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES.value,
    )
    return course


@pytest.fixture
def program():
    """
    Return a program with a marketing page and no courses yet.

    `program__courses=[]` because ProgramFactory otherwise attaches one to
    three random courses, none of which has criteria -- every program would
    then be skipped for courses the test never asked for.
    """
    program = LearningResourceFactory.create(is_program=True, program__courses=[])
    add_marketing_page(program)
    return program


def test_prepare_marketing_page_drops_instructors():
    """Every instructor section goes, wherever on the page it appears"""
    prepared = _prepare_marketing_page(MARKETING_PAGE)
    assert "Apply conservation laws" in prepared
    assert "Prof. Somebody" not in prepared
    assert "40 papers" not in prepared
    assert "Prof. Someone Else" not in prepared
    assert "12 patents" not in prepared


def test_prepare_marketing_page_keeps_content_after_an_instructor_section():
    """
    An instructor heading is not the end of the page.

    A program page carries the program's own instructors ahead of every child
    course's content; cutting the tail at that heading threw all of it away.
    """
    prepared = _prepare_marketing_page(MARKETING_PAGE)
    assert "## Program Contents" in prepared
    assert "Advanced Fluids" in prepared
    assert "Derive the Navier-Stokes equations" in prepared


def test_prepare_marketing_page_keeps_content_after_a_footer():
    """
    A copyright line does not mean the page is over.

    A program page concatenates its child courses' pages, so the first child's
    footer sits in the middle of it.
    """
    page = (
        MARKETING_PAGE
        + """
\u00a9 2026 Massachusetts Institute of Technology

## What you will learn

- Solve the heat equation
"""
    )
    prepared = _prepare_marketing_page(page)
    assert "Solve the heat equation" in prepared


def test_prepare_marketing_page_drops_prerequisites():
    """
    Prerequisites are the opposite of an outcome.

    Left in, the model reported prerequisite mathematics as a skill the learner
    gained on completion.
    """
    prepared = _prepare_marketing_page(MARKETING_PAGE)
    assert "Multivariable calculus" not in prepared
    assert "Prerequisites" not in prepared


def test_prepare_marketing_page_drops_sections_of_nested_courses():
    """
    A course's sections go from a program page that nests its headings.

    The data platform's program pages put each course two heading levels down,
    so a course's prerequisites sit under an h4.
    """
    page = """
# Fluids program

## Program Contents

### Advanced Fluids

#### Prerequisites

Multivariable calculus

#### What you will learn

- Derive the Navier-Stokes equations

#### Instructors

##### Prof. Somebody

Author of 40 papers.

### Heat Transfer

Solve the heat equation.
"""
    prepared = _prepare_marketing_page(page)
    assert "Multivariable calculus" not in prepared
    assert "Prof. Somebody" not in prepared
    assert "40 papers" not in prepared
    assert "Advanced Fluids" in prepared
    assert "Derive the Navier-Stokes equations" in prepared
    assert "### Heat Transfer\n\nSolve the heat equation." in prepared


@pytest.mark.parametrize(
    ("heading", "dropped"),
    [
        ("## Instructors", True),
        ("## Faculty", True),
        ("### What are the prerequisites?", True),
        ("### Are there any prerequisites?", True),
        ("### Course Overviews and Prerequisites", False),
        ("### Faculty Development for Online Teaching", False),
        ("### Prerequisites for Quantum Computing", False),
        ("## Faculty & Team", False),
        ("#Prerequisites", False),
    ],
)
def test_prepare_marketing_page_dropped_titles(heading, dropped):
    """Only a heading that opens a dropped section takes its text with it"""
    prepared = _prepare_marketing_page(f"## About\n\nKept.\n\n{heading}\n\nBody.")
    assert "Kept." in prepared
    assert ("Body." not in prepared) is dropped


def test_prepare_marketing_page_h2_ends_a_dropped_h1():
    """An h2 after a dropped h1 is kept, since scraped pages mix the two"""
    prepared = _prepare_marketing_page("# Prerequisites\n\nAlgebra\n\n## Outcomes\n\nX")
    assert "Algebra" not in prepared
    assert "## Outcomes" in prepared


@pytest.mark.parametrize("content", ["", "   \n  "])
def test_prepare_marketing_page_empty(content):
    """An empty page contributes no section at all"""
    assert _prepare_marketing_page(content) == ""


@pytest.mark.django_db(transaction=True)
def test_build_credential_context_uses_every_source(resource, mock_retrieval):
    """Context should carry resource metadata, the marketing page and chunks"""
    context = asyncio.run(build_credential_context(resource, "syllabus"))

    assert resource.title in context.metadata
    assert resource.readable_id in context.metadata
    # The url is deliberately excluded: with it in context the model invented
    # criteria URIs from it.
    assert resource.url not in context.metadata
    assert "Apply conservation laws" in context.marketing_page
    assert context.chunks == [
        (
            "point-1",
            "### Course content: Syllabus\n\nA syllabus chunk long enough to be kept.",
        )
    ]
    mock_retrieval.assert_called_once_with(resource, "syllabus", limit=10)


@pytest.mark.django_db(transaction=True)
def test_metadata_is_json_keyed_by_field(resource, mock_retrieval):
    """The metadata block is JSON, so every value arrives labelled"""
    run = resource.best_run
    run.description = "What this particular run covers."
    run.save()

    context = asyncio.run(build_credential_context(resource, "syllabus"))
    values = json.loads(context.metadata.removeprefix("## Course information\n"))

    assert values["title"] == resource.title
    assert values["readable_id"] == resource.readable_id
    assert values["description"] == resource.description
    assert values["run_description"] == "What this particular run covers."
    assert values["topics"] == [topic.name for topic in resource.topics.all()]
    # Empty fields are dropped rather than sent as blanks, and the url is
    # never sent at all.
    assert "url" not in values
    assert all(value for value in values.values())


@pytest.mark.django_db(transaction=True)
def test_build_credential_context_without_marketing_page(mock_retrieval):
    """A resource with no marketing page still gets a context"""
    resource = LearningResourceFactory.create(is_course=True)
    context = asyncio.run(build_credential_context(resource, "syllabus"))

    assert context.marketing_page == ""
    assert context.metadata
    assert len(context.chunks) == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "unusable",
    [
        {"chunk_content": "too short"},
        {"file_extension": ".xml"},
        {"file_extension": ".sjson"},
        {"file_type": MARKETING_PAGE_FILE_TYPE},
    ],
)
def test_build_credential_context_filters_chunks(resource, mocker, unusable):
    """Stub blocks, structure markup and the marketing page are not chunks"""
    payload = chunk("A syllabus chunk long enough to be kept.", **unusable)
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        return_value=[payload],
    )
    context = asyncio.run(build_credential_context(resource, "syllabus"))
    assert context.chunks == []


@pytest.mark.django_db(transaction=True)
def test_build_credential_context_survives_retrieval_failure(resource, mocker):
    """A Qdrant failure degrades the context instead of failing the request"""
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        side_effect=ConnectionError("qdrant is down"),
    )
    context = asyncio.run(build_credential_context(resource, "syllabus"))

    assert context.chunks == []
    assert "Apply conservation laws" in context.marketing_page


def test_assemble_includes_every_source_highest_scoring_first():
    """Metadata, then the marketing page, then chunks in retrieval order"""
    context = CredentialContext(
        metadata="## Course information\n- Title: Fluids",
        marketing_page="## Marketing page\n\nAbout this course.",
        chunks=[
            ("first", "the highest scoring chunk"),
            ("second", "the next chunk"),
        ],
    )
    text, point_ids = context.assemble()

    assert text == (
        "## Course information\n- Title: Fluids\n\n"
        "## Marketing page\n\nAbout this course.\n\n"
        "the highest scoring chunk\n\n"
        "the next chunk"
    )
    assert point_ids == ["first", "second"]


def test_assemble_without_evidence():
    """Course information and the marketing page stand on their own"""
    context = CredentialContext(
        metadata="## Course information\n- Title: Fluids",
        marketing_page="## Marketing page\n\nAbout this course.",
        chunks=[("first", "the highest scoring chunk")],
    )
    text, point_ids = context.assemble(include_evidence=False)

    assert text == (
        "## Course information\n- Title: Fluids\n\n"
        "## Marketing page\n\nAbout this course."
    )
    assert point_ids == []


def test_assemble_omits_a_missing_marketing_page():
    """A resource with no marketing page leaves no empty gap in the context"""
    context = CredentialContext(
        metadata="## Course information\n- Title: Fluids",
        marketing_page="",
        chunks=[("chunk-1", "a chunk")],
    )
    text, point_ids = context.assemble()

    assert text == "## Course information\n- Title: Fluids\n\na chunk"
    assert point_ids == ["chunk-1"]


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata(
    resource, configurations, mock_llm, mock_retrieval
):
    """Both fields are generated, each keyed by its field name"""
    user = UserFactory.create()
    generated = asyncio.run(generate_credential_metadata(resource, user=user))

    assert generated.fields["description"] == "A course about modelling fluid flow."
    assert generated.fields["criteria"] == [
        "Applied conservation laws",
        "Modelled fluid flow",
    ]
    # Nothing to explain when every configured field generated.
    assert generated.errors == {}
    # One context, one call per field over it.
    assert mock_retrieval.call_count == 1


@pytest.mark.django_db(transaction=True)
def test_only_criteria_is_generated_from_course_content(
    resource, configurations, mock_llm, mock_retrieval
):
    """
    Retrieved content files go to the criteria prompt alone.

    Criteria are claims about what a learner did, so they need the course's own
    material. A description is 1-2 sentences about what the course is, which the
    metadata and marketing page already say.
    """
    asyncio.run(generate_credential_metadata(resource))

    chunk_text = "A syllabus chunk long enough to be kept."
    assert chunk_text in mock_llm.prompts[BadgeCriteria]
    assert chunk_text not in mock_llm.prompts[BadgeDescription]
    # Both still get everything the course says about itself.
    for prompt in mock_llm.prompts.values():
        assert resource.title in prompt
        assert "Apply conservation laws" in prompt


@pytest.mark.django_db(transaction=True)
def test_retrieval_query_comes_from_the_admin(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """The query is whatever the criteria configuration says it is"""
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.criteria.name,
        retrieval_query="grading rubric and assessments",
    )

    asyncio.run(generate_credential_metadata(resource))

    mock_retrieval.assert_called_once_with(
        resource, "grading rubric and assessments", limit=10
    )


@pytest.mark.django_db(transaction=True)
def test_a_blank_retrieval_query_retrieves_nothing(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """There is no vector search to run without a query"""
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.criteria.name, retrieval_query=""
    )

    asyncio.run(generate_credential_metadata(resource))

    mock_retrieval.assert_not_called()
    assert mock_llm.prompts[BadgeCriteria]


@pytest.mark.django_db(transaction=True)
def test_description_only_generation_skips_retrieval(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """
    With no field needing course content, Qdrant is never queried.

    Even with a query set on the description row: the query is read from the
    fields generated out of course content, not from whichever row has one.
    """
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name,
        retrieval_query="syllabus",
    )

    asyncio.run(generate_credential_metadata(resource))

    mock_retrieval.assert_not_called()
    assert mock_llm.prompts[BadgeDescription]


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_logs_generations(
    resource, configurations, mock_llm, mock_retrieval
):
    """Every field generated appends a row recording how it was generated"""
    user = UserFactory.create()
    asyncio.run(generate_credential_metadata(resource, user=user))

    generations = CredentialMetadataGenerationLog.objects.filter(
        learning_resource=resource
    )
    assert generations.count() == len(configurations)
    for configuration in configurations:
        generation = generations.get(field=configuration.field)
        assert (
            generation.response == LLM_RESPONSES[RESPONSE_SCHEMAS[configuration.field]]
        )
        # The prompt is snapshotted, not referenced: it is admin-editable, and
        # a response stored against a mutated prompt says nothing.
        assert generation.prompt_text == configuration.prompt
        assert generation.llm_model == configuration.llm_model
        assert generation.context_tokens > 0
        assert resource.title in generation.context_text
        # Only the fields generated from course content record chunks.
        assert generation.retrieved_point_ids == (
            ["point-1"] if configuration.field in FIELDS_USING_CONTENT_FILES else []
        )
        assert generation.generated_by == user
        assert generation.error == ""
        assert generation.latency_ms is not None


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_records_a_failure(
    resource, configurations, mocker, mock_retrieval
):
    """A field whose call fails is logged and left out of the response"""

    def with_structured_output(schema):
        runnable = mocker.Mock()
        if schema is BadgeCriteria:
            runnable.ainvoke = mocker.AsyncMock(side_effect=ValueError("no criteria"))
        else:
            runnable.ainvoke = mocker.AsyncMock(return_value=LLM_RESPONSES[schema])
        return runnable

    llm = mocker.Mock()
    llm.with_structured_output.side_effect = with_structured_output
    mocker.patch("learning_resources.credentials._get_llm", return_value=llm)

    generated = asyncio.run(generate_credential_metadata(resource))

    # Absent rather than empty, so a caller cannot overwrite a good value with
    # a blank one -- and the error says which of the two it is.
    assert "criteria" not in generated.fields
    assert generated.fields["description"] == "A course about modelling fluid flow."
    assert "no criteria" in generated.errors["criteria"]
    assert "description" not in generated.errors

    failure = CredentialMetadataGenerationLog.objects.get(
        learning_resource=resource, field=CredentialMetadataField.criteria.name
    )
    assert failure.response is None
    assert "no criteria" in failure.error


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_omits_empty_values(
    resource, configurations, mocker, mock_retrieval
):
    """An empty draft is left out rather than returned as a blank field"""
    empty = {
        BadgeDescription: {"description": ""},
        BadgeCriteria: {"criteria": ["", None]},
    }

    def with_structured_output(schema):
        runnable = mocker.Mock()
        runnable.ainvoke = mocker.AsyncMock(return_value=empty[schema])
        return runnable

    llm = mocker.Mock()
    llm.with_structured_output.side_effect = with_structured_output
    mocker.patch("learning_resources.credentials._get_llm", return_value=llm)

    generated = asyncio.run(generate_credential_metadata(resource))

    assert generated.fields == {}
    # A call that succeeded and returned nothing reads differently to a caller
    # than one that failed, so it does not borrow a provider error message.
    assert generated.errors == {
        "description": "The model returned no description.",
        "criteria": "The model returned no criteria.",
    }
    # The empty responses are still logged: what the model returned is the
    # point of the record.
    assert CredentialMetadataGenerationLog.objects.count() == len(configurations)


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_skips_inactive_configurations(
    resource, configurations, mock_llm, mock_retrieval
):
    """An inactive configuration generates nothing for its field"""
    configuration = configurations[0]
    configuration.is_active = False
    configuration.save()

    generated = asyncio.run(generate_credential_metadata(resource))

    # Nothing was asked of the field, so there is nothing to explain either.
    assert configuration.field not in generated.fields
    assert configuration.field not in generated.errors
    assert not CredentialMetadataGenerationLog.objects.filter(
        field=configuration.field
    ).exists()


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_without_configurations(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """With nothing configured there is nothing to generate, and no LLM call"""
    assert asyncio.run(generate_credential_metadata(resource)) == ({}, {})
    assert not CredentialMetadataGenerationLog.objects.exists()
    mock_llm.with_structured_output.assert_not_called()


@pytest.mark.django_db
def test_get_llm_bounds_the_request(settings):
    """
    The LLM is built with a request timeout.

    Without one litellm waits 6000 seconds, long past the gateway's read
    timeout, and a hung call keeps spending after the client has given up.
    """
    settings.CREDENTIAL_METADATA_LLM_TIMEOUT = 90
    configuration = CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name
    )

    assert _get_llm(configuration).request_timeout == 90


def test_get_llm_azure_model(settings, mocker):
    """An azure/ model is routed to Azure OpenAI with an Entra token provider"""
    settings.AZURE_OPENAI_ENDPOINT = "https://ol-openai-test.openai.azure.com/"
    settings.AZURE_OPENAI_API_VERSION = "2024-10-21"
    settings.CREDENTIAL_METADATA_LLM_TIMEOUT = 90
    token_provider = mocker.Mock()
    mocker.patch(
        "main.azure_openai.azure_ad_token_provider", return_value=token_provider
    )
    configuration = CredentialMetadataConfigurationFactory.build(
        field=CredentialMetadataField.description.name, llm_model="azure/gpt-4o"
    )

    llm = _get_llm(configuration)

    assert llm.model == "azure/gpt-4o"
    assert llm.request_timeout == 90
    assert llm.custom_llm_provider == "azure"
    assert llm.api_base is None
    assert llm.model_kwargs == {
        "base_url": "https://ol-openai-test.openai.azure.com/",
        "api_version": "2024-10-21",
        "azure_ad_token_provider": token_provider,
    }


def test_get_llm_openai_model_unchanged(settings):
    """Models without the azure/ prefix keep using the LiteLLM API base"""
    settings.LITELLM_API_BASE = "https://litellm.test/api/"
    settings.AZURE_OPENAI_ENDPOINT = "https://ol-openai-test.openai.azure.com/"
    configuration = CredentialMetadataConfigurationFactory.build(
        field=CredentialMetadataField.description.name, llm_model="gpt-4o"
    )

    llm = _get_llm(configuration)

    assert llm.api_base == "https://litellm.test/api/"
    assert llm.custom_llm_provider is None
    assert llm.model_kwargs == {}


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_truncates_a_long_error(
    resource, no_configurations, mocker, mock_retrieval
):
    """
    A provider error is trimmed to one line before it reaches the response.

    litellm quotes the upstream response body in its exceptions, which the log
    row is the place for -- see MAX_ERROR_DETAIL_CHARS.
    """
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name
    )
    detail = "provider said no\n" * 200
    llm = mocker.Mock()
    llm.with_structured_output.return_value.ainvoke = mocker.AsyncMock(
        side_effect=ValueError(detail)
    )
    mocker.patch("learning_resources.credentials._get_llm", return_value=llm)

    generated = asyncio.run(generate_credential_metadata(resource))

    error = generated.errors["description"]
    assert len(error) == MAX_ERROR_DETAIL_CHARS + len("...")
    assert error.startswith("provider said no provider said no")
    assert error.endswith("...")
    # The record keeps what the response cannot carry.
    log = CredentialMetadataGenerationLog.objects.get(learning_resource=resource)
    assert detail in log.error


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_uses_the_resource_types_prompts(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """
    A course is generated from the course prompts, not another type's.

    Prompts are configured per resource type, and the prompt is the whole of
    what distinguishes them: pointed at a program's prompt, a course would
    produce criteria describing a set of courses it is not.
    """
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name,
        resource_type=LearningResourceType.course.name,
        prompt="COURSE PROMPT",
    )
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name,
        resource_type=LearningResourceType.program.name,
        prompt="PROGRAM PROMPT",
    )

    asyncio.run(generate_credential_metadata(resource))

    assert "COURSE PROMPT" in mock_llm.prompts[BadgeDescription]
    assert "PROGRAM PROMPT" not in mock_llm.prompts[BadgeDescription]


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_without_a_configuration_for_the_type(
    resource, no_configurations, mock_llm, mock_retrieval, caplog
):
    """
    Another type's configuration is not a fallback.

    A course with no course prompt generates nothing rather than borrowing
    the program one -- silently issuing a credential from the wrong prompt is
    worse than issuing none.
    """
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.description.name,
        resource_type=LearningResourceType.program.name,
    )

    with caplog.at_level(logging.WARNING):
        generated = asyncio.run(generate_credential_metadata(resource))

    assert generated == ({}, {})
    assert mock_llm.prompts == {}
    assert "No active course CredentialMetadataConfiguration" in caplog.text


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_for_a_subset_of_fields(
    resource, configurations, mock_llm, mock_retrieval
):
    """
    `fields` narrows generation to what was asked for.

    A resource whose description stored but whose criteria did not is
    regenerated for criteria alone: the description already in force is
    neither billed for again nor replaced.
    """
    generated = asyncio.run(generate_credential_metadata(resource, fields=["criteria"]))

    assert set(generated.fields) == {"criteria"}
    # Nothing is owed for a field nobody asked about.
    assert generated.errors == {}
    assert BadgeDescription not in mock_llm.prompts
    assert BadgeCriteria in mock_llm.prompts


@pytest.mark.django_db(transaction=True)
def test_generating_only_a_description_skips_retrieval(
    resource, configurations, mock_llm, mock_retrieval
):
    """
    The retrieval query comes from the narrowed configurations.

    Only criteria reads course content, so a description-only run has nothing
    to retrieve for and does not pay Qdrant for chunks no prompt will see.
    """
    generated = asyncio.run(
        generate_credential_metadata(resource, fields=["description"])
    )

    assert set(generated.fields) == {"description"}
    mock_retrieval.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_generate_credential_metadata_with_no_fields(
    resource, configurations, mock_llm, mock_retrieval, caplog
):
    """
    An empty `fields` generates nothing, rather than falling back to all.

    The caller asked for no field in particular -- a row that filled in
    between being queued and being run -- which is not a licence to
    regenerate the whole of it.
    """
    with caplog.at_level(logging.WARNING):
        generated = asyncio.run(generate_credential_metadata(resource, fields=[]))

    assert generated == ({}, {})
    assert mock_llm.prompts == {}
    assert "No active course CredentialMetadataConfiguration" in caplog.text


@pytest.mark.django_db(transaction=True)
def test_generate_and_save_credential_metadata_keeps_the_fields_not_asked_for(
    resource, configurations, mock_llm, mock_retrieval
):
    """
    A scoped regeneration leaves the stored fields it did not generate alone.

    Both fields are editable in the admin, so the description on a row whose
    criteria never generated may have been corrected by hand. Regenerating
    the row whole would replace it on the next sweep.
    """
    CredentialMetadata.objects.create(
        learning_resource=resource,
        description="ORIGINAL REVIEWED DESCRIPTION",
        criteria=[],
    )

    run_on_worker_loop(
        generate_and_save_credential_metadata(resource, fields=["criteria"])
    )

    stored = CredentialMetadata.objects.get(learning_resource=resource)
    assert stored.description == "ORIGINAL REVIEWED DESCRIPTION"
    assert stored.criteria == [
        "Applied conservation laws",
        "Modelled fluid flow",
    ]


@pytest.mark.django_db(transaction=True)
def test_program_criteria_come_from_its_courses(
    program, program_configurations, mock_llm, mock_retrieval
):
    """
    A program's criteria prompt is given its courses' generated criteria.

    That is the evidence for a program: it has no content files of its own,
    and its criteria are claims about what completing its courses shows.
    """
    add_course(program, ["Applied conservation laws"], position=0)
    add_course(program, ["Derived the Navier-Stokes equations"], position=1)

    generated = asyncio.run(generate_credential_metadata(program))

    criteria_prompt = mock_llm.prompts[BadgeCriteria]
    assert "Applied conservation laws" in criteria_prompt
    assert "Derived the Navier-Stokes equations" in criteria_prompt
    # The description is what the program is, not what the learner did.
    assert "Applied conservation laws" not in mock_llm.prompts[BadgeDescription]
    assert generated.errors == {}


@pytest.mark.django_db(transaction=True)
def test_program_criteria_follow_the_programs_own_order(
    program, program_configurations, mock_llm, mock_retrieval
):
    """The courses appear in the order the program lists them"""
    add_course(program, ["Second course criterion"], position=1)
    add_course(program, ["First course criterion"], position=0)

    asyncio.run(generate_credential_metadata(program))

    criteria_prompt = mock_llm.prompts[BadgeCriteria]
    assert criteria_prompt.index("First course criterion") < criteria_prompt.index(
        "Second course criterion"
    )


@pytest.mark.django_db(transaction=True)
def test_program_does_not_retrieve_content_files(
    program, no_configurations, mock_llm, mock_retrieval
):
    """
    A program never queries Qdrant, whatever its configuration says.

    Its evidence is its courses' criteria. A retrieval_query left in the
    program row -- copied from the course one, say -- would otherwise pay for
    chunks of a resource that has no content files of its own.
    """
    for field in CredentialMetadataField:
        CredentialMetadataConfigurationFactory.create(
            field=field.name,
            resource_type=LearningResourceType.program.name,
            retrieval_query="syllabus",
        )
    add_course(program, ["Applied conservation laws"])

    asyncio.run(generate_credential_metadata(program))

    mock_retrieval.assert_not_called()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("configurations")
def test_program_skipped_until_every_course_has_criteria(
    program, program_configurations, mock_llm, mock_retrieval, caplog
):
    """
    A program whose courses cannot all be generated for yet is skipped.

    Its criteria are claims about completing the whole program, so criteria
    built from some of its courses state less than the credential is for.
    The course here has no marketing page, so generating it first fails too.
    Storing nothing leaves the sweep to pick the program up again once the
    last course generates.
    """
    add_course(program, ["Applied conservation laws"])
    pending = add_course(program, None)

    with caplog.at_level(logging.WARNING):
        generated = asyncio.run(generate_credential_metadata(program))

    assert generated.fields == {}
    assert set(generated.errors) == {field.name for field in CredentialMetadataField}
    assert "missing its courses' criteria" in generated.errors["criteria"]
    # No LLM call at all: the description is skipped with the criteria.
    assert mock_llm.prompts == {}
    # The log names the course still to be generated for.
    assert pending.readable_id in caplog.text


@pytest.mark.django_db(transaction=True)
def test_program_without_a_marketing_page_is_skipped(
    program_configurations, mock_llm, mock_retrieval, caplog
):
    """
    A program with no marketing page is skipped, as a course would be.

    Its courses' criteria say what the learner did but not what the program
    is, so a description written without the page would be invention.
    """
    program = LearningResourceFactory.create(is_program=True, program__courses=[])
    add_course(program, ["Applied conservation laws"])

    with caplog.at_level(logging.WARNING):
        generated = asyncio.run(generate_credential_metadata(program))

    assert generated.fields == {}
    assert "missing its marketing page" in generated.errors["criteria"]
    assert mock_llm.prompts == {}
    assert "Not generating credential metadata" in caplog.text


@pytest.mark.django_db(transaction=True)
def test_program_with_no_courses_is_skipped(
    program, program_configurations, mock_llm, mock_retrieval
):
    """A program with no courses has nothing to base criteria on"""
    generated = asyncio.run(generate_credential_metadata(program))

    assert generated.fields == {}
    assert "missing its courses' criteria" in generated.errors["criteria"]
    assert mock_llm.prompts == {}


@pytest.mark.django_db(transaction=True)
def test_program_ignores_an_unpublished_course(
    program, program_configurations, mock_llm, mock_retrieval
):
    """
    An unpublished course neither contributes criteria nor blocks the program.

    The sweep does not generate for unpublished resources, so requiring its
    criteria would hold the program back for as long as it stays unpublished.
    """
    add_course(program, ["Applied conservation laws"])
    add_course(program, None, published=False)

    generated = asyncio.run(generate_credential_metadata(program))

    assert generated.errors == {}
    assert generated.fields["criteria"] == [
        "Applied conservation laws",
        "Modelled fluid flow",
    ]


@pytest.mark.django_db(transaction=True)
def test_program_only_fills_what_a_child_is_missing(
    program, configurations, program_configurations, mock_llm, mock_retrieval
):
    """A child's stored description is kept; only its criteria are generated"""
    course = add_course(program, None)
    add_marketing_page(course)
    CredentialMetadata.objects.create(
        learning_resource=course, description="REVIEWED", criteria=[]
    )

    asyncio.run(generate_and_save_credential_metadata(program))

    stored = CredentialMetadata.objects.get(learning_resource=course)
    assert stored.description == "REVIEWED"
    assert stored.criteria == LLM_RESPONSES[BadgeCriteria]["criteria"]


@pytest.mark.django_db(transaction=True)
def test_program_description_only_ignores_course_criteria(
    program, program_configurations, mock_llm, mock_retrieval
):
    """
    A description-only run is not blocked by a course without criteria.

    The description is written from the program's own metadata and marketing
    page, so a course still to be generated for has no bearing on it --
    skipping would strand the description behind criteria it never reads.
    """
    add_course(program, None)

    generated = asyncio.run(
        generate_credential_metadata(program, fields=["description"])
    )

    assert set(generated.fields) == {"description"}
    assert generated.errors == {}


@pytest.mark.django_db(transaction=True)
def test_generate_and_save_credential_metadata(
    resource, configurations, mock_llm, mock_retrieval
):
    """The generated fields are stored as well as returned"""
    generated = run_on_worker_loop(generate_and_save_credential_metadata(resource))

    stored = CredentialMetadata.objects.get(learning_resource=resource)
    assert stored.description == generated.fields["description"]
    assert stored.criteria == generated.fields["criteria"]


@pytest.mark.django_db(transaction=True)
def test_generate_and_save_stores_nothing_when_nothing_generated(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """A run with nothing to generate leaves no row behind"""
    generated = run_on_worker_loop(generate_and_save_credential_metadata(resource))

    assert generated.fields == {}
    assert not CredentialMetadata.objects.filter(learning_resource=resource).exists()


@pytest.mark.django_db(transaction=True)
def test_generate_and_save_over_several_resources_in_one_process(
    resource, configurations, mock_llm, mock_retrieval
):
    """
    A sweep generates with full context for every resource, not just the first.

    This is the regression test for the sync-to-async bridge. The clients
    retrieval reaches are @cache'd and bound to the event loop that was alive
    when they were built, so a loop per resource (asyncio.run, async_to_sync)
    leaves resource two driving a cached channel onto a closed loop.
    `_retrieve_chunks` catches that exception, after which generation is
    skipped because required course content is missing. The assertions that
    retrieval ran once per resource and that both rows were stored therefore
    prove every resource used the live loop.
    """
    second = LearningResourceFactory.create(is_course=True)
    ContentFileFactory.create(
        learning_resource=second,
        file_type=MARKETING_PAGE_FILE_TYPE,
        content=MARKETING_PAGE,
        published=True,
    )

    for each in (resource, second):
        run_on_worker_loop(generate_and_save_credential_metadata(each))

    assert mock_retrieval.call_count == 2
    assert CredentialMetadata.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_generation_stops_without_a_marketing_page(
    configurations, mock_llm, mock_retrieval, caplog
):
    """
    A resource with no marketing page is not generated for.

    Its metadata alone would still produce plausible-looking output, which is
    the problem: there is no way to tell it apart from a result with the
    course behind it.
    """
    resource = LearningResourceFactory.create(is_course=True)

    generated = asyncio.run(generate_credential_metadata(resource))

    assert generated.fields == {}
    assert set(generated.errors) == {field.name for field in CredentialMetadataField}
    assert "missing its marketing page" in generated.errors["description"]
    # No LLM call: an incomplete course costs nothing.
    assert mock_llm.prompts == {}
    assert "Not generating credential metadata" in caplog.text


@pytest.mark.django_db(transaction=True)
def test_generation_stops_without_course_content(
    resource, configurations, mock_llm, mocker, caplog
):
    """A resource with nothing indexed is not generated for"""
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        return_value=[],
    )

    generated = asyncio.run(generate_credential_metadata(resource))

    assert generated.fields == {}
    assert "missing its course content" in generated.errors["criteria"]
    assert mock_llm.prompts == {}
    assert "Not generating credential metadata" in caplog.text


@pytest.mark.django_db(transaction=True)
def test_missing_context_is_a_warning_without_a_traceback(
    configurations, mock_llm, mock_retrieval, caplog
):
    """
    An incomplete course logs one warning, not an ERROR traceback.

    A course whose marketing page has not been scraped yet is an ordinary
    state of the catalogue, and during a Qdrant outage the daily sweep would
    otherwise print two contradictory tracebacks per affected course -- the
    retrieval failure's, and one for a decision that has no traceback of its
    own.
    """
    resource = LearningResourceFactory.create(is_course=True)

    with caplog.at_level(logging.DEBUG, logger="learning_resources.credentials"):
        asyncio.run(generate_credential_metadata(resource))

    records = [
        record
        for record in caplog.records
        if "Not generating credential metadata" in record.message
    ]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert records[0].exc_info is None


@pytest.mark.django_db(transaction=True)
def test_retrieval_failure_says_generation_is_skipped(
    resource, configurations, mock_llm, mocker, caplog
):
    """
    The retrieval failure log says what now actually happens.

    It used to promise generation from the metadata and marketing page alone,
    which contradicted the abort logged right after it.
    """
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        side_effect=ConnectionError("qdrant is down"),
    )

    asyncio.run(generate_credential_metadata(resource))

    assert "skipping generation" in caplog.text
    assert "marketing page alone" not in caplog.text


@pytest.mark.django_db(transaction=True)
def test_generation_stops_when_retrieval_fails(
    resource, configurations, mock_llm, mocker
):
    """
    A Qdrant failure stops generation rather than degrading it.

    This is the case that used to succeed quietly, and is what made a broken
    event loop in the sweep invisible: criteria generated from marketing copy
    with none of the course's content read the same as criteria with it.
    """
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        side_effect=ConnectionError("qdrant is down"),
    )

    generated = asyncio.run(generate_credential_metadata(resource))

    assert generated.fields == {}
    assert "missing its course content" in generated.errors["criteria"]
    assert mock_llm.prompts == {}


@pytest.mark.django_db(transaction=True)
def test_generation_names_every_missing_source(
    configurations, mock_llm, mocker, caplog
):
    """Both missing sources are named, so one fix does not hide the other"""
    resource = LearningResourceFactory.create(is_course=True)
    mocker.patch(
        "learning_resources.credentials.async_content_file_chunks_for_resource",
        return_value=[],
    )

    generated = asyncio.run(generate_credential_metadata(resource))

    assert (
        "missing its marketing page and course content"
        in generated.errors["description"]
    )


@pytest.mark.django_db(transaction=True)
def test_generation_without_retrieval_needs_no_content(
    resource, no_configurations, mock_llm, mock_retrieval
):
    """
    A blank retrieval_query still generates from the marketing page alone.

    Empty chunks are only a missing source when content was actually asked
    for: a configuration with no query has said the marketing page is enough,
    and demanding content would block that setup entirely.
    """
    CredentialMetadataConfigurationFactory.create(
        field=CredentialMetadataField.criteria.name, retrieval_query=""
    )

    generated = asyncio.run(generate_credential_metadata(resource))

    mock_retrieval.assert_not_called()
    assert generated.fields["criteria"]
    assert generated.errors == {}


@pytest.mark.django_db(transaction=True)
def test_generate_and_save_stores_nothing_for_an_incomplete_course(
    configurations, mock_llm, mock_retrieval
):
    """An incomplete course is left with no stored metadata, so it is retried"""
    resource = LearningResourceFactory.create(is_course=True)

    run_on_worker_loop(generate_and_save_credential_metadata(resource))

    assert not CredentialMetadata.objects.filter(learning_resource=resource).exists()
