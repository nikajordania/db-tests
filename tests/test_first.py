import pytest
from assertpy import assert_that
from persons_api_client import PersonsApi

from config import db
from config.logging_client import create_client


def test_api_returns_a_person():
    """Ready to use: it passes when TODO 1, 2 and 3 are done."""
    person = PersonsApi(create_client()).get_person_by_id(1)
    assert_that(person.id).is_equal_to(1)


def test_find_person_by_id():
    """Ready to use: it passes when TODO 4 is done."""
    person = db.person().find_by_id(1)
    assert_that(person.id).is_equal_to(1)


def test_find_persons_by_group():
    """Ready to use: it passes when TODO 5 is done."""
    persons = db.person().find_by_group("Group1")
    assert_that(persons).is_not_empty()
    assert_that({person.group_name for person in persons}).is_equal_to({"Group1"})


def test_api_and_database_have_the_same_person():
    # TODO 6: read the person with id 1 from the API and from the database,
    #         then check that name, lastname and age are the same
    pytest.fail("TODO 6: write the test")
