"""
Test learning_resources utils
"""

import json
import random
from pathlib import Path

import markdown
import pytest
import yaml
from faker import Faker

from data_fixtures import utils as data_utils
from learning_resources import utils
from learning_resources.constants import (
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_PDF,
    CONTENT_TYPE_VIDEO,
    LearningResourceRelationTypes,
    LearningResourceType,
)
from learning_resources.etl.constants import MARKETING_PAGE_FILE_TYPE
from learning_resources.etl.utils import get_content_type
from learning_resources.factories import (
    ContentFileFactory,
    CourseFactory,
    LearningPathFactory,
    LearningResourceFactory,
    LearningResourceOfferorFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
    ProgramFactory,
    UserListFactory,
)
from learning_resources.models import (
    LearningResource,
    LearningResourceOfferor,
    LearningResourcePlatform,
    LearningResourceRelationship,
    LearningResourceTopic,
    LearningResourceTopicMapping,
)
from learning_resources.utils import (
    add_parent_topics_to_learning_resource,
    build_program_children_content,
    build_program_children_content_bulk,
    filter_valid_edx_module_ids,
    is_loggable_missing_content_id,
    is_valid_edx_module_id,
    log_missing_content_file,
    strip_markdown_images,
    transfer_list_resources,
    truncate_to_tokens,
)

pytestmark = pytest.mark.django_db


expected_markdown_response = """
**Feature Image Src**
  /media/original_images/18031_about_image_MITxO.png?v=41481accea58165c33bab53898e5eccf6f96bc39

**Page Url**
  /courses/course-v1:MITxT+18.03.1x/

**Description**
  Scientists and engineers understand the world through differential equations. You can too.

**Live**
  True

**Length**
  14 weeks

**Effort**
  7 hrs/wk

**Financial Assistance Form Url**


**Current Price**
  100

**Instructors**
| description | name |
| --- | --- |
|  | David Jerison |
|  | Gigliola Staffilani |
|  | Jennifer French |
"""


@pytest.fixture
def courses_data():
    """Mock course data"""
    with open("./test_json/mitxonline_courses.json") as f:  # noqa: PTH123
        return json.loads(f.read())


@pytest.fixture
def mock_plugin_manager(mocker):
    """Fixture for mocking the plugin manager"""
    return mocker.patch("learning_resources.utils.get_plugin_manager").return_value


@pytest.fixture
def fixture_resource(mocker):
    """Fixture for returning a learning resource of resource_type course"""
    return CourseFactory.create().learning_resource


@pytest.fixture
def fixture_resource_run(mocker):
    """Fixture for returning a learning resource run"""
    return LearningResourceRunFactory.create()


@pytest.fixture(name="test_instructors_data")
def fixture_test_instructors_data():
    """
    Test instructors data
    """
    with open("./test_json/test_instructors_data.json") as test_data:  # noqa: PTH123
        return json.load(test_data)["instructors"]


def _add_course_marketing_page(course_lr, content):
    """Attach a published marketing-page content file to a course."""
    from learning_resources.models import ContentFile

    return ContentFile.objects.create(
        learning_resource=course_lr,
        file_type=MARKETING_PAGE_FILE_TYPE,
        file_extension=".md",
        key=f"mktg-{course_lr.id}",
        content=content,
        published=True,
    )


@pytest.fixture
def program_with_visibility_children():
    """Program with published, unpublished, and test_mode child courses."""
    from learning_resources.models import LearningResourceRelationship

    published = CourseFactory.create(
        learning_resource__title="Published Course"
    ).learning_resource
    unpublished = CourseFactory.create(
        is_unpublished=True,
        learning_resource__title="Unpublished Course",
    ).learning_resource
    test_mode = CourseFactory.create(
        learning_resource__title="Test Mode Course",
        learning_resource__published=False,
        learning_resource__test_mode=True,
    ).learning_resource
    for child in (published, unpublished, test_mode):
        _add_course_marketing_page(child, f"Marketing copy for {child.title}.")
    program_lr = ProgramFactory.create(courses=[published]).learning_resource
    # Manually add unpublished/test_mode children since ProgramFactory
    # only creates PROGRAM_COURSES relationships for visible courses
    for child in (unpublished, test_mode):
        LearningResourceRelationship.objects.create(
            parent=program_lr, child=child, relation_type="PROGRAM_COURSES"
        )

    return program_lr


def test_safe_load_bad_json(mocker):
    """Test that safe_load_json returns an empty dict for invalid JSON"""
    mock_logger = mocker.patch("learning_resources.utils.log.exception")
    assert utils.safe_load_json("badjson", "key") == {}
    mock_logger.assert_called_with("%s has a corrupted JSON", "key")


def test_parse_instructors(test_instructors_data):
    """
    Verify that instructors assignment is working as expected
    """
    for instructor in test_instructors_data:
        parsed_instructors = utils.parse_instructors([instructor["data"]])
        parsed_instructor = parsed_instructors[0]
        assert parsed_instructor.get("first_name") == instructor["result"]["first_name"]
        assert parsed_instructor.get("last_name") == instructor["result"]["last_name"]
        assert parsed_instructor.get("full_name") == instructor["result"]["full_name"]


def test_get_ocw_topics():
    """get_ocw_topics should return the expected list of topics"""
    collection = [
        {
            "ocw_feature": "Engineering",
            "ocw_subfeature": "Mechanical Engineering",
            "ocw_speciality": "Dynamics and Control",
        },
        {
            "ocw_feature": "Engineering",
            "ocw_subfeature": "Electrical Engineering",
            "ocw_speciality": "Signal Processing",
        },
    ]

    assert sorted(utils.get_ocw_topics(collection)) == [
        "Dynamics and Control",
        "Electrical Engineering",
        "Engineering",
        "Mechanical Engineering",
        "Signal Processing",
    ]


@pytest.mark.parametrize(
    ("file_type", "output"),
    [
        ("video/mp4", CONTENT_TYPE_VIDEO),
        ("application/pdf", CONTENT_TYPE_PDF),
        ("application/zip", CONTENT_TYPE_FILE),
        (None, CONTENT_TYPE_FILE),
    ],
)
def test_get_content_type(file_type, output):
    """
    get_content_type should return expected value
    """
    assert get_content_type(file_type) == output


@pytest.mark.django_db
def test_platform_data():
    """
    Test that the platform data is upserted correctly
    """
    LearningResourcePlatform.objects.create(code="bad", name="bad platform")
    assert LearningResourcePlatform.objects.filter(code="bad").count() == 1
    with Path.open(
        Path(data_utils.__file__).parent / "fixtures" / "platforms.json"
    ) as inf:
        expected_count = len(json.load(inf))
    codes = data_utils.upsert_platform_data()
    assert LearningResourcePlatform.objects.count() == expected_count == len(codes)
    assert LearningResourcePlatform.objects.filter(code="bad").count() == 0


def test_resource_upserted_actions(mock_plugin_manager, fixture_resource):
    """
    resource_upserted_actions function should trigger plugin hook's resource_upserted function
    """
    utils.resource_upserted_actions(
        fixture_resource, percolate=False, generate_embeddings=True
    )
    mock_plugin_manager.hook.resource_upserted.assert_called_once_with(
        resource=fixture_resource, percolate=False, generate_embeddings=True
    )


def test_similar_topics_action(mock_plugin_manager, fixture_resource) -> dict:
    """
    similar_topics_action should trigger plugin hook's resource_similar_topics function
    """
    mock_topics = [{"name": "Biology"}, {"name": "Chemistry"}]
    mock_plugin_manager.hook.resource_similar_topics.return_value = [mock_topics]
    assert utils.similar_topics_action(fixture_resource) == mock_topics
    mock_plugin_manager.hook.resource_similar_topics.assert_called_once_with(
        resource=fixture_resource
    )


def test_resource_unpublished_actions(mock_plugin_manager, fixture_resource):
    """
    resource_unpublished_actions function should unpublish direct content files
    and trigger plugin hook's resource_unpublished function
    """
    marketing_page = ContentFileFactory.create(
        learning_resource=fixture_resource, published=True
    )
    utils.resource_unpublished_actions(fixture_resource)
    marketing_page.refresh_from_db()
    assert marketing_page.published is False
    mock_plugin_manager.hook.resource_unpublished.assert_called_once_with(
        resource=fixture_resource
    )


def test_bulk_resources_unpublished_actions(mock_plugin_manager, fixture_resource):
    """
    bulk_resources_unpublished_actions function should unpublish direct content
    files and trigger plugin hook's bulk_resources_unpublished function
    """
    marketing_page = ContentFileFactory.create(
        learning_resource=fixture_resource, published=True
    )
    utils.bulk_resources_unpublished_actions(
        [fixture_resource.id], fixture_resource.resource_type
    )
    marketing_page.refresh_from_db()
    assert marketing_page.published is False
    mock_plugin_manager.hook.bulk_resources_unpublished.assert_called_once_with(
        resource_ids=[fixture_resource.id],
        resource_type=fixture_resource.resource_type,
    )


def test_resource_unpublished_actions_keeps_test_mode_direct_files(
    mock_plugin_manager,
):
    """A test_mode resource's direct content files stay published when it is unpublished"""
    resource = LearningResourceFactory.create(published=False, test_mode=True)
    marketing_page = ContentFileFactory.create(
        learning_resource=resource, published=True
    )

    utils.resource_unpublished_actions(resource)

    marketing_page.refresh_from_db()
    assert marketing_page.published is True
    mock_plugin_manager.hook.resource_unpublished.assert_called_once_with(
        resource=resource
    )


def test_bulk_resources_unpublished_actions_keeps_test_mode_direct_files(
    mock_plugin_manager,
):
    """Only the non-test_mode resources' direct content files are unpublished in bulk"""
    resource = LearningResourceFactory.create(is_course=True, published=False)
    test_resource = LearningResourceFactory.create(
        is_course=True, published=False, test_mode=True
    )
    marketing_page = ContentFileFactory.create(
        learning_resource=resource, published=True
    )
    test_marketing_page = ContentFileFactory.create(
        learning_resource=test_resource, published=True
    )

    utils.bulk_resources_unpublished_actions(
        [resource.id, test_resource.id], resource.resource_type
    )

    marketing_page.refresh_from_db()
    test_marketing_page.refresh_from_db()
    assert marketing_page.published is False
    assert test_marketing_page.published is True


def test_resource_delete_actions(mock_plugin_manager, fixture_resource):
    """
    resource_delete_actions function should trigger plugin hook's resource_deleted function
    """
    utils.resource_delete_actions(fixture_resource)

    with pytest.raises(LearningResource.DoesNotExist):
        fixture_resource.refresh_from_db()

    mock_plugin_manager.hook.resource_before_delete.assert_called_once_with(
        resource=fixture_resource
    )


def test_resource_run_unpublished_actions(mock_plugin_manager, fixture_resource_run):
    """
    resource_run_unpublished_actions function should trigger plugin hook's resource_run_unpublished function
    """
    utils.resource_run_unpublished_actions(fixture_resource_run)
    mock_plugin_manager.hook.resource_run_unpublished.assert_called_once_with(
        run=fixture_resource_run
    )


def test_resource_run_delete_actions(mock_plugin_manager, fixture_resource_run):
    """
    resource_run_delete_actions function should trigger plugin hook's resource_run_deleted function
    """
    utils.resource_run_delete_actions(fixture_resource_run)
    mock_plugin_manager.hook.resource_run_delete.assert_called_once_with(
        run=fixture_resource_run
    )


def test_upsert_topic_data_file(mocker):
    """
    upsert_topic_data should properly process the topics yaml file, and trigger
    the topic_upserted_actions hook when it does. The upserted topics should
    have mappings where applicable and also icon names (again, if applicable).
    """

    test_file_location = "test_json/test_topics.yaml"
    mock_pluggy = mocker.patch("learning_resources.utils.topic_upserted_actions")
    # does the data_fixtures app run in test mode? not sure so clearing out topics
    LearningResourceTopic.objects.all().delete()

    # Create an OCW Offeror for mappings. The test file contains some mappings
    # for OCW, and _one_ invalid one.
    LearningResourceOfferorFactory.create(is_ocw=True)

    with Path.open(Path(test_file_location)) as topic_file:
        topic_file_yaml = topic_file.read()

    topics = yaml.safe_load(topic_file_yaml)

    def _get_topic_count(topics):
        """Walk the test OCW config file."""

        if not topics:
            return (0, 0)

        item_count = len(topics)
        mapping_count = 0

        for topic in topics:
            if topic["mappings"]:
                for offeror in topic["mappings"]:
                    for _ in topic["mappings"][offeror]:
                        mapping_count += 1

            if "children" in topic:
                (children_count, children_mapping_count) = _get_topic_count(
                    topic["children"]
                )
                item_count += children_count
                mapping_count += children_mapping_count

        return (item_count, mapping_count)

    (item_count, mapping_count) = _get_topic_count(topics["topics"])

    assert LearningResourceTopic.objects.count() == 0
    assert LearningResourceTopicMapping.objects.count() == 0

    data_utils.upsert_topic_data_file(test_file_location)

    assert mock_pluggy.called
    assert LearningResourceTopic.objects.count() == item_count
    # The test file has one invalid code mapping in it - mappings have to relate
    # to a LearningResourceOfferor so we should get one less persisted mapping
    # than is in the file.
    assert LearningResourceTopicMapping.objects.count() == (mapping_count - 1)


def test_modify_topic_data_string(mocker):
    """
    Test that upserting topic data from a string also works.

    This does two things, really:
    - It tests that the upserter parses a yaml string successfully
    - It tests that modifying a topic using upserted data works
    """

    test_file_location = "test_json/test_topics.yaml"
    test_update_file_location = "test_json/test_topic_update.almost-yaml"
    # does the data_fixtures app run in test mode? not sure so clearing out topics
    LearningResourceTopic.objects.all().delete()

    # Create offerors for mappings
    LearningResourceOfferorFactory.create(is_ocw=True)
    see_offeror = LearningResourceOfferorFactory.create(is_see=True)

    data_utils.upsert_topic_data_file(test_file_location)

    mock_pluggy = mocker.patch("learning_resources.utils.topic_upserted_actions")

    art_topic = LearningResourceTopic.objects.filter(
        name="Art, Design & Architecture"
    ).first()
    architecture_topic = LearningResourceTopic.objects.filter(
        name="Architecture"
    ).first()

    with Path.open(Path(test_update_file_location)) as topic_file:
        update_file_yaml = topic_file.read()

    update_yaml_string = update_file_yaml.replace(
        "%%ARCHITECTURE_ID%%", str(architecture_topic.topic_uuid)
    )

    data_utils.upsert_topic_data_string(update_yaml_string)

    assert mock_pluggy.called

    assert LearningResourceTopic.objects.filter(name="Sports & Practice").count() == 1

    architecture_topic.refresh_from_db()
    art_topic.refresh_from_db()

    assert architecture_topic.icon == "RiArtboardFill"
    assert art_topic.icon == "RiArtboardLine"

    assert (
        LearningResourceTopicMapping.objects.filter(
            topic=architecture_topic, offeror=see_offeror
        ).count()
        == 1
    )


def test_modify_topic_with_parent(mocker):
    """Test that the parent option is processed correctly when upserting topics"""

    mock_pluggy = mocker.patch("learning_resources.utils.topic_upserted_actions")

    base_topic_file = """
---
topics:
    - icon: RiRobot2Line
      id: c06109bf-cff8-4873-b04b-f5e66e3e1764
      mappings:
        mitx:
          - Electronics
        ocw:
          - Technology
      name: Data Science, Analytics & Computer Technology
      children:
      - children: []
        icon: RiRobot2Line
        id: 4cd6156e-51a0-4da4-add4-6f81e106cd43
        mappings:
          ocw:
            - Programming Languages
            - Software Design and Engineering
          mitx:
            - Computer Science
        name: Programming & Coding
"""

    new_topic_file = """
---
topics:
    - children: []
      icon: RiRobot2Line
      id: d335c250-1292-4391-a7cb-3181f803e0f3
      mappings: []
      name: Debugging
      parent: 4cd6156e-51a0-4da4-add4-6f81e106cd43
"""

    new_topic_nested_parent_file = """
topics:
    - icon: RiRobot2Line
      id: c06109bf-cff8-4873-b04b-f5e66e3e1764
      mappings:
        mitx:
          - Electronics
        ocw:
          - Technology
      name: Data Science, Analytics & Computer Technology
      children:
      - children: []
        icon: RiRobot2Line
        id: ea647bfc-cc83-42c7-b685-b5c2088b30af
        mappings: []
        name: Google Analytics
"""

    data_utils.upsert_topic_data_string(base_topic_file)

    assert mock_pluggy.called

    main_topic = LearningResourceTopic.objects.filter(
        topic_uuid="c06109bf-cff8-4873-b04b-f5e66e3e1764"
    )

    assert main_topic.exists()
    main_topic = main_topic.get()

    sub_topic = LearningResourceTopic.objects.filter(parent=main_topic)

    assert sub_topic.exists()
    sub_topic = sub_topic.get()

    data_utils.upsert_topic_data_string(new_topic_file)

    new_topic = LearningResourceTopic.objects.filter(
        topic_uuid="d335c250-1292-4391-a7cb-3181f803e0f3"
    )

    assert new_topic.exists()
    assert new_topic.get().parent == sub_topic

    data_utils.upsert_topic_data_string(new_topic_nested_parent_file)

    main_topic.refresh_from_db()

    sub_topic = LearningResourceTopic.objects.filter(parent=main_topic)
    assert sub_topic.count() == 2

    for topic in sub_topic.all():
        assert str(topic.topic_uuid) in [
            "ea647bfc-cc83-42c7-b685-b5c2088b30af",
            "4cd6156e-51a0-4da4-add4-6f81e106cd43",
        ]


def test_add_parent_topics_to_learning_resource(fixture_resource):
    """Ensure the parent topics get added to the resource."""

    main_topic = LearningResourceTopicFactory.create()
    sub_topic = LearningResourceTopicFactory.create(parent=main_topic)

    fixture_resource.topics.add(sub_topic)
    fixture_resource.save()

    add_parent_topics_to_learning_resource(fixture_resource)

    fixture_resource.refresh_from_db()

    assert fixture_resource.topics.filter(pk=main_topic.id).exists()


def test_upsert_offered_by(mocker):
    """Test that upsert_offered_by_data creates expected offerors and triggers pluggy"""
    mock_upsert = mocker.patch("data_fixtures.utils.offeror_upserted_actions")
    with Path.open(
        Path(data_utils.__file__).parent / "fixtures" / "offered_by.json"
    ) as inf:
        offered_by_json = json.load(inf)
    data_utils.upsert_offered_by_data()
    assert LearningResourceOfferor.objects.count() == len(offered_by_json)
    for offered_by_data in offered_by_json:
        offeror = LearningResourceOfferor.objects.get(
            code=offered_by_data["fields"]["code"]
        )
        assert offeror.name == offered_by_data["fields"]["name"]
        mock_upsert.assert_any_call(offeror, overwrite=True)


@pytest.mark.parametrize(
    ("matching_field", "from_source", "to_source", "matches", "delete_old"),
    [
        ("url", "podcast", "podcast", True, False),
        ("url", "podcast", "podcast", True, True),
        ("url", "podcast", "xpro", False, False),
        ("readable_id", "podcast", "podcast", False, False),
    ],
)
def test_transfer_list_resources(
    matching_field, from_source, to_source, matches, delete_old
):
    """Test that the transfer_list_resources function works as expected."""
    original_podcasts = LearningResourceFactory.create_batch(
        5, is_podcast=True, etl_source=from_source, published=False
    )
    podcast_path = LearningPathFactory.create().learning_resource
    podcast_path.resources.set(
        original_podcasts,
        through_defaults={
            "relation_type": LearningResourceRelationTypes.LEARNING_PATH_ITEMS
        },
    )
    podcast_list = UserListFactory.create()
    podcast_list.resources.set(original_podcasts)

    new_podcasts = [
        LearningResourceFactory.create(
            is_podcast=True, url=old_podcast.url, etl_source=from_source
        )
        for old_podcast in original_podcasts
    ]

    results = transfer_list_resources(
        "podcast",
        "podcast",
        matching_field,
        from_source,
        to_source,
        delete_unpublished=delete_old,
    )
    podcast_path.refresh_from_db()
    podcast_list.refresh_from_db()

    assert results == ((5, 5) if matches else (5, 0))
    list_podcasts = (
        new_podcasts if matches else (original_podcasts if not delete_old else [])
    )
    for podcast in list_podcasts:
        assert podcast in podcast_path.resources.all()
        assert podcast in podcast_list.resources.all()
    if delete_old:
        assert (
            LearningResource.objects.filter(
                id__in=[podcast.id for podcast in original_podcasts]
            ).count()
            == 0
        )


def test_json_to_markdown(courses_data):
    # test that the json_to_markdown function returns the expected markdown content
    rendered_markdown = utils.json_to_markdown(courses_data["results"][0]["page"])
    # strip double newlines for compact fixture
    content = rendered_markdown.replace("\n\n", "\n")
    assert markdown.markdown(expected_markdown_response) == markdown.markdown(content)


def test_truncate_to_tokens_util(mocker):
    class MockEncoding:
        def encode(self, text):
            return list(text)

        def decode(self, tokens):
            return "".join(tokens)

    mock_encoding = MockEncoding()
    mocker.patch("tiktoken.encoding_for_model", return_value=mock_encoding)

    model = "gpt-4o"
    content = Faker().text() * 100
    max_tokens = random.randint(1, 50)  # noqa: S311
    truncated = truncate_to_tokens(content, max_tokens, model)
    assert len(mock_encoding.encode(truncated)) <= max_tokens


def test_token_encoding_falls_back_for_unknown_models(mocker, settings):
    """A model tiktoken does not know falls back rather than raising"""
    settings.LITELLM_TOKEN_ENCODING_NAME = None
    get_encoding = mocker.patch("tiktoken.get_encoding")
    mocker.patch("tiktoken.encoding_for_model", side_effect=KeyError("unknown"))

    assert utils.token_encoding("some-frontier-model") == get_encoding.return_value
    get_encoding.assert_called_once_with(utils.FALLBACK_ENCODING_NAME)


@pytest.mark.parametrize("model", ["gpt-4o", "azure/gpt-4o"])
def test_token_encoding_ignores_azure_prefix(settings, model):
    """An azure/ model is tokenized like the OpenAI model it deploys"""
    settings.LITELLM_TOKEN_ENCODING_NAME = "cl100k_base"  # noqa: S105

    assert utils.token_encoding(model).name == "o200k_base"


def test_count_tokens(mocker):
    """count_tokens counts what truncate_to_tokens truncates to"""

    class MockEncoding:
        def encode(self, text):
            return list(text)

        def decode(self, tokens):
            return "".join(tokens)

    mocker.patch("tiktoken.encoding_for_model", return_value=MockEncoding())

    text = "Learning outcomes for this course " * 20
    max_tokens = 25
    truncated = truncate_to_tokens(text, max_tokens, "gpt-4o")

    assert utils.count_tokens(text, "gpt-4o") > max_tokens
    assert utils.count_tokens(truncated, "gpt-4o") == max_tokens


def test_build_program_children_content_no_children():
    """Programs with no children should return empty string"""
    program_lr = ProgramFactory.create(courses=[]).learning_resource
    assert build_program_children_content(program_lr) == ""


def test_build_program_children_content_non_program():
    """Non-program resources should return empty string"""
    course_lr = CourseFactory.create().learning_resource
    assert build_program_children_content(course_lr) == ""


def test_build_program_children_content_includes_child_course_marketing_pages():
    """A published child course's marketing-page content is included."""
    course_lr = CourseFactory.create(
        learning_resource__title="Test Course",
    ).learning_resource
    _add_course_marketing_page(course_lr, "Marketing copy for the test course.")
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    result = build_program_children_content(program_lr)
    assert "## Program Contents" in result
    assert "### Test Course" in result
    assert "Marketing copy for the test course." in result


def test_build_program_children_content_omits_courses_without_marketing_page():
    """Child courses lacking a marketing-page content file contribute nothing."""
    course_lr = CourseFactory.create(
        learning_resource__title="No Marketing Course",
    ).learning_resource
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    assert build_program_children_content(program_lr) == ""


def test_build_program_children_content_recurses_child_program_courses():
    """Courses reached through a child program are included; the child program
    itself is not emitted as a heading.
    """
    from learning_resources.models import LearningResourceRelationship

    grandchild_course_lr = CourseFactory.create(
        learning_resource__title="Grandchild Course"
    ).learning_resource
    _add_course_marketing_page(grandchild_course_lr, "Grandchild marketing copy.")
    child_program_lr = ProgramFactory.create(
        courses=[grandchild_course_lr], learning_resource__title="Child Program"
    ).learning_resource
    parent_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr,
        child=child_program_lr,
        relation_type="PROGRAM_PROGRAMS",
    )

    result = build_program_children_content(parent_lr)
    assert "### Grandchild Course" in result
    assert "Grandchild marketing copy." in result
    # Child programs are traversed only to reach courses, not emitted themselves.
    assert "Child Program" not in result


def test_build_program_children_content_excludes_unpublished_marketing_pages():
    """Unpublished marketing-page content files are excluded."""
    from learning_resources.models import ContentFile

    course_lr = CourseFactory.create(
        learning_resource__title="Course With Unpublished Page"
    ).learning_resource
    ContentFile.objects.create(
        learning_resource=course_lr,
        file_type=MARKETING_PAGE_FILE_TYPE,
        file_extension=".md",
        key=f"mktg-{course_lr.id}",
        content="Hidden marketing copy.",
        published=False,
    )
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    result = build_program_children_content(program_lr)
    assert "Hidden marketing copy." not in result
    assert result == ""


def test_build_program_children_content_caps_total_length():
    """Program children content is hard-capped in total size"""
    course_lr = CourseFactory.create().learning_resource
    _add_course_marketing_page(course_lr, "x" * 1_500_000)
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    result = build_program_children_content(program_lr)
    assert len(result) <= 1_000_000


def test_build_program_children_content_deterministic_order():
    """Child course sections appear in a stable order."""
    courses = [
        CourseFactory.create(learning_resource__title=f"Course {i}").learning_resource
        for i in range(3)
    ]
    for i, course in enumerate(courses):
        _add_course_marketing_page(course, f"body {i}")
    program_lr = ProgramFactory.create(courses=courses).learning_resource

    result = build_program_children_content(program_lr)
    ordered_by_id = sorted(courses, key=lambda c: c.id)
    positions = [result.index(f"### {c.title}") for c in ordered_by_id]
    assert positions == sorted(positions)


def test_build_program_children_content_ignores_non_program_relations():
    """Only PROGRAM_COURSES and PROGRAM_PROGRAMS relations are included"""
    from learning_resources.models import LearningResourceRelationship

    course_lr = CourseFactory.create(
        learning_resource__title="Real Course"
    ).learning_resource
    _add_course_marketing_page(course_lr, "Real course copy.")
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    # Add a non-program relation (e.g. LEARNING_PATH_ITEMS)
    unrelated_lr = CourseFactory.create(
        learning_resource__title="Unrelated Item"
    ).learning_resource
    _add_course_marketing_page(unrelated_lr, "Unrelated copy.")
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=unrelated_lr,
        relation_type="LEARNING_PATH_ITEMS",
    )

    result = build_program_children_content(program_lr)
    assert "Real course copy." in result
    assert "Unrelated copy." not in result


# --- build_program_children_content_bulk tests ---


def test_build_program_children_content_bulk_empty_list():
    """Empty input returns empty dict."""
    assert build_program_children_content_bulk([]) == {}


def test_build_program_children_content_bulk_non_programs_ignored():
    """Non-program resources are silently ignored."""
    course_lr = CourseFactory.create().learning_resource
    result = build_program_children_content_bulk([course_lr])
    assert result == {}


def test_build_program_children_content_bulk_program_no_children():
    """Programs with no children produce empty string content."""
    program_lr = ProgramFactory.create(courses=[]).learning_resource
    result = build_program_children_content_bulk([program_lr])
    assert result[program_lr.id] == ""


def test_build_program_children_content_bulk_single_program():
    """Bulk function produces same output as single-resource version."""
    course_lr = CourseFactory.create(
        learning_resource__title="Bulk Test Course",
    ).learning_resource
    _add_course_marketing_page(course_lr, "Bulk marketing copy.")
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    single_result = build_program_children_content(program_lr)
    bulk_result = build_program_children_content_bulk([program_lr])
    assert bulk_result[program_lr.id] == single_result


def test_build_program_children_content_bulk_multiple_programs():
    """Multiple programs are all included in the result dict."""
    course1 = CourseFactory.create(
        learning_resource__title="Course For Prog1"
    ).learning_resource
    course2 = CourseFactory.create(
        learning_resource__title="Course For Prog2"
    ).learning_resource
    _add_course_marketing_page(course1, "Prog1 course copy.")
    _add_course_marketing_page(course2, "Prog2 course copy.")
    prog1, prog2 = (
        ProgramFactory.create(courses=[course]).learning_resource
        for course in [course1, course2]
    )

    result = build_program_children_content_bulk([prog1, prog2])
    assert prog1.id in result
    assert prog2.id in result
    assert "Prog1 course copy." in result[prog1.id]
    assert "Prog2 course copy." in result[prog2.id]
    assert "Prog2 course copy." not in result[prog1.id]


def test_build_program_children_content_bulk_mixed_resources():
    """Mix of programs and non-programs; only programs appear in result."""
    course_child = CourseFactory.create(
        learning_resource__title="Child Course"
    ).learning_resource
    _add_course_marketing_page(course_child, "Child course copy.")
    program_lr = ProgramFactory.create(courses=[course_child]).learning_resource
    non_program = CourseFactory.create().learning_resource

    result = build_program_children_content_bulk([program_lr, non_program])
    assert program_lr.id in result
    assert non_program.id not in result


def test_build_program_children_content_bulk_with_grandchildren():
    """Bulk version includes grandchildren from child programs."""
    from learning_resources.models import LearningResourceRelationship

    grandchild = CourseFactory.create(
        learning_resource__title="Grandchild Course"
    ).learning_resource
    _add_course_marketing_page(grandchild, "Grandchild copy.")
    child_prog = ProgramFactory.create(
        courses=[grandchild], learning_resource__title="Sub Program"
    ).learning_resource
    parent_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr, child=child_prog, relation_type="PROGRAM_PROGRAMS"
    )

    result = build_program_children_content_bulk([parent_lr])
    assert "### Grandchild Course" in result[parent_lr.id]
    assert "Grandchild copy." in result[parent_lr.id]


def test_build_program_children_content_excludes_unpublished_children(
    program_with_visibility_children,
):
    """Unpublished, non-test_mode children are excluded from program content."""
    result = build_program_children_content(program_with_visibility_children)
    assert "Published Course" in result
    assert "Unpublished Course" not in result
    assert "Test Mode Course" in result


def test_build_program_children_content_excludes_unpublished_grandchildren():
    """Unpublished, non-test_mode grandchildren are excluded from program content."""
    from learning_resources.models import LearningResourceRelationship

    published_grandchild = CourseFactory.create(
        learning_resource__title="Published Grandchild"
    ).learning_resource
    unpublished_grandchild = CourseFactory.create(
        is_unpublished=True,
        learning_resource__title="Unpublished Grandchild",
    ).learning_resource
    _add_course_marketing_page(published_grandchild, "Published grandchild copy.")
    _add_course_marketing_page(unpublished_grandchild, "Unpublished grandchild copy.")
    child_prog = ProgramFactory.create(
        courses=[published_grandchild], learning_resource__title="Sub Program"
    ).learning_resource
    # Manually add the unpublished grandchild relationship
    LearningResourceRelationship.objects.create(
        parent=child_prog,
        child=unpublished_grandchild,
        relation_type="PROGRAM_COURSES",
    )
    parent_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr, child=child_prog, relation_type="PROGRAM_PROGRAMS"
    )

    result = build_program_children_content_bulk([parent_lr])
    assert "Published Grandchild" in result[parent_lr.id]
    assert "Unpublished Grandchild" not in result[parent_lr.id]


def test_build_program_children_content_bulk_excludes_unpublished_marketing_pages():
    """Only published marketing-page content files are included."""
    from learning_resources.models import ContentFile

    published_course = CourseFactory.create(
        learning_resource__title="Published Marketing Course"
    ).learning_resource
    _add_course_marketing_page(published_course, "Visible marketing copy.")

    unpublished_course = CourseFactory.create(
        learning_resource__title="Unpublished Marketing Course"
    ).learning_resource
    ContentFile.objects.create(
        learning_resource=unpublished_course,
        file_type=MARKETING_PAGE_FILE_TYPE,
        file_extension=".md",
        key=f"mktg-{unpublished_course.id}",
        content="Hidden marketing copy.",
        published=False,
    )

    program_lr = ProgramFactory.create(
        courses=[published_course, unpublished_course]
    ).learning_resource

    result = build_program_children_content_bulk([program_lr])
    assert "Visible marketing copy." in result[program_lr.id]
    assert "Hidden marketing copy." not in result[program_lr.id]


@pytest.mark.django_db
def test_reachable_published_course_ids_direct_and_subprogram():
    """Maps a program to its direct courses and courses via child programs."""
    direct_course = CourseFactory.create(
        learning_resource__title="Direct"
    ).learning_resource
    grandchild_course = CourseFactory.create(
        learning_resource__title="Grandchild"
    ).learning_resource
    child_program = ProgramFactory.create(
        courses=[grandchild_course], learning_resource__title="Child Program"
    ).learning_resource
    program = ProgramFactory.create(courses=[direct_course]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=program, child=child_program, relation_type="PROGRAM_PROGRAMS"
    )

    result = utils.reachable_published_course_ids([program.id])
    assert result[program.id] == {direct_course.id, grandchild_course.id}


@pytest.mark.django_db
def test_reachable_published_course_ids_empty_input():
    """Empty program id input maps to an empty result."""
    assert utils.reachable_published_course_ids([]) == {}


def _add_program_marketing_page(program_lr, content):
    """Attach a published marketing-page content file to a program."""
    from learning_resources.models import ContentFile

    return ContentFile.objects.create(
        learning_resource=program_lr,
        file_type=MARKETING_PAGE_FILE_TYPE,
        file_extension=".md",
        key=f"mktg-{program_lr.id}",
        content=content,
        published=True,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("child_has_page", "program_content", "expected_selected"),
    [
        # missing marker + an available child page → heal
        (True, "Program page with no children yet.", True),
        # no reachable child page → skip (termination guard)
        (False, "Program page with no children yet.", False),
        # marker already present → skip
        (True, "Program page.\n\n## Program Contents\n\n### Child", False),
    ],
)
def test_programs_needing_children_heal(
    child_has_page, program_content, expected_selected
):
    """Heal a program only when its page lacks the marker AND a child page exists."""
    course_lr = CourseFactory.create().learning_resource
    if child_has_page:
        _add_course_marketing_page(course_lr, "Child marketing copy.")
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource
    _add_program_marketing_page(program_lr, program_content)

    expected = {program_lr.id} if expected_selected else set()
    assert utils.programs_needing_children_heal([program_lr.id]) == expected


@pytest.mark.parametrize(
    ("input_md", "expected"),
    [
        ("![](https://example.com/img.png)", ""),
        (
            "![Course thumbnail](https://example.com/img.png)",
            "Course thumbnail",
        ),
        (
            "Before ![](https://example.com/a.png) after",
            "Before  after",
        ),
        (
            "![alt1](url1) text ![](url2) ![alt2](url3)",
            "alt1 text  alt2",
        ),
        ("No images here", "No images here"),
        ("[regular link](https://example.com)", "[regular link](https://example.com)"),
    ],
)
def test_strip_markdown_images(input_md, expected):
    assert strip_markdown_images(input_md) == expected


def test_log_missing_content_file_logs_error(mocker):
    """Logs an error with the reason, identifier, and source."""
    mock_log = mocker.patch("learning_resources.utils.log")
    identifier = "block-v1:MITx+6.00x+2T2020+type@problem+block@abc"

    log_missing_content_file(identifier, reason="not_in_db", source="contentfiles_api")

    mock_log.error.assert_called_once_with(
        "Missing ContentFile (%s) for edx_module_id=%s [source=%s]",
        "not_in_db",
        identifier,
        "contentfiles_api",
    )


@pytest.mark.parametrize(
    ("edx_module_id", "loggable"),
    [
        ("block-v1:MITx+6.00x+2T2020+type@problem+block@abc", True),
        ("block-v1:MITxT+6.431x+3T2026+type@problemset+block@pset1", True),
        ("block-v1:MITx+6.00x+2T2020+type@video+block@abc", True),
        ("block-v1:MITx+6.00x+2T2020+type@html+block@abc", True),
        # Exact-segment matching: problem-prefixed folder names other than
        # the listed types do not alert.
        ("block-v1:MITx+6.00x+2T2020+type@problem_sets+block@abc", False),
        ("block-v1:MITx+6.00x+2T2020+type@problemsets+block@abc", False),
        ("asset-v1:MITx+6.00x+2T2020+type@asset+block@transcript.srt", True),
        ("asset-v1:MITx+6.00x+2T2020+type@asset+block@transcript.vtt", True),
        ("asset-v1:MITx+6.00x+2T2020+type@asset+block@TRANSCRIPT.SRT", True),
        ("asset-v1:MITx+6.00x+2T2020+type@asset+block@image.png", False),
        ("block-v1:MITx+6.00x+2T2020+type@vertical+block@abc", False),
        ("block-v1:MITx+6.00x+2T2020+type@discussion+block@abc", False),
        ("block-v1:MITx+6.00x+2T2020+type@folder+block@abc", False),
        ("does-not-exist", False),
        ("junk+type@problem+block@abc", False),
        ("prefix block-v1:MITx+6.00x+2T2020+type@video+block@abc", False),
        # Widening vs. the old \S+ regex: whitespace inside a valid id no
        # longer disqualifies it (Canvas run-ids contain spaces).
        ("block-v1:MITx+6.00x +2T2020+type@problem+block@abc", True),
        # Edge whitespace is trimmed before validation (transport junk,
        # never part of a stored id).
        ("block-v1:MITx+6.00x+2T2020+type@problem+block@abc ", True),
        (" block-v1:MITx+6.00x+2T2020+type@problem+block@abc", True),
        (" asset-v1:MITx+6.00x+2T2020+type@asset+block@transcript.srt ", True),
        # Third deliberate widening: asset-v1 ids no longer require a literal
        # type@asset segment - any valid asset-v1 id ending in .srt/.vtt logs.
        ("asset-v1:MITx+6.00x+2T2020+type@vertical+block@foo.srt", True),
        ("", False),
        (None, False),
    ],
)
def test_is_loggable_missing_content_id(edx_module_id, loggable):
    """Only important block types (problem/video/html/.srt/.vtt) are loggable."""
    assert is_loggable_missing_content_id(edx_module_id) is loggable


@pytest.mark.parametrize(
    ("edx_module_id", "valid"),
    [
        # Standard shapes produced by the ETL
        ("block-v1:MITx+6.00x+2T2020+type@problem+block@abc", True),
        ("block-v1:MITx+6.00x+2T2020+type@vertical+block@abc", True),
        ("block-v1:MITx+6.00x+2T2020+type@tabs+block@abc", True),
        ("asset-v1:MITx+6.00x+2T2020+type@asset+block@handout.pdf", True),
        # Real prod shapes: Canvas run-ids with spaces, empty type
        # segment, '+' inside the type name, tab in an asset filename.
        ("block-v1:34819-FA25 18.01L+canvas+type@g085f027c+block@2-dot-11", True),
        ("block-v1:33414-21H.363+canvas+type@+block@gfaf809b", True),
        (
            (
                "block-v1:28770-15.060_FA24+canvas"
                "+type@Discrete+Nonlinear_Optimization+block@x"
            ),
            True,
        ),
        ("asset-v1:MITxT+16.00x+0T2026+type@asset+block@lec_\t.srt", True),
        # Prefix collisions with blocklist entries are NOT blocked
        ("block-v1:X+type@discussion_forum+block@y", True),
        ("block-v1:X+type@polling+block@y", True),
        # Content-bearing types resembling blocklist entries stay allowed
        ("block-v1:X+type@word_cloud+block@y", True),
        ("block-v1:X+type@library_content+block@y", True),
        # Never-content block types are rejected (case-insensitive)
        (
            (
                "block-v1:MITxT+18.03.2x+1T2025+type@discussion"
                "+block@discussion_recitation13-tab3"
            ),
            False,
        ),
        ("block-v1:X+type@DISCUSSION+block@y", False),
        ("block-v1:X+type@openassessment+block@y", False),
        ("block-v1:X+type@poll+block@y", False),
        ("block-v1:X+type@survey+block@y", False),
        ("block-v1:X+type@drag-and-drop-v2+block@y", False),
        ("block-v1:X+type@lti_consumer+block@y", False),
        ("block-v1:X+type@done+block@y", False),
        ("block-v1:X+type@completion+block@y", False),
        ("block-v1:X+type@edx_sga+block@y", False),
        ("block-v1:X+type@recap+block@y", False),
        ("block-v1:X+type@ubcpi+block@y", False),
        ("block-v1:X+type@qualtricssurvey+block@y", False),
        # Garbage: wrong/missing prefix or missing markers
        ("block_xpro", False),
        ("does-not-exist", False),
        ("junk+type@problem+block@abc", False),
        ("prefix block-v1:X+type@problem+block@abc", False),
        ("block-v1:X+type@problem", False),
        ("block-v1:", False),
        ("", False),
        (None, False),
    ],
)
def test_is_valid_edx_module_id(edx_module_id, valid):
    """Valid ids are well-formed opaque keys of types that can have content."""
    assert is_valid_edx_module_id(edx_module_id) is valid


def test_filter_valid_edx_module_ids():
    """Only the valid ids survive, edge-trimmed, order preserved."""
    valid_problem = "block-v1:MITx+6.00x+2T2020+type@problem+block@abc"
    valid_vertical = "block-v1:MITx+6.00x+2T2020+type@vertical+block@abc"
    assert filter_valid_edx_module_ids(
        [
            valid_problem,
            "block-v1:X+type@discussion+block@y",
            "block_xpro",
            f"{valid_vertical} ",
        ]
    ) == [valid_problem, valid_vertical]


def test_loggable_is_subset_of_valid():
    """An invalid id is never loggable, whatever its type segment claims."""
    assert not is_loggable_missing_content_id("junk+type@problem+block@abc")
    assert not is_loggable_missing_content_id("block-v1:X+type@discussion+block@y")


def test_log_missing_content_file_skips_unimportant_block_type(mocker):
    """An unimportant block type is not logged at all."""
    mock_log = mocker.patch("learning_resources.utils.log")

    log_missing_content_file(
        "block-v1:MITx+6.00x+2T2020+type@discussion+block@abc",
        reason="not_in_db",
        source="contentfiles_api",
    )

    mock_log.error.assert_not_called()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("clean text", "clean text"),
        ("", ""),
        ("Résumé en français : déjà vu", "Résumé en français : déjà vu"),
        ("nul\x00char", "nulchar"),
        ("multi\x00ple\x00nuls", "multiplenuls"),
        ("bad\ud800surrogate", "bad?surrogate"),
        ("\x00\ud800", "?"),
    ],
)
def test_sanitize_llm_text(text, expected):
    """sanitize_llm_text should strip NULs and replace lone surrogates"""
    result = utils.sanitize_llm_text(text)
    assert result == expected
    # The result must always be storable: strict UTF-8 encoding cannot raise
    result.encode("utf-8")


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Hello World", "hello-world"),
        # Accented latin reduces to its base letters
        ("Café Über Ångström", "cafe-uber-angstrom"),
        # Punctuation becomes a separator rather than being deleted, which is
        # where django.utils.text.slugify diverges. Real prod title.
        (
            "Electricity and Magnetism: Maxwell’s Equations",  # noqa: RUF001
            "electricity-and-magnetism-maxwell-s-equations",
        ),
        ("A/B Testing", "a-b-testing"),
        ("under_scores_too", "under-scores-too"),
        # Runs collapse, edges trim
        ("  ...Hello   ---   World!!  ", "hello-world"),
        # Truncated at 60 backing off to the last separator, no trailing dash
        (
            "Artificial Intelligence in Healthcare: Fundamentals and Applications",
            "artificial-intelligence-in-healthcare-fundamentals-and",
        ),
        # No ascii letters -> blank. All three are real prod titles.
        ("创业101: 你的客户是谁？", ""),  # noqa: RUF001
        ("스타트업 기업가정신 102", ""),
        ("123 456", ""),
        ("", ""),
    ],
)
def test_slugify_title(title, expected):
    """slugify_title mirrors the frontend slugify, including its blank cases"""
    assert utils.slugify_title(title) == expected


@pytest.mark.parametrize(
    "title",
    [
        "Artificial Intelligence in Healthcare: Fundamentals and Applications",
        "Architecture and Systems Engineering: Models and Methods to Manage Complexity",
        "a" * 200,
    ],
)
def test_slugify_title_truncation(title):
    """A truncated slug stays within the cap and never ends on a separator"""
    slug = utils.slugify_title(title)
    assert len(slug) <= utils.SLUG_MAX_LENGTH
    assert not slug.endswith("-")


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Hello World", "hello-world"),
        # A path segment is mandatory, so a blank slug becomes the literal
        ("创业101: 你的客户是谁？", "resource"),  # noqa: RUF001
        ("", "resource"),
    ],
)
def test_path_slug(title, expected):
    """path_slug substitutes a literal where the title yields no slug"""
    assert utils.path_slug(title) == expected


@pytest.mark.parametrize(
    ("segment", "expected"),
    [
        # MITx Online readable_ids depend on ':' and '+' surviving unescaped
        ("course-v1:MITxT+14.100x", "course-v1:MITxT+14.100x"),
        ("program-v1:UAI+B2C.2", "program-v1:UAI+B2C.2"),
        # Anything that would change the path shape is escaped
        ("a/b", "a%2Fb"),
        ("a b", "a%20b"),
        ("a?b#c", "a%3Fb%23c"),
    ],
)
def test_encode_path_segment(segment, expected):
    """Characters legal in a path segment are left unescaped"""
    assert utils.encode_path_segment(segment) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Hello World", "/search?resource=7&resource_title=hello-world"),
        # resource_title is omitted, not emitted blank
        ("创业101", "/search?resource=7"),
    ],
)
def test_resource_drawer_path(title, expected):
    """The drawer path carries the id, and the slug only when there is one"""
    assert utils.resource_drawer_path(7, title) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected_path"),
    [
        # Dedicated pages -----------------------------------------------------
        (
            {
                "resource_type": "video",
                "resource_id": 6385,
                "title": "Lecture 1",
                "parent_id": 6384,
            },
            "/video/6385/lecture-1?playlist=6384",
        ),
        # A video outside any playlist still has its own page
        (
            {"resource_type": "video", "resource_id": 6385, "title": "Lecture 1"},
            "/video/6385/lecture-1",
        ),
        (
            {
                "resource_type": "video_playlist",
                "resource_id": 6384,
                "title": "Data Analysis",
            },
            "/video-playlist/6384/data-analysis",
        ),
        (
            {
                "resource_type": "podcast",
                "resource_id": 14144,
                "title": "Beyond Biology",
            },
            "/podcast/14144/beyond-biology",
        ),
        (
            {
                "resource_type": "podcast_episode",
                "resource_id": 14145,
                "title": "Insight to Impact",
                "parent_id": 14144,
            },
            "/podcast/14144/podcast_episode/14145/insight-to-impact",
        ),
        # MITx Online course/program pages, keyed on readable_id
        (
            {
                "resource_type": "course",
                "resource_id": 2797,
                "title": "Behavioral Economics",
                "readable_id": "course-v1:MITxT+14.100x",
                "platform_code": "mitxonline",
            },
            "/courses/course-v1:MITxT+14.100x",
        ),
        (
            {
                "resource_type": "program",
                "resource_id": 2881,
                "title": "DEDP",
                "readable_id": "program-v1:MITx+DEDP",
                "platform_code": "mitxonline",
                "resource_category": "Program",
            },
            "/programs/program-v1:MITx+DEDP",
        ),
        # display_mode="course" upstream, stored as resource_category
        (
            {
                "resource_type": "program",
                "resource_id": 87435,
                "title": "Fundamentals of Deep Learning",
                "readable_id": "program-v1:UAI+B2C.2",
                "platform_code": "mitxonline",
                "resource_category": "Course",
            },
            "/courses/p/program-v1:UAI+B2C.2",
        ),
        # OCW course pages, keyed on the course name in the stored url
        (
            {
                "resource_type": "course",
                "resource_id": 3308,
                "title": "Infrastructure and Energy",
                "readable_id": "11.165+fall_2011",
                "platform_code": "ocw",
                "url": "https://ocw.mit.edu/courses/11-165-urban-energy-systems-and-policy-fall-2011/",
            },
            "/courses/o/11-165-urban-energy-systems-and-policy-fall-2011/",
        ),
        # The learn form of the url, as stored once OCW courses move to learn
        (
            {
                "resource_type": "course",
                "resource_id": 3308,
                "title": "Infrastructure and Energy",
                "readable_id": "11.165+fall_2011",
                "platform_code": "ocw",
                "url": "https://learn.mit.edu/courses/o/11-165-urban-energy-systems-and-policy-fall-2011/",
            },
            "/courses/o/11-165-urban-energy-systems-and-policy-fall-2011/",
        ),
        # Only the path is read: RC stores some courses on live-qa.ocw.mit.edu
        (
            {
                "resource_type": "course",
                "resource_id": 3309,
                "title": "Game Theory",
                "readable_id": "14.126+spring_2024",
                "platform_code": "ocw",
                "url": "https://live-qa.ocw.mit.edu/courses/14.126-game-theory-spring-2024",
            },
            "/courses/o/14.126-game-theory-spring-2024/",
        ),
        # Drawer fallbacks ----------------------------------------------------
        # An OCW course whose url names no course has no page to address it by
        (
            {
                "resource_type": "course",
                "resource_id": 3308,
                "title": "Infrastructure and Energy",
                "readable_id": "11.165+fall_2011",
                "platform_code": "ocw",
                "url": "https://ocw.mit.edu/search/",
            },
            "/search?resource=3308&resource_title=infrastructure-and-energy",
        ),
        (
            {
                "resource_type": "course",
                "resource_id": 3308,
                "title": "Infrastructure and Energy",
                "readable_id": "11.165+fall_2011",
                "platform_code": "ocw",
            },
            "/search?resource=3308&resource_title=infrastructure-and-energy",
        ),
        # Only OCW courses have a course site: other OCW resources keep the drawer
        (
            {
                "resource_type": "document",
                "resource_id": 106946,
                "title": "Principles of Microeconomics",
                "platform_code": "ocw",
                "url": "https://ocw.mit.edu/courses/14-01-principles-of-microeconomics-fall-2023/",
            },
            "/search?resource=106946&resource_title=principles-of-microeconomics",
        ),
        # A course on any other platform has no page of its own, even though
        # its url has the same /courses/<name>/ shape as an OCW course's
        (
            {
                "resource_type": "course",
                "resource_id": 2683,
                "title": "Laser Fundamentals",
                "readable_id": "course-v1:xPRO+LASERx4",
                "platform_code": "xpro",
                "url": "https://xpro.mit.edu/courses/course-v1:xPRO+LASERx4/",
            },
            "/search?resource=2683&resource_title=laser-fundamentals",
        ),
        # An episode with no parent podcast has no page to address it by
        (
            {
                "resource_type": "podcast_episode",
                "resource_id": 14145,
                "title": "Orphan Episode",
            },
            "/search?resource=14145&resource_title=orphan-episode",
        ),
        (
            {
                "resource_type": "document",
                "resource_id": 99,
                "title": "Some Document",
            },
            "/search?resource=99&resource_title=some-document",
        ),
        # MITx Online without a readable_id cannot form a product URL
        (
            {
                "resource_type": "course",
                "resource_id": 1,
                "title": "No Readable Id",
                "platform_code": "mitxonline",
            },
            "/search?resource=1&resource_title=no-readable-id",
        ),
    ],
)
def test_learn_url(settings, kwargs, expected_path):
    """learn_url returns the dedicated page where one exists, else the drawer"""
    settings.APP_BASE_URL = "https://learn.test/"
    assert utils.learn_url(**kwargs) == f"https://learn.test{expected_path}"


def test_learn_url_is_never_blank(settings):
    """Every resource type resolves to a location, so consumers need no fallback"""
    settings.APP_BASE_URL = "https://learn.test/"
    for resource_type in LearningResourceType.names():
        url = utils.learn_url(
            resource_type=resource_type, resource_id=1, title="Some Title"
        )
        assert url.startswith("https://learn.test/")
