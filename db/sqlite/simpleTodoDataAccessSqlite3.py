from datetime import datetime
import sqlite3
from TodoTypes import FilterModel, TodoLogEntry, TodoCreatePayload, Todo, TodoLogDB, TodoLog, TodoUpdatePayload, TodoTaskDoneOrSkipModel, Category
from db.dbManager import DBManager
from typing import Optional, List, Dict, Any
from db.sqlite import upgradeSqliteDatabase
from datetime import datetime


class SimpleTodoDataAccessSqlite3(DBManager):
    TODO_SELECT_COLUMN_STRING = "todo_id, due_date as 'due_date [timestamp]', frequency, remind_before_days, task_name, time_slot, todo_action, track_habit, category, duration, description"
    dbMap = {"task": "task_name",
             "frequency": "frequency",
             "trackHabit": "track_habit",
             "category": "category",
             "timeSlot": "time_slot",
             "due_date": "due_date"
             }

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.detect_types = sqlite3.PARSE_COLNAMES

        # Create schema is does not exists
        conn = self._getConnection()
        upgradeSqliteDatabase.process(conn, self.getSchemaVersion())
        conn.close()

    def _getConnection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, detect_types=self.detect_types)
        conn.row_factory = sqlite3.Row
        return conn

    def _getTodoObjectFromRow(self, row: Dict[str, Any]) -> Todo:

        todo: Todo = {"todo_id": row['todo_id'],
                "due_date": row['due_date'],
                "frequency": row['frequency'],
                "task": row['task_name'],
                "timeSlot": row['time_slot'],
                "trackHabit": (row['track_habit'] == 1),
                "remindBeforeDays": int(row['remind_before_days'] or "0"),
                "category": row['category'],
                "duration": row['duration'],
                "description": row['description']
                }
        return todo

    def _getTodoLogObjectFromRow(self, row: Dict[str, Any]) -> TodoLog:
        todo_log: TodoLog = {"todo_id": row['todo_id'], "action": row['action'], "count": row['count']}
        return todo_log

    def get_todo_logs_count(self) -> List[TodoLog]:
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("select count(*) as count,todo_id,action from todo_logs group by todo_id,action")
        data: List[TodoLog] = []
        rows = db.fetchall()
        for row in rows:
            data.append(self._getTodoLogObjectFromRow(row))
        return data

    def _getTodoLogEntryFromRow(self,row: Dict[str, Any]) -> TodoLogEntry:
        todo_log_entry: TodoLogEntry = {
            "task": row['task_name'],
            "due_date": row['due_date'],
            "action": row['action'],
            "todo_id": row['todo_id']
        }
        return todo_log_entry

    def get_todo_logs(self, startTimeStamp: datetime, endTimeStamp: datetime) -> List[TodoLogEntry]:
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("select t.todo_id, t.task_name, l.due_date as 'due_date [timestamp]', l.action from todos t, todo_logs l where t.todo_id = l.todo_id and datetime(l.due_date) between ? and ? order by 1,2",
                   (startTimeStamp, endTimeStamp))
        data = []
        rows = db.fetchall()
        for row in rows:
            data.append(self._getTodoLogEntryFromRow(row))
        return data

    def __generateConditionsForFilters(self, filters: FilterModel) -> tuple[str, tuple[str, ...]]:
        condition: str = "1=1"
        values: List[Any] = []
        for filterUnit in filters:
            attribute = filterUnit["attribute"]
            operator = filterUnit["operator"]
            value = filterUnit["value"]
            # Use of coalesce needs to be re-evaluated for queries using NULL in the future.
            if operator == "IN":
                condition = condition + " AND COALESCE(" + self.dbMap[attribute] + ",'') " + operator + " ("
                for val in range(0, len(value)):
                    if val == 0:
                        condition = condition + " ? "
                    else:
                        condition = condition + ", ? "
                    if "trackHabit" == attribute:
                        values.append("True" == value[val])
                    elif "timeSlot" == attribute:
                        values.append(int(value[val]))
                    else:
                        values.append(value[val])
                condition = condition + ") "

            elif isinstance(value, str):
                condition = condition + " AND COALESCE(" + self.dbMap[attribute] + ",'') " + operator + " ? "
                if operator == "LIKE":
                    value = "%"+value+"%"
                if "trackHabit" == attribute:
                    values.append("True" == value)
                elif "timeSlot" == attribute:
                    values.append(int(value))
                else:
                    values.append(value)
        return (condition, tuple(values))

    def get_all_todos_before_date(self, filters: Optional[FilterModel], sort_criteria: Optional[List[str]], current_date: datetime) -> List[Todo]:
        conn = self._getConnection()
        db = conn.cursor()
        condition = "1=1"
        values: tuple[str | datetime, ...] = ()
        if filters:
            conditionAndValues = self.__generateConditionsForFilters(filters)
            condition = conditionAndValues[0]
            values = conditionAndValues[1]
        condition = condition + " AND (datetime(due_date) <= ? or due_date is null)"  # Hack: Always list null
        values_list = list(values)
        values_list.append(current_date)
        values = tuple(values_list)
        final_query = "select " + self.TODO_SELECT_COLUMN_STRING + " from todos where "+condition
        if sort_criteria:
            final_query = final_query + " order by "
            for index in range(0, len(sort_criteria)):
                if index == 0:
                    final_query = final_query + " " + self.dbMap[sort_criteria[index]]
                else:
                    final_query = final_query + ", " + self.dbMap[sort_criteria[index]]
        db.execute(final_query, values)
        data = []
        rows = db.fetchall()
        for row in rows:
            todo: Todo = self._getTodoObjectFromRow(row)
            data.append(todo)
        return data

    def get_all_todos_by_due_date(self, filters: Optional[FilterModel]) -> List[Todo]:
        conn = self._getConnection()
        db = conn.cursor()
        condition = "1=1"
        values: tuple[str | datetime, ...] = ()
        if filters:
            conditionAndValues = self.__generateConditionsForFilters(filters)
            condition = conditionAndValues[0]
            values = conditionAndValues[1]

        db.execute("select " + self.TODO_SELECT_COLUMN_STRING + " from todos where "+condition+" order by datetime(due_date), time_slot", values)
        data = []
        rows = db.fetchall()
        for row in rows:
            todo: Todo = self._getTodoObjectFromRow(row)
            data.append(todo)
        return data

    def get_todo(self, todo_id: int) -> Optional[Todo]:
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("select "+self.TODO_SELECT_COLUMN_STRING+" from todos where todo_id = ?", (todo_id,))
        row = db.fetchone()
        return row and self._getTodoObjectFromRow(row)

    def create_todo(self, data: TodoCreatePayload, todo_id:Optional[int] = None) -> None:
        dbObject: Dict[str, Any] = {}
        conn = self._getConnection()
        db = conn.cursor()
        if data.get('due_date') is not None:
            dbObject['due_date'] = data['due_date']
        else:
            dbObject['due_date'] = None

        dbObject['remindBeforeDays'] = data.get('remindBeforeDays')
        dbObject['timeSlot'] = data.get('timeSlot')
        dbObject['trackHabit'] = data.get('trackHabit')
        dbObject['frequency'] = data.get('frequency')
        dbObject['task'] = data.get('task')
        dbObject['category'] = data.get('category')
        dbObject['duration'] = data.get('duration')
        dbObject['description'] = data.get('description')

        if todo_id is None:
            db.execute("insert into todos (todo_id, due_date, frequency, remind_before_days, task_name, time_slot, todo_action, track_habit, category, duration, description) values ((select coalesce(max(todo_id),count(*))+1 from todos), :due_date, :frequency, :remindBeforeDays, :task, :timeSlot, NULL, :trackHabit, :category, :duration, :description )", dbObject)
            last_row_id = db.lastrowid
            db.execute("select todo_id from todos where rowid = ?", (last_row_id,))
            row = db.fetchone()
            data["todo_id"] = row["todo_id"]
        else:
            data["todo_id"] = todo_id
            db.execute("insert into todos (todo_id, due_date, frequency, remind_before_days, task_name, time_slot, todo_action, track_habit, category, duration, description) values (:todo_id, :due_date, :frequency, :remindBeforeDays, :task, :timeSlot, NULL, :trackHabit, :category, :duration, :description)", dbObject)
        conn.commit()
        conn.close()

    def delete_todo(self, todo_id: int) -> None:
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("delete from todos where todo_id = ?", (todo_id,))
        db.execute("delete from todo_logs where todo_id = ?", (todo_id,))
        conn.commit()
        conn.close()

    def upsert_todo(self, todo_id: int, data: TodoUpdatePayload) -> None:
        # Getting current state
        todo_object: Optional[Todo] = self.get_todo(todo_id)

        if todo_object is None:  # insert
            self.create_todo({"todo_id": data["todo_id"],
                              "due_date": data["due_date"],
                              "frequency": data["frequency"],
                              "task": data["task"],
                              "timeSlot": data["timeSlot"],
                              "trackHabit": data["trackHabit"],
                              "category": data["category"],
                              "remindBeforeDays": data["remindBeforeDays"],
                              "duration": data["duration"],
                              "description": data["description"],
                              "tag": "todoCreatePayload"
                              }, todo_id)
            return

        conn = self._getConnection()
        db = conn.cursor()

        if "trackHabit" not in data:
            data['trackHabit'] = todo_object['trackHabit']

        data['todo_id'] = todo_id

        # get remaining data from payload or existing object
        data['frequency'] = data.get('frequency') if "frequency" in data else todo_object['frequency']
        data['task'] = data.get('task') if "task" in data else todo_object['task']
        data['timeSlot'] = data.get('timeSlot') if "timeSlot" in data else todo_object['timeSlot']
        data['remindBeforeDays'] = data.get('remindBeforeDays') if "remindBeforeDays" in data else todo_object['remindBeforeDays']
        data['category'] = data.get('category') if "category" in data else todo_object['category']
        data['duration'] = data.get('duration') if "duration" in data else todo_object['duration']
        data['description'] = data.get('description') if "description" in data else todo_object['description']

        db.execute("update todos set due_date=:due_date," \
                   "frequency=:frequency, remind_before_days=:remindBeforeDays," \
                   "task_name=:task, time_slot=:timeSlot, track_habit=:trackHabit," \
                   "category=:category, duration=:duration, description=:description where todo_id = :todo_id", data)
        conn.commit()

        # Delete todo logs if no longer tracked as Habit
        if (('trackHabit' in todo_object) and
                todo_object['trackHabit'] and
                ('trackHabit' in data) and (not data['trackHabit'])):
            db.execute("delete from todo_logs where todo_id = ?", (todo_id,))
            conn.commit()
            conn.close()
            return

        conn.close()

    def process_todo_action(self, data: TodoTaskDoneOrSkipModel) -> None:

        todo_object: Optional[Todo] = self.get_todo(data['todo_id'])
        conn = self._getConnection()
        db = conn.cursor()

        db.execute("update todos set due_date=:due_date," \
                   "todo_action=:todo_action where todo_id = :todo_id", data)
        conn.commit()

        if todo_object and ('trackHabit' in todo_object) and todo_object['trackHabit']:
            todo_log: TodoLogDB = {
                'action': data['todo_action'],
                'creation_timestamp': datetime.utcnow(),
                'todo_id': data['todo_id'],
                'due_date': todo_object['due_date'],
            }

            # insert into todo_logs collection
            db.execute("insert into todo_logs (todo_id, action, due_date, creation_timestamp) values (:todo_id, :action, :due_date, :creation_timestamp)", todo_log)
            conn.commit()

        conn.close()

    def get_categories(self):
        categories = {}
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("select internal_name, display_name, background_color from categories order by display_name")
        rows = db.fetchall()
        for row in rows:
            categories[row["internal_name"]] = {"internal_name": row["internal_name"],
                               "display_name": row["display_name"],
                               "background_color": row["background_color"]}
        db.close()
        return categories


    def create_category(self, data: Category) -> None:
        conn = self._getConnection()
        db = conn.cursor()
        db.execute("select internal_name from categories where internal_name = :internal_name", data)
        rows = db.fetchone()
        if rows is None:
            db.execute("insert into categories (internal_name, display_name, background_color) values (:internal_name, :display_name, :background_color)", data)
            conn.commit()
            conn.close()
        else:
            raise Exception("Category already exists")
