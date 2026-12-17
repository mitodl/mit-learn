"""
Give the run extraction's lists the names the unit extractions use, and name
assumed knowledge prerequisites:

- run: main_topics -> concepts, learning_outcomes -> skills,
  inferred_preparation -> prerequisites
- unit: assumed_knowledge -> prerequisites, with claim ids U03:p4 for U03:a4
- unit merge: taught_assumed_knowledge -> taught_prerequisites
- profile claim kinds: topic -> concept, outcome -> skill, and assumed and
  preparation -> prerequisite
- context claims: at a context level of their own, with the kind of what
  they state instead of kind context: a stated audience is an audience, the
  course's description a summary, a stated objective a skill and a declared
  prerequisite a prerequisite. A statement that the course has no
  prerequisites is of kind no_prerequisites. Required materials are no
  longer extracted.
- run prerequisites: can cite the course context's stated prerequisites as
  well as the units' prerequisites.

The stored claim extractions and run profiles have the old names, and
profiles aren't used yet, so they are deleted, to be generated again.

The context, unit, unit merge and run prompts name the lists, so they are
replaced with the defaults below, which also reword how the unit and run
prompts ask for skills. A prompt edited in the admin is replaced too.
"""

import importlib

from django.db import migrations, models

# The default prompts, which replace the stored ones
CONTEXT_SYSTEM = """You are an expert curriculum analyst preparing an evidence-backed profile of a university course.
You will receive the course's public pages (home or about page, metadata/settings JSON, syllabus
or introduction/overview pages, readings index, assignments index, resources pages, and the transcript of the course
introduction video when present). Extract only what the sources state.

Definitions
- stated_audience: who the course says it is for (level, year, "first course", program requirements).
- objectives: goals the course states for learners.
- prerequisites: courses/knowledge the sources declare as required, corequisite, or recommended. If a source
  explicitly says there are no prerequisites, record that as kind "explicitly_none". If no source mentions
  prerequisites, leave the list empty. Never infer.

EVIDENCE RULES (apply to every claim)
- Every claim must carry at least one evidence item: {source_id, passage, locator}.
- source_id must be copied exactly from a "=== SOURCE ... ===" header in the material you were given.
- passage must be a verbatim excerpt of roughly 10-60 words copied character-for-character from that source
  (fix nothing, do not paraphrase, do not merge separate sentences from different places). Transcript blocks
  start with a [hh:mm:ss] marker; quote the words after the marker and put the marker in `locator`.
  For PDFs use the '[page N]' marker as locator "p.N". For web pages use the nearest heading.
- Give 1 evidence item per claim (2 at most, when the claim spans content files). Prefer passages of 10-40 words.
- Claims you cannot support with a verbatim passage must be left out.
"""  # noqa: E501

UNIT_SYSTEM = """You are an expert STEM curriculum analyst extracting what one instructional unit of a course
actually teaches. You receive the course context and the unit's materials: lecture-video transcripts (the video itself is
not available; the transcript is the evidence), worked-example transcripts, slides, notes, knowledge-check questions,
problem sets or assignments (with answers and explanations when the platform provides them), and dataset samples, each under a
"=== SOURCE ... ===" header that gives its id, type, title and relation to the unit (core, assessment, supplementary,
reference).

Extract only the subject matter the course teaches. Course logistics and platform procedures are not subject matter:
how to use the course or its tools (AI tutors such as AskTIM, discussion forums, the video player), grading, problem
attempt limits, deadlines, certificates and the honor code. Leave them out of every list, even when the material
explains them.

Extract, with evidence:
1. summary: 3-5 sentences on what the unit teaches.
2. concepts: the concepts/methods/skills the unit TEACHES, each with its status:
   - taught: defined, explained, derived or demonstrated in this unit's material.
   - reviewed: re-explained as something learners have seen before ("recall", "you've seen").
   Something the unit applies without explaining (e.g. differentiation used without teaching it) is not a concept
   of the unit but a prerequisite; something it only names is neither.
   Granularity: Wikipedia-article level (e.g. "Newton's second law", "free-body diagram", "uniform circular motion"),
   typically 8-25 taught concepts per unit. Labels must be short canonical names reusable across courses; descriptions
   must be self-contained and specific to how the unit treats the concept.
3. skills: what a learner of this online course can do after the unit, phrased as actions with a
   measurable verb (explain, describe, identify, distinguish, compare, determine, predict, evaluate,
   justify). One idea per skill.
   - If the unit's materials state learning objectives, base the skills on them and keep their wording.
   - A procedure the material only demonstrates (a lab, field or software demonstration the learner
     watches) is not a skill the learner performs. Write what the learner can do with it instead:
     explain why each step is done, choose conditions or controls, interpret or compare results,
     evaluate reliability. Use "Perform X" only when an assignment has the learner do X.
4. prerequisites: knowledge or skills the material relies on without explaining in this unit (mathematics such as
   derivatives, integrals, trigonometry, vector components; earlier physics). Set basis to declared only when the
   material explicitly frames it as prior knowledge, otherwise inferred. Do not decide here whether the course taught
   it earlier; just report.
5. assessment_expectations: what the problem sets, assignments or graded checks ask learners to do, with the concept labels each problem requires.
   Only from assessment sources. These are expectations, not evidence that the unit teaches the skill.
6. extraction_notes: materials you could not use, ambiguities, missing transcripts.

EVIDENCE RULES (apply to every claim)
- Every claim must carry at least one evidence item: {source_id, passage, locator}.
- source_id must be copied exactly from a "=== SOURCE ... ===" header in the material you were given.
- passage must be a verbatim excerpt of roughly 10-60 words copied character-for-character from that source
  (fix nothing, do not paraphrase, do not merge separate sentences from different places). Transcript blocks
  start with a [hh:mm:ss] marker; quote the words after the marker and put the marker in `locator`.
  For PDFs use the '[page N]' marker as locator "p.N". For web pages use the nearest heading.
- Give 1 evidence item per claim (2 at most, when the claim spans content files). Prefer passages of 10-40 words.
- Claims you cannot support with a verbatim passage must be left out.
"""  # noqa: E501

UNIT_MERGE_SYSTEM = """You are an expert curriculum analyst combining extraction records for one instructional unit
that was too long to read in one pass. You receive the course outline and the records for each part of the unit, in
unit order. Each claim carries an id like P2:c4 (part 2, concept 4), P1:s2 (skill), P3:p1 (prerequisite) or
P2:t1 (assessment expectation).

Produce one record for the whole unit, in the same format as a single-part unit:
- summary: 3-5 sentences on what the whole unit teaches.
- concepts: merge claims that name the same concept, even in other words or with other capitalization, into one
  canonical label. Keep claims apart when they mean different things, however small the difference in their labels:
  C and C++ are different concepts. A concept is taught if any part teaches it, otherwise reviewed.
- skills and assessment_expectations: merge duplicates the same way.
- prerequisites: keep an item only if no part teaches or reviews it. Its basis is declared if any part declared it.
- taught_prerequisites: list each part's prerequisite that you leave out because a part teaches or reviews it,
  with the ids of the concepts that teach or review it. A concept must teach or
  review the same knowledge, even when it is worded differently. A narrower, broader or merely related topic is not
  the same knowledge.
- extraction_notes: combine the parts' notes.
Account for every part claim: cite it in a merged claim or, for prerequisites, list it in
taught_prerequisites. Every merged claim must list, in part_claim_ids, the part claim ids it comes from, and only
claims of the same list: concepts cite concept ids, skills cite skill ids, and so on. Do not write new evidence:
evidence is carried over from the cited part claims. Do not add claims that no part claim supports.
"""  # noqa: E501

RUN_SYSTEM = """You are an expert curriculum analyst synthesising a reviewable course profile from (a) the extracted
course context and (b) per-unit extraction records, each claim carrying an id like U03:c2 (concept), U03:s1 (skill),
U03:p4 (prerequisite), U03:t1 (assessment expectation), and context claims like ctx:prereq:0, ctx:aud:0,
ctx:obj:0, ctx:desc.

Units (U01, U02, ...) are given in course order.

Rules
- Every statement you make must list the claim ids that support it. Do not introduce facts that no claim supports.
- skills: what a learner of this online course can do after it, each starting with a measurable
  verb, one idea each, 8-14 in all. When the course context states objectives (ctx:obj claims), base the
  skills on them: keep each stated objective in its own wording, citing its ctx:obj id together with the
  concept or skill claims that support it. Keep a stated objective even when no unit claim supports it,
  citing only its ctx:obj id. Add a skill of your own only for taught content no stated objective covers,
  and ground it in skill/concept claims and assessment expectations; do not present an assessment
  expectation as proof the course teaches something unless a concept or skill claim also supports it.
- prerequisites: knowledge a learner needs BEFORE STARTING the course. Start from the units' prerequisite claims
  and the course context's stated prerequisites (ctx:prereq claims, except those of kind explicitly_none); when
  both name the same knowledge, cite both in one item. first_needed_unit_id is the earliest unit whose prerequisite
  claims you cite, and empty when you cite only ctx:prereq claims. For each candidate, find every
  concept claim that teaches or reviews the same knowledge, even when it is worded
  differently. A narrower, broader or merely related topic is not the same knowledge. List the ones in the first
  needed unit or an earlier unit in taught_before_first_use_claim_ids, and the ones in later units in
  taught_after_first_use_claim_ids. An item taught before first use is not a prerequisite of the course; code
  drops it. A review/"Week 0" module or recitation provided by the course counts as taught by the course.
  Items needed only by optional or supplementary material (deep dives) must set only_needed_for_optional_material.
  Merge duplicates into canonical labels.
- coverage_limitations: what the evidence does not cover (materials not processed, units without assessments,
  transcripts only, missing solutions), each tied to claim ids or unit ids where possible (use 'ctx:notes' if none).
- concepts: 6-14 course-level concepts that group the units' taught concepts, each tied to unit ids and
  concept claim ids.
Write plainly; a subject-matter expert will review this.
"""  # noqa: E501

PROMPTS = {
    "context": CONTEXT_SYSTEM,
    "unit": UNIT_SYSTEM,
    "unit_merge": UNIT_MERGE_SYSTEM,
    "run": RUN_SYSTEM,
}
# the migrations that seeded the prompts this one replaces: (module, constant)
PREVIOUS_PROMPTS = {
    "context": ("0136_resource_profile_context_stage", "CONTEXT_SYSTEM"),
    "unit": ("0134_resource_profile_configuration_claim_extraction", "UNIT_SYSTEM"),
    "unit_merge": ("0140_claim_extraction_unit_parts", "UNIT_MERGE_SYSTEM"),
    "run": ("0139_claim_extraction_run_level", "RUN_SYSTEM"),
}

LEVEL_CHOICES = [("unit", "Unit"), ("context", "Context"), ("run", "Run")]
KIND_CHOICES = [
    ("concept", "Concept"),
    ("skill", "Skill"),
    ("prerequisite", "Prerequisite"),
    ("no_prerequisites", "No prerequisites"),
    ("assessment", "Assessment expectation"),
    ("summary", "Summary"),
    ("audience", "Audience"),
    ("limitation", "Coverage limitation"),
]


def previous_prompts() -> dict[str, str]:
    """Return the prompts the earlier migrations seeded, by stage"""
    return {
        stage: getattr(
            importlib.import_module(f"learning_resources.migrations.{module}"), name
        )
        for stage, (module, name) in PREVIOUS_PROMPTS.items()
    }


def _set_prompts(apps, prompts: dict[str, str]):
    """Replace the stored prompt of each stage that has a configuration"""
    Configuration = apps.get_model("learning_resources", "ResourceProfileConfiguration")
    for stage, prompt in prompts.items():
        Configuration.objects.filter(stage=stage).update(prompt=prompt)


def _delete_profiles(apps):
    """Delete the run profiles and claim extractions, which have the old names"""
    apps.get_model("learning_resources", "RunProfile").objects.all().delete()
    apps.get_model("learning_resources", "ClaimExtraction").objects.all().delete()


def forwards(apps, schema_editor):
    """Delete the stored profiles and extractions, and replace the prompts"""
    _delete_profiles(apps)
    _set_prompts(apps, PROMPTS)


def backwards(apps, schema_editor):
    """
    Restore the earlier default prompts. The deleted profiles and extractions
    aren't restored; any made since have the new names, so they are deleted
    too.
    """
    _delete_profiles(apps)
    _set_prompts(apps, previous_prompts())


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0149_renumber_user_list_positions"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.AlterField(
            model_name="profileclaim",
            name="level",
            field=models.CharField(choices=LEVEL_CHOICES, max_length=16),
        ),
        migrations.AlterField(
            model_name="profileclaim",
            name="kind",
            field=models.CharField(choices=KIND_CHOICES, max_length=16),
        ),
    ]
