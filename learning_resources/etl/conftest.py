"""Common ETL test fixtures"""

import pytest

from learning_resources.constants import PlatformType
from learning_resources.factories import LearningResourcePlatformFactory


@pytest.fixture(autouse=True)
def etl_settings(settings):
    """Global ETL test settings"""
    settings.SKIP_TIKA = False
    return settings


@pytest.fixture
def canvas_platform():
    """Create the platform a Canvas course is written with"""
    return LearningResourcePlatformFactory.create(code=PlatformType.canvas.name)
