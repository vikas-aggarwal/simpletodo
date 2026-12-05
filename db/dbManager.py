from abc import ABCMeta, abstractmethod
from TodoTypes import Todo, TodoTaskDoneOrSkipModel, TodoUpdatePayload, TodoCreatePayload, FilterModel, FilterUnitModel, Category, TodoLog, TodoLogEntry
from typing import Union, List, Optional
import os
from datetime import datetime
from flask import Flask


class DBManager(metaclass=ABCMeta):

    @abstractmethod
    def get_categories(self) -> dict[str, Category]:
        pass

    @abstractmethod
    def get_todo(self, todo_id: int) -> Optional[Todo]:
        pass

    @abstractmethod
    def create_todo(self, data: TodoCreatePayload, todo_id: Optional[int]) -> None:
        pass

    @abstractmethod
    def upsert_todo(self, todo_id: int, data: TodoUpdatePayload) -> None:
        pass

    @abstractmethod
    def process_todo_action(self, data: TodoTaskDoneOrSkipModel) -> None:
        pass

    @abstractmethod
    def get_all_todos_by_due_date(self, filters: Optional[FilterModel]) -> List[Todo]:
        pass

    @abstractmethod
    def get_all_todos_before_date(self, filters: Optional[FilterModel], sort_criteria: List[str], current_date: datetime) -> List[Todo]:
        pass

    @abstractmethod
    def delete_todo(self, todo_id: int) -> None:
        pass

    @abstractmethod
    def get_todo_logs(self, startTimeStamp: datetime, endTimeStamp: datetime) -> List[TodoLogEntry]:
        pass

    @abstractmethod
    def get_todo_logs_count(self) -> List[TodoLog]:
        pass

    @abstractmethod
    def create_category(self, data: Category) -> None:
        pass

    def _getSupportedOperators(self) -> List[str]:
        return ["=", "!=", "LIKE", "IN"]

    def _getSupportedAttributes(self) -> List[str]:
        return ["frequency", "trackHabit", "task", "category", "timeSlot"]

    def _isSupportedAttribute(self, attribute):
        return attribute in self._getSupportedAttributes()

    def _isSupportedOperator(self, operator):
        return operator in self._getSupportedOperators()

    def getSchemaVersion(self) -> int:
        return 4

    def parseFilters(self, filters: str) -> FilterModel:
        '''
        Format filter=attribute=value;attribute!=value;attributeLIKEvalue
        Semicolon seperated.
        '''
        parsedFilter = []

        for unit in filters.split(";"):
            unitParsed = False
            parsedUnit = {"attribute": "",
                          "operator": "",
                          "value": ""}  # type: FilterUnitModel
            for op in self._getSupportedOperators():
                if op in unit:
                    parsedUnit['operator'] = op
                    attributeValue = unit.split(op)
                    if len(attributeValue) == 2 and attributeValue[0] in self._getSupportedAttributes():
                        parsedUnit['attribute'] = attributeValue[0]
                        parsedUnit['value'] = attributeValue[1]
                        if op == "IN":
                            parsedUnit['value'] = attributeValue[1].split(",")
                        parsedFilter.append(parsedUnit)
                        unitParsed = True
            if unitParsed is False:
                return []
        return parsedFilter


def getDataAccessObject(APP: Flask) -> DBManager:
    # defaults
    APP.config['DB_TYPE'] = "sqlite3"
    APP.config['SQLITE3_DB_PATH'] = "simpleTodo.db"

    if "automatedTesting" in os.environ:
        print("Automated Testing Mode")
        APP.config.from_pyfile("conf/testing.py")
    else:
        APP.config.from_pyfile(os.getcwd()+"/conf/production.py")

    if APP.config['DB_TYPE'] == "mongo":
        import db.mongo.simpleTodoDataAccessMongo as simpleTodoDataAccessMongo
        TODO_DATA: DBManager = simpleTodoDataAccessMongo.SimpleTodoDataAccessMongo(APP.config['MONGO_HOST'], APP.config['MONGO_PORT'], APP.config['MONGO_DB'])
    elif APP.config['DB_TYPE'] == "sqlite3":
        import db.sqlite.simpleTodoDataAccessSqlite3 as simpleTodoDataAccessSqlite3
        TODO_DATA = simpleTodoDataAccessSqlite3.SimpleTodoDataAccessSqlite3(APP.config['SQLITE3_DB_PATH'])
    else:
        raise ValueError("Invalid DB type")

    return TODO_DATA
