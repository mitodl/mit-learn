"""Remove course assessments from Qdrant and clear their summaries"""

from collections import Counter

from django.core.management import BaseCommand, CommandError
from django.db.models import Q

from learning_resources.models import ASSESSMENT_Q, ContentFile, LearningResourceRun
from main.utils import chunks
from vector_search.constants import CONTENT_FILES_COLLECTION_NAME
from vector_search.tasks import remove_assessment_points
from vector_search.utils import (
    assessment_point_groups,
    assessment_points_filter,
    qdrant_client,
)


def blocking_runs():
    """
    Return the runs whose only summaries are on assessment files, on a resource
    without require_summaries. Embedding summarizes new files of a run only while some
    file of it has a summary, so clearing these would stop that.
    """
    with_summary = ContentFile.objects.exclude(summary="")
    assessment_runs = set(
        with_summary.assessments()
        .filter(run__isnull=False)
        .values_list("run_id", flat=True)
    )
    other_runs = set(
        with_summary.exclude(ASSESSMENT_Q)
        .filter(run_id__in=assessment_runs)
        .values_list("run_id", flat=True)
    )
    return LearningResourceRun.objects.filter(
        id__in=assessment_runs - other_runs,
        learning_resource__require_summaries=False,
    ).order_by("run_id")


def summarized_assessments():
    """Assessment files with a summary or flashcards to clear"""
    return ContentFile.objects.assessments().filter(~Q(summary="") | ~Q(flashcards=[]))


class Command(BaseCommand):
    """
    Remove the Qdrant points of course assessments (edX problems, Canvas quiz
    QTI), and optionally clear their summaries and
    flashcards. With neither --delete nor --clear-summaries, only reports.
    """

    help = "Remove assessment content files from Qdrant and clear their summaries"

    def add_arguments(self, parser):
        parser.add_argument(
            "--delete",
            action="store_true",
            help="Queue the deletes of the assessment points",
        )
        parser.add_argument(
            "--clear-summaries",
            action="store_true",
            help="Blank the summaries and flashcards of assessment files",
        )
        parser.add_argument(
            "--groups-per-task",
            type=int,
            default=50,
            help="Run/key groups per delete task",
        )

    def handle(self, *args, **options):  # noqa: ARG002
        blocking = list(blocking_runs())
        for run in blocking:
            self.stdout.write(f"Blocking run (only assessment summaries): {run.run_id}")
        if options["clear_summaries"] and blocking:
            msg = (
                f"{len(blocking)} run(s) would lose their last summary, nothing changed"
            )
            raise CommandError(msg)

        if options["delete"]:
            self.queue_deletes(options["groups_per_task"])
        if options["clear_summaries"]:
            cleared = summarized_assessments().update(summary="", flashcards=[])
            self.stdout.write(f"Cleared summaries of {cleared} assessment file(s)")
        if not options["delete"] and not options["clear_summaries"]:
            self.report(len(blocking))

    def queue_deletes(self, groups_per_task):
        groups = files = tasks = 0
        for batch in chunks(assessment_point_groups(), chunk_size=groups_per_task):
            remove_assessment_points.delay(batch)
            tasks += 1
            groups += len(batch)
            files += sum(len(keys) for *_, keys in batch)
        self.stdout.write(
            f"Queued {tasks} task(s) deleting {groups} group(s) of {files} file(s)"
        )

    def report(self, blocking_count):
        client = qdrant_client()
        points = Counter()
        files = Counter()
        for group in assessment_point_groups():
            platform = group[0]
            files[platform] += len(group[3])
            points[platform] += client.count(
                collection_name=CONTENT_FILES_COLLECTION_NAME,
                count_filter=assessment_points_filter(*group),
                exact=True,
            ).count
        for platform in sorted(files, key=str):
            self.stdout.write(
                f"{platform}: {files[platform]} assessment file(s), "
                f"{points[platform]} Qdrant point(s)"
            )
        self.stdout.write(
            f"Total: {sum(files.values())} file(s), {sum(points.values())} point(s); "
            f"{summarized_assessments().count()} file(s) with summaries to clear, "
            f"{blocking_count} blocking run(s)"
        )
