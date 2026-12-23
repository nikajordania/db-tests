from persons_db_models import PersonRow

from config.db.connection import many, one


class PersonMapper:
    def find_by_id(self, person_id: int) -> PersonRow | None:
        # TODO 4: return one(PersonRow, t"...") with a select that finds the person by id
        raise NotImplementedError("TODO 4: write the select")

    def find_by_group(self, group_name: str) -> list[PersonRow]:
        # TODO 5: return many(PersonRow, t"...") with a select that finds all persons of the group
        raise NotImplementedError("TODO 5: write the select")
