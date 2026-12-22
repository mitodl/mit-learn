"""Management command to renumber the items of every user list from 0"""

from django.core.management import BaseCommand
from django.db import connection

# The same statement as migration 0149, kept here so it can be run again after
# the migration, without depending on the migration module.
RENUMBER_SQL = """
UPDATE learning_resources_userlistrelationship AS item
SET position = renumbered.new_position
FROM (
    SELECT
        id,
        ROW_NUMBER() OVER (PARTITION BY parent_id ORDER BY position, id) - 1
            AS new_position
    FROM learning_resources_userlistrelationship
) AS renumbered
WHERE item.id = renumbered.id AND item.position <> renumbered.new_position
"""


class Command(BaseCommand):
    """Renumber the items of every user list from 0, in their current order"""

    help = (
        "Renumber the items of every user list from 0 in their current order, "
        "breaking ties by id. Safe to run more than once. Run it after a deploy "
        "of migration 0149 has finished, to repair any reorder served by the "
        "previous release while the deploy was rolling out."
    )

    def handle(self, *args, **options):  # noqa: ARG002
        """Renumber the items of every user list from 0"""
        with connection.cursor() as cursor:
            cursor.execute(RENUMBER_SQL)
            updated = cursor.rowcount
        self.stdout.write(f"Renumbered {updated} user list items")
