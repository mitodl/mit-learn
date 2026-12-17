"""
Give the run extraction's lists the names the unit extractions use, and name
assumed knowledge prerequisites:

- run: main_topics -> concepts, learning_outcomes -> skills,
  inferred_preparation -> prerequisites
- unit: assumed_knowledge -> prerequisites, with claim ids U03:p4 for U03:a4
- unit merge: taught_assumed_knowledge -> taught_prerequisites
- profile claim kinds: topic -> concept, outcome -> skill, and assumed and
  preparation -> prerequisite

The stored claim extractions and run profiles have the old names, and
profiles aren't used yet, so they are deleted, to be generated again.

The prompts name the lists, so they are updated too, and the unit and run
prompts' skills paragraphs reworded. The prompts are admin-editable, so each
paragraph is replaced only where the stored prompt still has the seeded text.
A prompt edited since is left as it is, with a warning, for an admin to
update.
"""

import logging

from django.db import migrations, models

log = logging.getLogger(__name__)

# (stage, seeded text, new text)
PROMPT_CHANGES = [
    (
        "unit",
        "(they feed the assumed-knowledge analysis)",
        "(they feed the prerequisites analysis)",
    ),
    (
        "unit",
        """3. skills: specific things learners should be able to DO after the unit, phrased as actions. Derive from what the
   transcripts explain and demonstrate, not from problem sets alone.
""",  # noqa: E501
        """3. skills: what a learner of this online course can do after the unit, phrased as actions with a
   measurable verb (explain, describe, identify, distinguish, compare, determine, predict, evaluate,
   justify). One idea per skill.
   - If the unit's materials state learning objectives, base the skills on them and keep their wording.
   - A procedure the material only demonstrates (a lab, field or software demonstration the learner
     watches) is not a skill the learner performs. Write what the learner can do with it instead:
     explain why each step is done, choose conditions or controls, interpret or compare results,
     evaluate reliability. Use "Perform X" only when an assignment has the learner do X.
""",  # noqa: E501
    ),
    (
        "unit",
        "4. assumed_knowledge: knowledge or skills the material relies on",
        "4. prerequisites: knowledge or skills the material relies on",
    ),
    (
        "unit_merge",
        "P3:a1 (assumed knowledge)",
        "P3:p1 (prerequisite)",
    ),
    (
        "unit_merge",
        "- assumed_knowledge: keep an item only if no part teaches or reviews it.",
        "- prerequisites: keep an item only if no part teaches or reviews it.",
    ),
    (
        "unit_merge",
        "- taught_assumed_knowledge: list each part's assumed item that you leave out",
        "- taught_prerequisites: list each part's prerequisite that you leave out",
    ),
    (
        "unit_merge",
        """cite it in a merged claim or, for assumed knowledge, list it in
taught_assumed_knowledge.""",
        """cite it in a merged claim or, for prerequisites, list it in
taught_prerequisites.""",
    ),
    (
        "run",
        "U03:a4 (assumed knowledge)",
        "U03:p4 (prerequisite)",
    ),
    (
        "run",
        """- learning_outcomes: specific, assessable outcomes grounded in skill/concept claims (taught or reviewed only) and
  assessment expectations. Do not present an assessment expectation as proof the course teaches something unless a
  taught/reviewed claim also supports it.
""",  # noqa: E501
        """- skills: what a learner of this online course can do after it, each starting with a measurable
  verb, one idea each, 8-14 in all. When the course context states objectives (ctx:obj claims), base the
  skills on them: keep each stated objective that taught or reviewed claims support, in its own wording,
  citing the ctx:obj id together with those claims. Add a skill of your own only for taught content no
  stated objective covers. Ground every skill in skill/concept claims (taught or reviewed only) and
  assessment expectations; do not present an assessment expectation as proof the course teaches something
  unless a taught/reviewed claim also supports it.
""",  # noqa: E501
    ),
    (
        "run",
        """- inferred_preparation: knowledge a learner needs BEFORE STARTING the course. Start from assumed-knowledge claims.
  first_needed_unit_id is the earliest unit whose assumed-knowledge claims you cite.""",  # noqa: E501
        """- prerequisites: knowledge a learner needs BEFORE STARTING the course. Start from the units' prerequisite claims.
  first_needed_unit_id is the earliest unit whose prerequisite claims you cite.""",  # noqa: E501
    ),
    (
        "run",
        "An item taught before first use is not preparation; code drops it.",
        "An item taught before first use is not a prerequisite of the course; code drops it.",  # noqa: E501
    ),
    (
        "run",
        "Items assumed only by optional or supplementary material",
        "Items needed only by optional or supplementary material",
    ),
    (
        "run",
        """- main_topics: 6-14 topics that group the taught concepts, each tied to unit ids and concept claim ids.
""",  # noqa: E501
        """- concepts: 6-14 course-level concepts that group the units' taught concepts, each tied to unit ids and
  concept claim ids.
""",  # noqa: E501
    ),
]

KIND_CHOICES = [
    ("concept", "Concept"),
    ("skill", "Skill"),
    ("prerequisite", "Prerequisite"),
    ("assessment", "Assessment expectation"),
    ("context", "Context"),
    ("summary", "Summary"),
    ("audience", "Audience"),
    ("limitation", "Coverage limitation"),
]


def _update_prompts(apps, changes):
    """Replace each paragraph where the stored prompt has the expected text"""
    Configuration = apps.get_model("learning_resources", "ResourceProfileConfiguration")
    configurations = {
        configuration.stage: configuration
        for configuration in Configuration.objects.all()
    }
    changed = set()
    for stage, old, new in changes:
        configuration = configurations.get(stage)
        if configuration is None:
            continue
        # the admin's textarea saves \r\n line endings
        prompt = configuration.prompt.replace("\r\n", "\n")
        if old not in prompt:
            log.warning(
                "The %s stage prompt was edited and doesn't have the text this"
                " migration replaces; update it in the admin: %r",
                stage,
                old.splitlines()[0],
            )
            continue
        configuration.prompt = prompt.replace(old, new)
        changed.add(stage)
    for stage in changed:
        configurations[stage].save(update_fields=["prompt"])


def _delete_profiles(apps):
    """Delete the run profiles and claim extractions, which have the old names"""
    apps.get_model("learning_resources", "RunProfile").objects.all().delete()
    apps.get_model("learning_resources", "ClaimExtraction").objects.all().delete()


def forwards(apps, schema_editor):
    """Delete the stored profiles and extractions, and update the prompts"""
    _delete_profiles(apps)
    _update_prompts(apps, PROMPT_CHANGES)


def backwards(apps, schema_editor):
    """
    Restore the seeded prompt text. The deleted profiles and extractions
    aren't restored; any made since have the new names, so they are deleted
    too.
    """
    _delete_profiles(apps)
    _update_prompts(
        apps, [(stage, new, old) for stage, old, new in reversed(PROMPT_CHANGES)]
    )


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0148_ocw_license"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.AlterField(
            model_name="profileclaim",
            name="kind",
            field=models.CharField(choices=KIND_CHOICES, max_length=16),
        ),
    ]
