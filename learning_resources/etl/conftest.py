"""Common ETL test fixtures"""

import pytest

from learning_resources.constants import PlatformType
from learning_resources.factories import LearningResourcePlatformFactory


@pytest.fixture(autouse=True)
def etl_settings(settings):
    """Global ETL test settings"""
    settings.SKIP_TIKA = False
    # no decision model server: practice problems load unassessed
    settings.OL_LLM_SYSTEMONE_BASE_URL = ""
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = ""
    return settings


@pytest.fixture(autouse=True)
def no_decision_model_topics(mocker):
    """Loaders that ask the decision model for topics get none, unless a test says"""
    return mocker.patch(
        "learning_resources_search.plugins.get_similar_topics_decision",
        return_value=[],
    )


@pytest.fixture
def canvas_platform():
    """Create the platform a Canvas course is written with"""
    return LearningResourcePlatformFactory.create(code=PlatformType.canvas.name)
