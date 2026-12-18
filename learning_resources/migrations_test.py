"""Tests for learning_resources data migrations"""

import importlib

import pytest
from django.db import connection

from learning_resources import factories
from learning_resources.models import UserListRelationship

pytestmark = pytest.mark.django_db


def test_renumber_user_list_positions():
    """Each list is renumbered from 0 by position then id, independently"""
    module = importlib.import_module(
        "learning_resources.migrations.0149_renumber_user_list_positions"
    )
    tied_list, sparse_list = factories.UserListFactory.create_batch(2)
    tied = [
        factories.UserListRelationshipFactory.create(parent=tied_list, position=85)
        for _ in range(3)
    ]
    sparse = [
        factories.UserListRelationshipFactory.create(parent=sparse_list, position=pos)
        for pos in (7, 3, 3, 40)
    ]

    with connection.cursor() as cursor:
        cursor.execute(module.RENUMBER_SQL)

    def positions(items):
        return [UserListRelationship.objects.get(pk=item.pk).position for item in items]

    assert positions(tied) == [0, 1, 2]
    assert positions(sparse) == [2, 0, 1, 3]
