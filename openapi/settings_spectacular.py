"""
Django settings specific to DRF Spectacular
"""

open_spectacular_settings = {
    "TITLE": "MIT Learn API",
    "DESCRIPTION": "MIT public API",
    "VERSION": "0.0.1",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_URLCONF": "main.urls",
    "ENUM_GENERATE_CHOICE_DESCRIPTION": True,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "ContentFeedbackSentimentEnum": (
            "content_feedback.constants.CONTENT_FEEDBACK_SENTIMENT_CHOICES"
        ),
        "ContentFileContentTypeEnum": (
            "learning_resources.constants.VALID_COURSE_CONTENT_CHOICES"
        ),
        "UnitKindEnum": "learning_resources.models.Unit.Kind",
        "UnitContentFileRelationEnum": (
            "learning_resources.models.UnitContentFile.Relation"
        ),
        "ProfilePrerequisitesCourseStatesEnum": (
            "learning_resources.serializers.PREREQUISITES_COURSE_STATES"
        ),
        "ProfileStatedPrerequisiteKindEnum": (
            "learning_resources.profiles.schemas.STATED_PREREQUISITE_KINDS"
        ),
    },
    "AUTHENTICATION_WHITELIST": [],
    "SCHEMA_PATH_PREFIX": "/api/v[0-9]",
    "PREPROCESSING_HOOKS": [
        "openapi.hooks.preprocess_exclude_canvas_slash_routes",
    ],
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "openapi.hooks.postprocess_x_enum_descriptions",
    ],
}
