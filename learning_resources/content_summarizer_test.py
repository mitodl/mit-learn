import pytest
from django.core.exceptions import ImproperlyConfigured

from learning_resources.constants import (
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_PAGE,
    PlatformType,
)
from learning_resources.content_summarizer import ContentSummarizer
from learning_resources.exceptions import (
    FlashcardsGenerationError,
    SummaryGenerationError,
)
from learning_resources.factories import (
    ContentFileFactory,
    ContentSummarizerConfigurationFactory,
    LearningResourceFactory,
    LearningResourceRunFactory,
)
from learning_resources.models import ContentFile

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def setup_settings(settings):
    settings.LITELLM_API_BASE = "https://test/api/"


@pytest.fixture
def mock_summarize_single_content_file(mocker):
    """Fixture for mocking the process single file method"""
    return mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_single_content_file"
    )


@pytest.mark.parametrize(
    (
        "content",
        "content_extension",
        "allowed_extensions",
        "content_type",
        "allowed_content_types",
        "config_is_active",
        "expected_count",
    ),
    [
        (
            "Test content",
            ".srt",
            [".pdf"],
            CONTENT_TYPE_FILE,
            [CONTENT_TYPE_PAGE],
            True,
            0,
        ),
        (
            "Test content",
            ".srt",
            [".pdf"],
            CONTENT_TYPE_FILE,
            [CONTENT_TYPE_PAGE],
            False,
            0,
        ),
        (
            "Test content",
            ".srt",
            [".srt"],
            CONTENT_TYPE_FILE,
            [CONTENT_TYPE_FILE],
            False,
            0,
        ),
        ("Test content", ".srt", [""], CONTENT_TYPE_FILE, [CONTENT_TYPE_FILE], True, 0),
        ("Test content", ".srt", [""], CONTENT_TYPE_FILE, [""], True, 0),
        ("", ".srt", [".srt"], CONTENT_TYPE_FILE, [CONTENT_TYPE_FILE], True, 0),
        (
            "Test content",
            ".srt",
            [".srt"],
            CONTENT_TYPE_FILE,
            [CONTENT_TYPE_FILE],
            True,
            1,
        ),
        (
            "Test content",
            ".sjson",
            [".sjson"],
            CONTENT_TYPE_FILE,
            [CONTENT_TYPE_FILE],
            True,
            1,
        ),
    ],
)
def test_get_unprocessed_content_file_ids(  # noqa: PLR0913
    content,
    content_extension,
    allowed_extensions,
    content_type,
    allowed_content_types,
    config_is_active,
    expected_count,
):
    """The summarizer should process content files that are processable"""
    summarizer = ContentSummarizer()
    ContentFile.objects.all().delete()
    summarizer_config = ContentSummarizerConfigurationFactory.create(
        allowed_extensions=allowed_extensions,
        allowed_content_types=allowed_content_types,
        is_active=config_is_active,
        llm_model="test",
    )
    learning_resource_run = LearningResourceRunFactory.create(
        learning_resource__platform=summarizer_config.platform
    )
    content_file = ContentFileFactory.create(
        content=content,
        file_extension=content_extension,
        content_type=content_type,
        run=learning_resource_run,
    )
    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(overwrite=False)
    if expected_count > 0:
        assert unprocessed_file_ids == [content_file.id]
    assert len(unprocessed_file_ids) == expected_count


@pytest.mark.parametrize("overwrite", [True, False])
def test_get_unprocessed_content_file_ids_with_overwrite(
    processable_content_files, overwrite
):
    """The summarizer should process content files that are processable"""
    summarizer = ContentSummarizer()
    for content_file in processable_content_files:
        content_file.summary = "Test summary"
        content_file.flashcards = [{"question": "question", "answer": "answer"}]
        content_file.save()

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(
        overwrite=overwrite
    )

    if overwrite:
        assert len(unprocessed_file_ids) == len(processable_content_files)
    else:
        assert len(unprocessed_file_ids) == 0


def test_get_unprocessed_content_file_ids_with_content_learning_res_ids(
    processable_content_files,
):
    """The summarizer should process content files that are processable"""
    summarizer = ContentSummarizer()

    def id_processable_content_files():
        return sorted([content_file.id for content_file in processable_content_files])

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(
        overwrite=False, content_file_ids=[], learning_resource_ids=[]
    )
    assert sorted(unprocessed_file_ids) == id_processable_content_files()

    learning_resource = LearningResourceFactory.create(
        platform=processable_content_files[0].run.learning_resource.platform
    )
    for content_file in processable_content_files:
        content_file.run.learning_resource = learning_resource
        content_file.run.save()

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(
        overwrite=False,
        content_file_ids=[],
        learning_resource_ids=[learning_resource.id],
    )
    assert sorted(unprocessed_file_ids) == id_processable_content_files()

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(
        overwrite=False,
        content_file_ids=[
            content_file.id for content_file in processable_content_files
        ],
        learning_resource_ids=[learning_resource.id],
    )
    assert sorted(unprocessed_file_ids) == id_processable_content_files()

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(
        overwrite=False,
        content_file_ids=[processable_content_files[0].id],
        learning_resource_ids=[learning_resource.id],
    )
    assert sorted(unprocessed_file_ids) == [processable_content_files[0].id]


@pytest.mark.parametrize(
    (
        "has_config",
        "config_platform_code",
        "config_active",
        "content_file_platform_code",
        "expect_results",
    ),
    [
        (True, PlatformType.xpro, False, PlatformType.edx, False),
        (True, PlatformType.edx, False, PlatformType.edx, False),
        (False, PlatformType.edx, False, PlatformType.edx, False),
        (True, PlatformType.edx, True, PlatformType.edx, True),
    ],
)
def test_get_unprocessed_content_files_with_platform_and_config(
    has_config,
    config_platform_code,
    config_active,
    content_file_platform_code,
    expect_results,
):
    """Test the platform validity while running get_unprocessed_content_file_ids"""
    summarizer = ContentSummarizer()
    allowed_types = [CONTENT_TYPE_FILE]
    allowed_extensions = [".srt"]

    if has_config:
        ContentSummarizerConfigurationFactory.create(
            allowed_extensions=allowed_extensions,
            allowed_content_types=allowed_types,
            is_active=config_active,
            llm_model="test",
            platform__code=config_platform_code.name,
        )
    learning_resource_run = LearningResourceRunFactory.create(
        learning_resource__platform__code=content_file_platform_code.name
    )
    ContentFileFactory.create(
        content="Test content",
        file_extension=allowed_extensions[0],
        content_type=allowed_types[0],
        run=learning_resource_run,
    )

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(overwrite=False)

    assert (
        len(unprocessed_file_ids) > 0
        if expect_results
        else len(unprocessed_file_ids) == 0
    )


def test_get_unprocessed_content_file_ids_with_multiple_configs():
    """Test that get_unprocessed_content_file_ids returns IDs from multiple active configurations"""
    from learning_resources.models import ContentSummarizerConfiguration

    ContentFile.objects.all().delete()
    ContentSummarizerConfiguration.objects.all().delete()

    summarizer = ContentSummarizer()
    allowed_types = [CONTENT_TYPE_FILE]
    allowed_extensions = [".srt"]

    config1 = ContentSummarizerConfigurationFactory.create(
        allowed_extensions=allowed_extensions,
        allowed_content_types=allowed_types,
        is_active=True,
        llm_model="test",
        platform__code=PlatformType.edx.name,
    )
    config2 = ContentSummarizerConfigurationFactory.create(
        allowed_extensions=allowed_extensions,
        allowed_content_types=allowed_types,
        is_active=True,
        llm_model="test",
        platform__code=PlatformType.xpro.name,
    )

    run1 = LearningResourceRunFactory.create(
        learning_resource__platform=config1.platform
    )
    file1 = ContentFileFactory.create(
        content="Test content 1",
        file_extension=allowed_extensions[0],
        content_type=allowed_types[0],
        run=run1,
    )

    run2 = LearningResourceRunFactory.create(
        learning_resource__platform=config2.platform
    )
    file2 = ContentFileFactory.create(
        content="Test content 2",
        file_extension=allowed_extensions[0],
        content_type=allowed_types[0],
        run=run2,
    )

    unprocessed_file_ids = summarizer.get_unprocessed_content_file_ids(overwrite=False)

    assert len(unprocessed_file_ids) == 2
    assert file1.id in unprocessed_file_ids
    assert file2.id in unprocessed_file_ids


def test_summarize_content_files_by_ids(
    processable_content_files, mock_summarize_single_content_file
):
    """The summarizer should process content files that are processable and return the status results"""
    summarizer = ContentSummarizer()
    results = summarizer.summarize_content_files_by_ids(
        overwrite=False,
        content_file_ids=[
            content_file.id for content_file in processable_content_files
        ],
    )
    assert mock_summarize_single_content_file.call_count == len(
        processable_content_files
    )
    assert isinstance(results, list)
    assert len(results) == len(processable_content_files)


def test_summarize_single_content_file(mocker, processable_content_files):
    """summarize_single_content_file should process the content file with the given id"""
    summarizer = ContentSummarizer()

    can_process_content_file_mock = mocker.patch.object(
        ContentSummarizer, "_can_process_content_file"
    )
    generate_summary_mock = mocker.patch.object(
        ContentSummarizer, "_generate_summary", return_value="This is a test summary"
    )
    generate_flashcards_mock = mocker.patch.object(
        ContentSummarizer,
        "_generate_flashcards",
        return_value=[{"question": "question", "answer": "answer"}],
    )

    summarizer.summarize_single_content_file(
        processable_content_files[0].id, overwrite=False
    )

    can_process_content_file_mock.assert_called_once()
    generate_summary_mock.assert_called_once()
    generate_flashcards_mock.assert_called_once()


@pytest.mark.parametrize(
    ("has_summary", "has_flashcards"),
    [(True, True), (False, True), (True, False), (False, False)],
)
def test_process_single_file_calls_llm_summary(
    mocker,
    settings,
    processable_content_files,
    has_summary,
    has_flashcards,
):
    """summarize_single_content_file should call the invoke function with the content"""
    settings.OPENAI_API_KEY = "test"
    summarizer = ContentSummarizer()
    # Mock the ChatLiteLLM class and its methods
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_instance = mock_chat_llm.return_value

    mock_summary_response = mocker.MagicMock()
    mock_summary_response.content = "mocked summary"
    # Mock the response for _generate_summary
    mock_instance.invoke.return_value = mock_summary_response

    # Mock the response for _generate_flashcards
    mock_instance.with_structured_output.return_value.invoke.return_value = {
        "flashcards": [
            {
                "question": "Generated Question",
                "answer": "Generated Answer",
            }
        ]
    }
    content_file = processable_content_files[0]
    if has_flashcards:
        content_file.flashcards = [{"Test": "Test"}]
    if has_summary:
        content_file.summary = "Test Summary"

    content_file.save()
    # Call the method under test
    summarizer.summarize_single_content_file(content_file.id, overwrite=False)

    # Assertions
    if has_summary and has_flashcards:
        assert mock_instance.with_structured_output.call_count == 0
        assert mock_instance.invoke.call_count == 0
    elif has_summary:
        assert mock_instance.with_structured_output.call_count == 1
    elif has_flashcards:
        assert mock_instance.invoke.call_count == 1


@pytest.mark.parametrize(
    ("process_type", "expected_exception"),
    [("summary", SummaryGenerationError), ("flashcards", FlashcardsGenerationError)],
)
def test_generate_summary_flashcards_exception(
    mocker, processable_content_files, settings, process_type, expected_exception
):
    """Test the exception handling in the generate_summary and generate_flashcards methods"""
    settings.OPENAI_API_KEY = "test"
    summarizer = ContentSummarizer()
    content_file = processable_content_files[0]
    content_file.save()

    # Mock the ChatLiteLLM class and its methods
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_instance = mock_chat_llm.return_value

    # Mock the response for _generate_summary to raise an exception
    mock_instance.invoke.side_effect = Exception("Test exception")
    # Mock the response for _generate_flashcards to raise an exception
    mock_instance.with_structured_output.return_value.invoke.side_effect = Exception(
        "INVALID_FORMAT"
    )

    if process_type == "summary":
        with pytest.raises(expected_exception):
            summarizer._generate_summary(  # noqa: SLF001
                llm_model="llm_model", content=content_file.content
            )
    else:
        with pytest.raises(expected_exception):
            summarizer._generate_flashcards(  # noqa: SLF001
                llm_model="llm_model", content=content_file.content
            )


def test_generate_flashcards_uses_transcript_language_instruction(mocker, settings):
    """Flashcard prompt should explicitly instruct same-language output."""
    settings.OPENAI_API_KEY = "test"
    summarizer = ContentSummarizer()

    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=10000
    )
    mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )

    structured_invoke = mock_chat_llm.return_value.with_structured_output.return_value
    structured_invoke.invoke.return_value = {
        "flashcards": [{"question": "Q", "answer": "A"}]
    }

    non_english_content = "Hola mundo. Este video explica energia y trabajo."
    summarizer._generate_flashcards(  # noqa: SLF001
        content=non_english_content, llm_model="test-model"
    )

    prompt_sent = structured_invoke.invoke.call_args.args[0]
    assert "Use the same language as the transcript" in prompt_sent
    assert non_english_content in prompt_sent


def test_generate_summary_language_and_token_limits(mocker, settings):
    """
    The summary prompt asks for the transcript's language, the output cap leaves
    room for reasoning, and the input budget doesn't shrink with the cap.
    """
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_chat_llm.return_value.invoke.return_value.content = "summary"
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=16384
    )
    mock_truncate = mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )

    ContentSummarizer()._generate_summary(  # noqa: SLF001
        content="Hola mundo.", llm_model="test-model"
    )

    prompt_sent, input_budget, _ = mock_truncate.call_args.args
    assert "in the language the transcript is written in" in prompt_sent
    assert prompt_sent.endswith("Transcript:Hola mundo.")
    assert input_budget == 16384 - 1000
    assert mock_chat_llm.call_args.kwargs["max_tokens"] == 4000


def test_generate_flashcards_token_limits(mocker, settings):
    """The flashcard output cap is raised without shrinking the input budget"""
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    structured = mock_chat_llm.return_value.with_structured_output.return_value
    structured.invoke.return_value = {"flashcards": [{"question": "Q", "answer": "A"}]}
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=16384
    )
    mock_truncate = mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )

    ContentSummarizer()._generate_flashcards(  # noqa: SLF001
        content="content", llm_model="test-model"
    )

    assert mock_truncate.call_args.args[1] == 16384 - 2048
    assert mock_chat_llm.call_args.kwargs["max_tokens"] == 8192


def test_output_caps_clamped_to_model_limit(mocker, settings):
    """A model with a smaller output limit than a cap is asked for its limit"""
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_chat_llm.return_value.invoke.return_value.content = "summary"
    structured = mock_chat_llm.return_value.with_structured_output.return_value
    structured.invoke.return_value = {"flashcards": [{"question": "Q", "answer": "A"}]}
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=3000
    )
    mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )
    summarizer = ContentSummarizer()

    summarizer._generate_summary(content="content", llm_model="small")  # noqa: SLF001
    assert mock_chat_llm.call_args.kwargs["max_tokens"] == 3000
    summarizer._generate_flashcards(content="content", llm_model="small")  # noqa: SLF001
    assert mock_chat_llm.call_args.kwargs["max_tokens"] == 3000


@pytest.mark.parametrize("content", ["", "  \n ", "\x00\x00"])
def test_generate_summary_empty_response_raises(mocker, settings, content):
    """A blank summary, e.g. a reasoning model that spent its cap, is an error"""
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_chat_llm.return_value.invoke.return_value.content = content
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=16384
    )
    mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )

    with pytest.raises(SummaryGenerationError):
        ContentSummarizer()._generate_summary(  # noqa: SLF001
            content="content", llm_model="test-model"
        )


@pytest.mark.parametrize("response", [None, {}, {"flashcards": []}])
def test_generate_flashcards_empty_response_raises(mocker, settings, response):
    """A response with no flashcards is an error, not an empty list to save"""
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    structured = mock_chat_llm.return_value.with_structured_output.return_value
    structured.invoke.return_value = response
    mocker.patch(
        "learning_resources.content_summarizer.get_max_tokens", return_value=16384
    )
    mocker.patch(
        "learning_resources.content_summarizer.truncate_to_tokens",
        side_effect=lambda text, *_args, **_kwargs: text,
    )

    with pytest.raises(FlashcardsGenerationError):
        ContentSummarizer()._generate_flashcards(  # noqa: SLF001
            content="content", llm_model="test-model"
        )


def test_overwrite_with_empty_output_keeps_existing(
    mocker, settings, processable_content_files
):
    """An overwrite run whose model returns nothing keeps the saved summary and cards"""
    settings.OPENAI_API_KEY = "test"
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_chat_llm.return_value.invoke.return_value.content = "new summary"
    structured = mock_chat_llm.return_value.with_structured_output.return_value
    structured.invoke.return_value = {"flashcards": []}
    content_file = processable_content_files[0]
    content_file.summary = "old summary"
    content_file.flashcards = [{"question": "old Q", "answer": "old A"}]
    content_file.save()

    status = ContentSummarizer().summarize_single_content_file(
        content_file.id, overwrite=True
    )

    content_file.refresh_from_db()
    assert "failed" in status.lower()
    assert content_file.summary == "old summary"
    assert content_file.flashcards == [{"question": "old Q", "answer": "old A"}]


def test_summarize_single_content_file_with_exception(
    mocker, processable_content_files, settings
):
    """Test the exception handling in the summarize_single_content_file method"""
    settings.OPENAI_API_KEY = "test"
    summarizer = ContentSummarizer()
    content_file = processable_content_files[0]

    # Mock the ChatLiteLLM class and its methods
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_instance = mock_chat_llm.return_value

    # Mock the response for _generate_summary to raise an exception
    mock_instance.invoke.side_effect = Exception("Test exception")
    # Mock the response for _generate_flashcards to raise an exception
    mock_instance.with_structured_output.return_value.invoke.side_effect = Exception(
        "INVALID_FORMAT"
    )

    error = summarizer.summarize_single_content_file(content_file.id, overwrite=False)
    assert (
        error
        == f"Summary generation failed for CONTENT_FILE_ID: {content_file.id}\nError: Test exception\n\n"
    )
    content_file.summary = "Test summary"
    content_file.save()
    content_file.refresh_from_db()
    error = summarizer.summarize_single_content_file(content_file.id, overwrite=False)
    assert (
        error
        == f"Flashcards generation failed for CONTENT_FILE_ID: {content_file.id}\nError: INVALID_FORMAT\n\n"
    )


@pytest.mark.parametrize(
    ("allowed_types", "allowed_exts", "file_type", "file_ext", "expected"),
    [
        ([CONTENT_TYPE_PAGE], [".pdf"], CONTENT_TYPE_PAGE, ".pdf", True),
        (
            [CONTENT_TYPE_PAGE],
            [".pdf"],
            CONTENT_TYPE_FILE,
            ".pdf",
            False,
        ),  # Mismatched type
        (
            [CONTENT_TYPE_PAGE],
            [".pdf"],
            CONTENT_TYPE_PAGE,
            ".txt",
            False,
        ),  # Mismatched extension
        (
            [CONTENT_TYPE_PAGE, CONTENT_TYPE_FILE],
            [".pdf", ".txt"],
            CONTENT_TYPE_FILE,
            ".txt",
            True,
        ),
    ],
)
def test_can_process_content_file(
    allowed_types, allowed_exts, file_type, file_ext, expected
):
    """Test that _can_process_content_file requires BOTH valid type AND extension"""
    summarizer = ContentSummarizer()
    config = ContentSummarizerConfigurationFactory.create(
        allowed_content_types=allowed_types,
        allowed_extensions=allowed_exts,
        is_active=True,
    )
    # Ensure the run uses the same platform as the config
    run = LearningResourceRunFactory.create(learning_resource__platform=config.platform)
    content_file = ContentFileFactory.create(
        run=run,
        content_type=file_type,
        file_extension=file_ext,
        content="some content",
    )

    assert summarizer._can_process_content_file(content_file) is expected  # noqa: SLF001


def test_summarize_single_content_file_sanitizes_llm_output(
    mocker, settings, processable_content_files
):
    """NULs and lone surrogates in LLM output are stripped before saving"""
    settings.OPENAI_API_KEY = "test"
    summarizer = ContentSummarizer()
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_instance = mock_chat_llm.return_value

    mock_summary_response = mocker.MagicMock()
    mock_summary_response.content = "summary with nul\x00 and surrogate\ud800"
    mock_instance.invoke.return_value = mock_summary_response
    mock_instance.with_structured_output.return_value.invoke.return_value = {
        "flashcards": [
            {"question": "Q\x00uestion", "answer": "An\ud800swer"},
        ]
    }

    content_file = processable_content_files[0]
    result = summarizer.summarize_single_content_file(content_file.id, overwrite=False)

    assert result == f"Summarization succeeded for CONTENT_FILE_ID: {content_file.id}"
    content_file.refresh_from_db()
    assert content_file.summary == "summary with nul and surrogate?"
    assert content_file.flashcards == [{"question": "Question", "answer": "An?swer"}]


def test_get_llm_azure_model_does_not_need_openai_key(settings, mocker):
    """An azure/ model is routed to Azure OpenAI without an OpenAI key"""
    settings.OPENAI_API_KEY = None
    settings.AZURE_OPENAI_ENDPOINT = "https://ol-openai-test.openai.azure.com/"
    settings.AZURE_OPENAI_API_VERSION = "2024-10-21"
    token_provider = mocker.Mock()
    mocker.patch(
        "main.azure_openai.azure_ad_token_provider", return_value=token_provider
    )

    llm = ContentSummarizer()._get_llm(model="azure/gpt-4o", max_tokens=500)  # noqa: SLF001

    assert llm.model == "azure/gpt-4o"
    assert llm.max_tokens == 500
    assert llm.custom_llm_provider == "azure"
    assert llm.api_base is None
    assert llm.model_kwargs == {
        "base_url": "https://ol-openai-test.openai.azure.com/",
        "api_version": "2024-10-21",
        "azure_ad_token_provider": token_provider,
    }


def test_get_llm_azure_model_requires_endpoint(settings):
    """An azure/ model without AZURE_OPENAI_ENDPOINT fails loudly"""
    settings.OPENAI_API_KEY = "test"
    settings.AZURE_OPENAI_ENDPOINT = ""
    with pytest.raises(ImproperlyConfigured, match="AZURE_OPENAI_ENDPOINT"):
        ContentSummarizer()._get_llm(model="azure/gpt-4o")  # noqa: SLF001


def test_get_llm_openai_model_unchanged(settings):
    """Models without the azure/ prefix still use the OpenAI key and LiteLLM base"""
    settings.OPENAI_API_KEY = "test"
    settings.LITELLM_CUSTOM_PROVIDER = "openai"
    settings.AZURE_OPENAI_ENDPOINT = "https://ol-openai-test.openai.azure.com/"

    llm = ContentSummarizer()._get_llm(model="gpt-4o")  # noqa: SLF001

    assert llm.custom_llm_provider == "openai"
    assert llm.api_base == "https://test/api/"
    assert llm.model_kwargs == {}


def test_get_llm_openai_model_requires_openai_key(settings):
    """Models without the azure/ prefix still require OPENAI_API_KEY"""
    settings.OPENAI_API_KEY = None
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        ContentSummarizer()._get_llm(model="gpt-4o")  # noqa: SLF001
