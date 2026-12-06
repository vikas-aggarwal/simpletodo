from TodoTypes import Todo, TodoUpdatePayload
from TodoTypes import TodoTaskDoneOrSkipModel, TodoCreatePayload, CategoryCreateEditPayload, TodoListViewModel
from TodoTypes import TaskBuckets, TodoLog, PayloadError
from flask import render_template, request, redirect, make_response, Flask, url_for, send_file, Response
from ui import TaskUtils as task_utils
from datetime import datetime, timedelta, date
from db.dbManager import DBManager
from util import commons, recur, thermalPrintImageGenerator
from zoneinfo import ZoneInfo
import calendar
from typing import List, Union, Dict, Optional
import werkzeug

__database: DBManager
__app: Flask

def init_ui(app: Flask, dbConnection: DBManager) -> None:
    global __database
    __database = dbConnection
    global __app
    __app = app
    __app.add_url_rule("/todos/home", "home", __home_page, methods=["GET"])
    __app.add_url_rule("/todos/home", "processUpdates", __process_updates, methods=["POST"])
    __app.add_url_rule("/todos/new/task", "newPage", __load_create_new_page, methods=["GET"])
    __app.add_url_rule("/todos/edit/<int:todo_id>", "editPage", __edit_task_page, methods=["GET"])
    __app.add_url_rule("/todos/new/task", "createTask", __create_task, methods=["POST"])
    __app.add_url_rule("/todos/edit/<int:todo_id>", "editTask", __edit_task, methods=["POST"])
    __app.add_url_rule("/todos/filter", "filter", __filter_task, methods=["GET"])
    __app.add_url_rule("/todos/style", "style", __generate_style, methods=["GET"])
    __app.add_url_rule("/todos/delete/<int:todo_id>", "deletePage", __delete_task_page, methods=["GET"])
    __app.add_url_rule("/todos/delete/<int:todo_id>", "deleteTask", __delete_task, methods=["POST"])
    __app.add_url_rule("/todos/habitReport", "habitReport", __habit_report, methods=["GET"])

    __app.add_url_rule("/categories/new/category", "newCategory", __load_category_new_page, methods=["GET"])
    __app.add_url_rule("/categories/new/category", "createCategory", __create_category, methods=["POST"])
    __app.add_url_rule("/todos/plan", "plan", __generate_todo_plan, methods=["GET"])
    __app.add_url_rule("/todos/thermalPrintImage","thermalPrintImage", __generate_thermal_print_image, methods=["GET"])

    __app.add_url_rule("/todos/manage/<int:todo_id>", "manageHabitTaskPage", __manage_habit_task_page, methods=["GET"])
    __app.add_url_rule("/todos/manage/<int:todo_id>", "manageHabitTask", __manage_habit_task, methods=["POST"])

def __generate_style():
    global __database
    resp = make_response(render_template("style.css", commons=commons, categories=__database.get_categories()))
    resp.headers['Content-Type'] = 'text/css'
    return resp


def __filter_task():
    global __database
    return render_template("filter.html", commons=commons, categories=__database.get_categories())


# routes
def __habit_report():
    global __database
    month = request.args.get("month")
    year = request.args.get("year")
    if month and year and month.isdigit() and year.isdigit():
        start_date = datetime(int(year), int(month), 1,0,0,0,0, tzinfo=task_utils.__get_ui_time_zone()).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        if int(month) != 12:
            end_date = (datetime(int(year), int(month)+1, 1, tzinfo=task_utils.__get_ui_time_zone()) + timedelta(days=-1))
        else:
            end_date = (datetime(int(year)+1, 1, 1, tzinfo=task_utils.__get_ui_time_zone()) + timedelta(days=-1))

            end_day = end_date.day
            end_date = end_date.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
            todo_logs_entry = __database.get_todo_logs(start_date, end_date)
            todo_logs_entry_by_id = task_utils.get_task_logs_entry_by_id(todo_logs_entry)
        return render_template("habitReport.html", entries=todo_logs_entry_by_id, month=month, year=year, start_day=1, end_day=end_day)

def __delete_task(todo_id):
    global __database
    __database.delete_todo(todo_id)
    return redirect(url_for("home"), 302)

def __edit_task(todo_id):
    global __database
    formData = request.form
    data = commons.validateCreateEditPayload(formData, todo_id)
    if data["tag"] == "payloadError":
        return __edit_task_page(todo_id, data)
    if data["tag"] == "todoUpdatePayload":
        __database.upsert_todo(todo_id, data)
    return redirect(url_for("home"), 302)


def __create_task():
    global __database
    formData = request.form
    data: Union[TodoUpdatePayload, PayloadError, TodoCreatePayload] = commons.validateCreateEditPayload(formData)
    if data["tag"] == "payloadError":
        return __load_create_new_page(data)
    if data["tag"] == "todoCreatePayload":
        __database.create_todo(data=data, todo_id=None)
    return redirect(url_for("home"), 302)


def __edit_task_page(todo_id: int, errors: Optional[PayloadError] = None) -> str:
    global __database
    todo = __database.get_todo(todo_id)
    return render_template("editCreateTask.html",
                           data={"action": "edit",
                                 "taskData": todo and task_utils.get_task_view_model(todo, {}),
                                 "errors": errors, "commons": commons, "categories":__database.get_categories()})

def __delete_task_page(todo_id, errors=None):
    global __database
    todo = __database.get_todo(todo_id)
    return render_template("deleteTask.html", data={"action": "delete",
                                                    "taskData": todo and task_utils.get_task_view_model(todo, {})})


def __load_create_new_page(errors: Optional[PayloadError] = None) -> tuple[str, int]:
    global __database
    return render_template("editCreateTask.html", data={"action": "create", "taskData": None, "errors": errors, "commons": commons, "categories":__database.get_categories()}), 422 if errors else 200

def __group_by_status(allTodos: List[Todo], todo_logs_map: dict[int, dict[str, int]], errors: Optional[PayloadError], filterString: str, till: Optional[str], groupBy: Optional[str]) -> str:
    global __database
    todos_by_type: Dict[str, List[TodoListViewModel]] = {
        TaskBuckets.ALERTS.name: [],
        TaskBuckets.PENDING.name: [],
        TaskBuckets.TODAY.name: [],
        TaskBuckets.UPCOMING.name: []
    }

    for todo in allTodos:
        bucket = task_utils.get_task_bucket(todo).name
        todos_by_type[bucket].append(task_utils.get_task_view_model(todo, todo_logs_map))

    task_utils.sort_task_by_slots(todos_by_type[TaskBuckets.TODAY.name])
    return render_template("homepage.html", todos=todos_by_type, errors=errors, filterString=filterString, commons=commons, partitions=["ALERTS", "PENDING", "TODAY", "UPCOMING"], till=till, groupBy=groupBy, currentMonthYear=task_utils.get_current_month_year(), categories=__database.get_categories())

def __group_by_slots(allTodos: List[Todo], todo_logs_map: dict[int, dict[str, int]], errors: Optional[PayloadError], filterString: str, till: Optional[str], groupBy: Optional[str]) -> str:
    todos_by_slot: dict[str, List[TodoListViewModel]] = {}
    
    for slot in commons.slots:
        todos_by_slot[commons.slots[slot]] = []
    
    for todo in allTodos:
        if "timeSlot" not in todo or todo["timeSlot"] is None:
            todos_by_slot[commons.slots["None"]].append(task_utils.get_task_view_model(todo, todo_logs_map))
        else:
            todos_by_slot[commons.slots[str(todo["timeSlot"])]].append(task_utils.get_task_view_model(todo, todo_logs_map))

    return render_template("homepage.html", todos=todos_by_slot, errors=errors, filterString=filterString, commons=commons, partitions=commons.slots.values(), till=till, groupBy=groupBy, currentMonthYear=task_utils.get_current_month_year(), categories=__database.get_categories())

def __home_page(errors: Optional[PayloadError] = None) -> str:
    filterString = ""
    filterStringFromRequest = request.args.get("query")
    if filterStringFromRequest:
        filters = __database.parseFilters(filterStringFromRequest)
        if filters:
            filterString = filterStringFromRequest
    else:
        filters = []

    if request.args.get("till") and request.args.get("till") == "today":
        current_date = datetime.utcnow().replace(tzinfo=ZoneInfo("UTC")).astimezone(task_utils.__get_ui_time_zone()).replace(hour=23, minute=59, second=59, microsecond=0).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        allTodos: List[Todo] = __database.get_all_todos_before_date(filters, ["due_date"], current_date)
    elif request.args.get("till") and request.args.get("till") == "this_month":
        current_date = datetime.utcnow().replace(tzinfo=ZoneInfo("UTC")).astimezone(task_utils.__get_ui_time_zone()).replace(hour=23, minute=59, second=59, microsecond=0).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        current_date = current_date.replace(day=calendar.monthrange(current_date.year, current_date.month)[1])
        allTodos = __database.get_all_todos_before_date(filters, ["due_date"], current_date)
    else:    
        allTodos = __database.get_all_todos_by_due_date(filters)
    todo_logs: List[TodoLog] = __database.get_todo_logs_count()
    todo_logs_map: dict[int, dict[str, int]] = {}
    for log in todo_logs:
        if log["todo_id"] not in todo_logs_map:
            todo_logs_map[log["todo_id"]] = {}
        todo_logs_map[log["todo_id"]][log["action"]] = log["count"]
        
    if request.args.get("groupBy"):
        if request.args.get("groupBy") == "slots":
            return __group_by_slots(allTodos, todo_logs_map, errors, filterString, request.args.get("till"), request.args.get("groupBy"))
       
    return __group_by_status(allTodos, todo_logs_map, errors, filterString, request.args.get("till"), request.args.get("groupBy"))


def __process_updates():
    errors: PayloadError = {"globalErrors": [], "tag": "payloadError"}
    formData = request.form

    submittedData: dict[str, dict[str, str]] = {}
    for dataKey in formData:
        data = formData[dataKey]
        delimiter = dataKey.find("_")
        if delimiter == -1:
            errors["globalErrors"].append("Invalid Parameter detected")
            continue
        todo_id = dataKey[0:delimiter]
        attribute = dataKey[delimiter+1:]
        if todo_id not in submittedData:
            submittedData[todo_id] = {}
        submittedData[todo_id][attribute] = data

    if len(errors['globalErrors']) > 0:
        return __home_page(errors)

    # Start to process data with actions
    dataToProcess: dict[str, dict[str, str]] = {}
    for x in submittedData:
        if 'done_or_skip' in submittedData[x] and submittedData[x]['done_or_skip'] != "None":
            if commons.validateDueDate(submittedData[x]['next_due']) is False:
                errors['globalErrors'].append("Invalid Due Date Detected")
            dataToProcess[x] = submittedData[x]

    if len(errors['globalErrors']) > 0:
        return __home_page(errors)

    for dataKey in dataToProcess:
        dataObject = dataToProcess[dataKey]
        due_date = dataObject.get("next_due") and datetime.utcfromtimestamp(task_utils.get_local_datetime_object(dataObject['next_due']).timestamp())
        if due_date:  # due_date is already validated to be not null, satisfying typechecker
            todo_data: TodoTaskDoneOrSkipModel = {'due_date': due_date, 'todo_action': dataObject['done_or_skip'], 'todo_id': int(dataKey)}
            __database.process_todo_action(todo_data)
    return __home_page()


def __load_category_new_page(errors: Optional[PayloadError] = None) -> str:
    return render_template("editCreateCategory.html", data={"errors": errors, "categories": __database.get_categories()})


def __create_category():
    formData = request.form
    data: Union[PayloadError, CategoryCreateEditPayload] = commons.validateCreateEditCategoryPayload(formData)
    if data["tag"] == "payloadError":
        return __load_category_new_page(data)
    try:
        __database.create_category(data)
    except Exception as e:
        return __load_category_new_page({"globalErrors":[str(e)], "tag": "payloadError"})
    return redirect(url_for("home"), 302)


def __generate_todo_plan_task_list(startDate: date, endDate: date) -> dict[date, dict[str, List[Todo]]]:
    global __database
    tasks: dict[date, dict[str, List[Todo]]] = {}
    currentDate = startDate.replace() # cloning
    while currentDate <= endDate:
        tasks[currentDate] = {}
        for slot in commons.slots:
            tasks[currentDate][slot] = []
        for category in __database.get_categories():
            tasks[currentDate][category or "None"] = []
        currentDate = currentDate + timedelta(days=1)
    
    data = __database.get_all_todos_by_due_date(None)
    for todo in data:
        if todo["due_date"]:
            todo_due_date_local = todo["due_date"].replace(tzinfo=ZoneInfo("UTC")).astimezone(task_utils.__get_ui_time_zone())
        else:
            todo_due_date_local = datetime.now(ZoneInfo("UTC")).astimezone(task_utils.__get_ui_time_zone())

        todo_due = todo_due_date_local.date()

        if todo_due >= startDate and todo_due <= endDate:
            tasks[todo_due][str(todo["timeSlot"])].append(todo)
            tasks[todo_due][todo["category"] or "None"].append(todo)
        if todo["frequency"]:
            frequency_model = recur.parse_frequency(todo["frequency"])
            if frequency_model:
                next_due_date = recur.get_next_occurrence(frequency_model, todo_due_date_local)

                while next_due_date and next_due_date.date() <= endDate:
                    if next_due_date.date() >= startDate:
                        tasks[next_due_date.date()][str(todo["timeSlot"])].append(todo)
                        tasks[next_due_date.date()][todo["category"] or "None"].append(todo)
                    todo_due_date_local = next_due_date
                    next_due_date = recur.get_next_occurrence(frequency_model, todo_due_date_local)
    return tasks


def __generate_todo_plan() -> str:
    global __database
    startDateFromRequest = request.args.get("startDate")
    endDateFromRequest = request.args.get("endDate")

    startDate = date.today() if startDateFromRequest is None else datetime.strptime(startDateFromRequest, "%Y-%m-%d").date()
    endDate = startDate + timedelta(days=6) if endDateFromRequest is None else datetime.strptime(endDateFromRequest, "%Y-%m-%d").date()

    dayOfWeekMapping = {}
    currentDate = startDate.replace()  # cloning
    while currentDate <= endDate:
        dayOfWeekMapping[currentDate] = calendar.day_name[currentDate.weekday()]
        currentDate = currentDate + timedelta(days=1)

    tasks = __generate_todo_plan_task_list(startDate, endDate)
    return render_template("plan.html", data={"tasks": tasks, "slots": commons.slots, "dayOfWeekMapping":dayOfWeekMapping, "categories": __database.get_categories(), "mode": request.args.get("mode")})


def __generate_thermal_print_image() -> Response:
    startDateFromRequest = request.args.get("startDate")

    startDate = date.today() if startDateFromRequest is None else datetime.strptime(startDateFromRequest, "%Y-%m-%d").date()
    taskList = __generate_todo_plan_task_list(startDate, startDate)

    finalTaskList = []
    for slot in taskList[startDate]:
        for task in taskList[startDate][slot]:
            finalTaskList.append(task["task"])

    return send_file(thermalPrintImageGenerator.create_image_from_list(calendar.day_name[startDate.weekday()][0:3] + ":" + startDate.strftime("%Y-%m-%d")
 ,finalTaskList), mimetype="image/png", as_attachment=True, download_name="today.png")



def __manage_habit_task_page(todo_id: int) -> Union[str, werkzeug.wrappers.response.Response]:
    todo = __database.get_todo(todo_id)
    if todo:
        taskOccurences = task_utils.get_all_occurrences_till_today_with_next(todo)
        return render_template("manageHabitTask.html",
                           data={"taskData": todo and task_utils.get_task_view_model(todo, {}),
                                 "errors": "", "occurrences": taskOccurences,
                                 "till": request.args.get("till"), "groupBy": request.args.get("groupBy"),
                                 "filterString": request.args.get("query")
                                 })
    else:
        return redirect(url_for("home"), 302)

def __manage_habit_task(todo_id):
    global __database
    formData = request.form
    taskInputs = sorted(formData)
    todo = __database.get_todo(todo_id)
    if todo:
        for i in range(0, len(taskInputs)):
            if i == len(taskInputs) - 1:
                next_due = task_utils.get_next_occurrence_from_date_str(todo, taskInputs[i])
                if next_due:
                    todo_data: TodoTaskDoneOrSkipModel = {'due_date': next_due, 'todo_action': formData[taskInputs[i]], 'todo_id': int(todo_id)}
                else:
                    raise ValueError("Cannot determine the next due date for habit task")
            else:
                todo_data = {'due_date': datetime.utcfromtimestamp(task_utils.get_local_datetime_object(taskInputs[i+1]).timestamp()), 'todo_action': formData[taskInputs[i]], 'todo_id': int(todo_id)}
            __database.process_todo_action(todo_data)
    queryParms = ""
    queryString = request.args.get("query")
    if queryString:
        queryParms = queryParms+"query="+queryString
    tillString = request.args.get("till")
    if tillString:
        queryParms = queryParms+"&till="+tillString
    groupByString = request.args.get("groupBy")
    if groupByString:
        queryParms = queryParms+"&groupBy="+groupByString
    return redirect(url_for("home")+"?"+queryParms, 302)

