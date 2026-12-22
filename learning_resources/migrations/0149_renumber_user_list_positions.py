"""
Renumber the items of every user list from 0, in their current order.

Reordering an item used to shift positions in every user's lists, which left
many lists with tied positions. Ties keep their order by id, since the order
they had before is lost.

The previous release can still serve reorders while a deploy rolls out, so run
the renumber_user_list_positions management command once the deploy has
finished, to repair anything written in that window.
"""

from django.db import migrations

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


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0148_ocw_license"),
    ]

    operations = [
        migrations.RunSQL(RENUMBER_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
