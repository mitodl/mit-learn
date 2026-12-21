"""Tests for the renumber_user_list_positions management command"""

import pytest
from django.core.management import call_command

from learning_resources import factories
from learning_resources.models import UserListRelationship

pytestmark = pytest.mark.django_db


def test_renumber_user_list_positions(capsys):
    """Each list is renumbered from 0 by position then id, and a rerun is a no-op"""
    tied_list, sparse_list, good_list = factories.UserListFactory.create_batch(3)
    tied = [
        factories.UserListRelationshipFactory.create(parent=tied_list, position=85)
        for _ in range(3)
    ]
    sparse = [
        factories.UserListRelationshipFactory.create(parent=sparse_list, position=pos)
        for pos in (7, 3, 3, 40)
    ]
    good = [
        factories.UserListRelationshipFactory.create(parent=good_list, position=pos)
        for pos in range(2)
    ]

    call_command("renumber_user_list_positions")

    def positions(items):
        return [UserListRelationship.objects.get(pk=item.pk).position for item in items]

    assert positions(tied) == [0, 1, 2]
    assert positions(sparse) == [2, 0, 1, 3]
    assert positions(good) == [0, 1]
    assert "Renumbered 7 user list items" in capsys.readouterr().out

    call_command("renumber_user_list_positions")
    assert "Renumbered 0 user list items" in capsys.readouterr().out
